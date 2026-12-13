"""Faster candidate for the v0.9.5-A2 battery-aware torque-split optimizer.

The original Person B optimizer remains the reference implementation.
This candidate keeps the same grid, equations, limits, statuses, tie-break,
and result types. It reduces work inside the 201-candidate loop by:

* calculating battery OCV and resistance once per optimization call;
* calculating scalar motor powers inline instead of allocating two
  MotorLossEvaluation objects for every candidate;
* calculating scalar battery feasibility/objective inline instead of
  allocating a BatteryEvaluation object for every candidate; and
* building the complete public candidate/result objects only for the winner.

The selected candidate is re-evaluated through the original motor and battery
model methods before it is returned. The original implementation is not
modified and should remain available for A/B verification and fallback.
"""

from __future__ import annotations

import math
from .battery_model import (
    BatteryFeasibilityStatus,
    BatteryModel,
)
from .motor_loss import MotorLossModel
from .torque_split_optimizer import (
    OptimizationStatus,
    TorqueSplitCandidate,
    TorqueSplitOptimizationResult,
    TorqueSplitOptimizer,
    _finite_float,
)


class FastTorqueSplitOptimizer(TorqueSplitOptimizer):
    """Drop-in optimizer candidate with the same constructor and optimize API."""

    def optimize(
        self,
        total_wheel_torque_demand_nm: float,
        front_motor_speed_rad_s: float,
        rear_motor_speed_rad_s: float,
        auxiliary_power_w: float = 0.0,
        *,
        battery_soc: float | None = None,
        battery_temperature_c: float | None = None,
    ) -> TorqueSplitOptimizationResult:
        """Search the same beta grid with fewer per-candidate allocations."""
        # Preserve the reference implementation's public input validation.
        demand = _finite_float(
            total_wheel_torque_demand_nm, "total_wheel_torque_demand_nm"
        )
        front_speed = _finite_float(front_motor_speed_rad_s, "front_motor_speed_rad_s")
        rear_speed = _finite_float(rear_motor_speed_rad_s, "rear_motor_speed_rad_s")
        auxiliary = _finite_float(auxiliary_power_w, "auxiliary_power_w")
        if front_speed < 0.0 or rear_speed < 0.0:
            raise ValueError(
                "motor speeds must be non-negative; reverse operation is not in scope"
            )
        if auxiliary < 0.0:
            raise ValueError("auxiliary_power_w must be non-negative")

        battery_soc_value: float | None = None
        battery_temperature_value: float | None = None
        battery_model = self.battery_model
        battery_limits = None
        ocv = None
        resistance = None

        if battery_model is None:
            if battery_soc is not None or battery_temperature_c is not None:
                raise ValueError(
                    "battery SOC/temperature supplied without a configured BatteryModel"
                )
        else:
            if battery_soc is None or battery_temperature_c is None:
                raise ValueError(
                    "battery_soc and battery_temperature_c are required when battery_model is configured"
                )
            battery_soc_value = _finite_float(battery_soc, "battery_soc")
            battery_temperature_value = _finite_float(
                battery_temperature_c, "battery_temperature_c"
            )
            if not 0.0 <= battery_soc_value <= 1.0:
                raise ValueError("battery_soc must be between 0 and 1")

            # These depend on SOC/temperature, not on beta. Prepare them once
            # rather than repeating OCV interpolation and resistance checks
            # for all 201 candidates.
            ocv = battery_model._ocv_at_soc(battery_soc_value)
            resistance = battery_model._resistance_at_temperature(
                battery_temperature_value
            )
            battery_limits = battery_model.limits
            ocv_squared = ocv * ocv
            four_resistance = 4.0 * resistance

        front_model = self.front_motor
        rear_model = self.rear_motor
        front_parameters = front_model.parameters
        rear_parameters = rear_model.parameters
        front_limits = self.front_limits
        rear_limits = self.rear_limits
        drivetrain = self.drivetrain

        objective_name = (
            "battery_chemical_power_w"
            if battery_model is not None
            else "dc_terminal_power_w"
        )
        feasibility_scope = (
            "provided_motor_and_battery_limits_only"
            if battery_model is not None
            else "provided_motor_limits_only"
        )

        candidate_count = self.grid_intervals + 1
        feasible_count = 0
        rejection_reasons: set[str] = set()
        best_objective: float | None = None
        best_beta: float | None = None

        # Keep the exact reference grid and tie-breaking rule.
        for index in range(candidate_count):
            beta = index / self.grid_intervals
            front_wheel_torque = beta * demand
            rear_wheel_torque = (1.0 - beta) * demand

            front_motor_torque = self._shaft_torque(
                front_wheel_torque,
                drivetrain.front_gear_ratio,
                drivetrain.front_gear_efficiency,
            )
            rear_motor_torque = self._shaft_torque(
                rear_wheel_torque,
                drivetrain.rear_gear_ratio,
                drivetrain.rear_gear_efficiency,
            )
            front_mechanical_power = front_motor_torque * front_speed
            rear_mechanical_power = rear_motor_torque * rear_speed

            reasons = self._limit_reasons(
                "front", front_motor_torque, front_speed,
                front_mechanical_power, front_limits
            )
            reasons.extend(self._limit_reasons(
                "rear", rear_motor_torque, rear_speed,
                rear_mechanical_power, rear_limits
            ))
            if reasons:
                rejection_reasons.update(reasons)
                continue

            # Same motor-loss equations as MotorLossModel.evaluate().
            # Inputs were validated once above; derived outputs are still
            # checked for overflow/non-finite values on every candidate.
            front_loss = (
                front_parameters.a_w_per_nm2 * front_motor_torque * front_motor_torque
                + front_parameters.b_w_per_rad_s * abs(front_speed)
                + front_parameters.c_w_per_rad_s2 * front_speed * front_speed
                + front_parameters.d_w
            )
            rear_loss = (
                rear_parameters.a_w_per_nm2 * rear_motor_torque * rear_motor_torque
                + rear_parameters.b_w_per_rad_s * abs(rear_speed)
                + rear_parameters.c_w_per_rad_s2 * rear_speed * rear_speed
                + rear_parameters.d_w
            )
            front_dc_power = front_mechanical_power + front_loss
            rear_dc_power = rear_mechanical_power + rear_loss

            if not all(math.isfinite(value) for value in (
                front_mechanical_power, front_loss, front_dc_power,
                rear_mechanical_power, rear_loss, rear_dc_power,
            )):
                raise ValueError(
                    "computed motor power is outside the finite numeric range"
                )
            if front_loss < 0.0 or rear_loss < 0.0:
                raise ArithmeticError("motor loss model produced negative loss")

            # Gear losses are diagnostics only. Shaft torque conversion already
            # accounts for drivetrain efficiency, so they are not added again.
            terminal_power = front_dc_power + rear_dc_power + auxiliary
            if not math.isfinite(terminal_power):
                raise ValueError(
                    "terminal power is outside the finite numeric range"
                )

            if battery_model is None:
                objective = terminal_power
            else:
                assert battery_limits is not None
                assert ocv is not None and resistance is not None
                assert battery_soc_value is not None
                assert battery_temperature_value is not None

                battery_reasons: list[str] = []
                if terminal_power > battery_limits.max_discharge_power_w:
                    battery_reasons.append("discharge_power_limit")
                elif -terminal_power > battery_limits.max_charge_power_w:
                    battery_reasons.append("charge_power_limit")

                if not battery_reasons:
                    discriminant = ocv_squared - four_resistance * terminal_power
                    if not math.isfinite(discriminant) or discriminant < 0.0:
                        battery_reasons.append("power_discriminant_negative")
                    else:
                        denominator = ocv + math.sqrt(discriminant)
                        if denominator <= 0.0 or not math.isfinite(denominator):
                            battery_reasons.append("invalid_current_solution")
                        else:
                            current = 2.0 * terminal_power / denominator
                            terminal_voltage = ocv - current * resistance
                            chemical_power = ocv * current
                            resistive_loss = current * current * resistance
                            if not all(math.isfinite(value) for value in (
                                current, terminal_voltage, chemical_power, resistive_loss
                            )):
                                raise ValueError(
                                    "computed battery operating point is outside the finite numeric range"
                                )
                            if current > battery_limits.max_discharge_current_a:
                                battery_reasons.append("discharge_current_limit")
                            elif -current > battery_limits.max_charge_current_a:
                                battery_reasons.append("charge_current_limit")

                if battery_reasons:
                    rejection_reasons.update(
                        f"battery_{reason}" for reason in battery_reasons
                    )
                    continue

                objective = chemical_power

            feasible_count += 1
            tie_key = (abs(beta - 0.5), beta)

            if best_objective is None:
                choose = True
            elif objective < best_objective and not math.isclose(
                objective, best_objective, rel_tol=1e-12, abs_tol=1e-9
            ):
                choose = True
            elif math.isclose(
                objective, best_objective, rel_tol=1e-12, abs_tol=1e-9
            ):
                assert best_beta is not None
                choose = tie_key < (abs(best_beta - 0.5), best_beta)
            else:
                choose = False

            if choose:
                best_objective = objective
                best_beta = beta

        if feasible_count == 0:
            return TorqueSplitOptimizationResult(
                status=OptimizationStatus.INFEASIBLE,
                best_candidate=None,
                candidate_count=candidate_count,
                feasible_candidate_count=0,
                grid_intervals=self.grid_intervals,
                rejection_reasons=tuple(sorted(rejection_reasons)),
                objective_name=objective_name,
                feasibility_scope=feasibility_scope,
            )

        assert best_beta is not None

        # Re-evaluate only the winning point through the original public model
        # methods. This constructs exactly the same detailed result objects as
        # the reference implementation while keeping the candidate loop lean.
        front_wheel_torque = best_beta * demand
        rear_wheel_torque = (1.0 - best_beta) * demand
        front_motor_torque = self._shaft_torque(
            front_wheel_torque,
            drivetrain.front_gear_ratio,
            drivetrain.front_gear_efficiency,
        )
        rear_motor_torque = self._shaft_torque(
            rear_wheel_torque,
            drivetrain.rear_gear_ratio,
            drivetrain.rear_gear_efficiency,
        )
        front_evaluation = front_model.evaluate(front_motor_torque, front_speed)
        rear_evaluation = rear_model.evaluate(rear_motor_torque, rear_speed)
        front_gear_loss = self._gear_loss(
            front_wheel_torque, front_motor_torque, front_speed,
            drivetrain.front_gear_ratio
        )
        rear_gear_loss = self._gear_loss(
            rear_wheel_torque, rear_motor_torque, rear_speed,
            drivetrain.rear_gear_ratio
        )
        terminal_power = (
            front_evaluation.dc_power_w + rear_evaluation.dc_power_w + auxiliary
        )

        battery_evaluation = None
        if battery_model is not None:
            battery_evaluation = battery_model.evaluate(
                terminal_power_demand_w=terminal_power,
                soc=battery_soc_value,
                temperature_c=battery_temperature_value,
            )
            if battery_evaluation.status is not BatteryFeasibilityStatus.VALID:
                raise ArithmeticError(
                    "fast search selected a candidate rejected by the reference battery model"
                )
            if (
                battery_evaluation.current_a is None
                or battery_evaluation.terminal_voltage_v is None
                or battery_evaluation.chemical_power_w is None
                or battery_evaluation.resistive_loss_w is None
            ):
                raise ArithmeticError(
                    "valid battery evaluation must contain all electrical result values"
                )

        best_candidate = TorqueSplitCandidate(
            beta=best_beta,
            front_wheel_torque_nm=front_wheel_torque,
            rear_wheel_torque_nm=rear_wheel_torque,
            front_motor_torque_nm=front_motor_torque,
            rear_motor_torque_nm=rear_motor_torque,
            front_mechanical_power_w=front_evaluation.mechanical_power_w,
            rear_mechanical_power_w=rear_evaluation.mechanical_power_w,
            front_motor_loss_w=front_evaluation.loss_power_w,
            rear_motor_loss_w=rear_evaluation.loss_power_w,
            front_motor_dc_power_w=front_evaluation.dc_power_w,
            rear_motor_dc_power_w=rear_evaluation.dc_power_w,
            front_gear_loss_w=front_gear_loss,
            rear_gear_loss_w=rear_gear_loss,
            auxiliary_power_w=auxiliary,
            dc_terminal_power_w=terminal_power,
            battery_current_a=(
                battery_evaluation.current_a if battery_evaluation is not None else None
            ),
            battery_terminal_voltage_v=(
                battery_evaluation.terminal_voltage_v if battery_evaluation is not None else None
            ),
            battery_chemical_power_w=(
                battery_evaluation.chemical_power_w if battery_evaluation is not None else None
            ),
            battery_resistive_loss_w=(
                battery_evaluation.resistive_loss_w if battery_evaluation is not None else None
            ),
        )

        return TorqueSplitOptimizationResult(
            status=OptimizationStatus.VALID,
            best_candidate=best_candidate,
            candidate_count=candidate_count,
            feasible_candidate_count=feasible_count,
            grid_intervals=self.grid_intervals,
            rejection_reasons=tuple(sorted(rejection_reasons)),
            objective_name=objective_name,
            feasibility_scope=feasibility_scope,
        )
