"""Provisional Thevenin battery model and signed energy accounting for JEV v0.9.

This module separates instantaneous battery feasibility from cumulative energy
accounting. It uses positive current/power for discharge and negative current/
power for charging. It does not update SOC or temperature over time and is not
a production-calibrated electrochemical model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Real


MODEL_VERSION = "thevenin_battery_model_v1"


class BatteryFeasibilityStatus(str, Enum):
    VALID = "VALID"
    INFEASIBLE = "INFEASIBLE"


def _finite_float(value: object, field_name: str) -> float:
    """Validate a real scalar and convert it to a finite float."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{field_name} must be a real number")
    try:
        converted = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{field_name} must be finite and representable as a float") from exc
    if not math.isfinite(converted):
        raise ValueError(f"{field_name} must be finite")
    return converted


@dataclass(frozen=True, slots=True)
class BatteryParameters:
    """Immutable battery model parameters with explicit provenance.

    ``ocv_soc_voltage_points`` is a piecewise-linear OCV-vs-SOC curve. It must
    cover SOC 0.0 through 1.0. Resistance is adjusted using the provisional
    linear relation R(T) = R_ref * (1 + alpha * (T_ref - T)); colder battery
    temperatures therefore increase resistance in this simplified model.
    """

    capacity_ah: float
    ocv_soc_voltage_points: tuple[tuple[float, float], ...]
    resistance_ref_ohm: float
    parameter_set_id: str
    provenance: str
    reference_temperature_c: float = 25.0
    resistance_temp_coefficient_per_c: float = 0.006

    def __post_init__(self) -> None:
        positive_fields = ("capacity_ah", "resistance_ref_ohm")
        for name in positive_fields:
            value = _finite_float(getattr(self, name), name)
            if value <= 0.0:
                raise ValueError(f"{name} must be greater than zero")

        reference_temp = _finite_float(self.reference_temperature_c, "reference_temperature_c")
        coefficient = _finite_float(
            self.resistance_temp_coefficient_per_c,
            "resistance_temp_coefficient_per_c",
        )
        if coefficient < 0.0:
            raise ValueError("resistance_temp_coefficient_per_c must be non-negative")

        points = self.ocv_soc_voltage_points
        if not isinstance(points, tuple) or len(points) < 2:
            raise TypeError("ocv_soc_voltage_points must be a tuple containing at least two points")

        previous_soc: float | None = None
        previous_voltage: float | None = None
        for index, point in enumerate(points):
            if not isinstance(point, tuple) or len(point) != 2:
                raise TypeError(f"OCV point {index} must be a (soc, voltage_v) tuple")
            soc = _finite_float(point[0], f"ocv_soc_voltage_points[{index}].soc")
            voltage = _finite_float(point[1], f"ocv_soc_voltage_points[{index}].voltage_v")
            if not 0.0 <= soc <= 1.0:
                raise ValueError("OCV curve SOC values must be between 0 and 1")
            if voltage <= 0.0:
                raise ValueError("OCV voltages must be greater than zero")
            if previous_soc is not None and soc <= previous_soc:
                raise ValueError("OCV curve SOC values must be strictly increasing")
            if previous_voltage is not None and voltage < previous_voltage:
                raise ValueError("OCV curve voltages must be non-decreasing")
            previous_soc = soc
            previous_voltage = voltage

        if points[0][0] != 0.0 or points[-1][0] != 1.0:
            raise ValueError("OCV curve must include SOC endpoints 0.0 and 1.0")
        if not isinstance(self.parameter_set_id, str) or not self.parameter_set_id.strip():
            raise ValueError("parameter_set_id must be a non-empty string")
        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError("provenance must be a non-empty string")


@dataclass(frozen=True, slots=True)
class BatteryOperatingLimits:
    """Magnitude limits; positive values represent discharge/charge capacity."""

    max_discharge_current_a: float
    max_charge_current_a: float
    max_discharge_power_w: float
    max_charge_power_w: float

    def __post_init__(self) -> None:
        for name in (
            "max_discharge_current_a",
            "max_charge_current_a",
            "max_discharge_power_w",
            "max_charge_power_w",
        ):
            value = _finite_float(getattr(self, name), name)
            if value < 0.0:
                raise ValueError(f"{name} must be non-negative")


@dataclass(frozen=True, slots=True)
class BatteryEvaluation:
    """Battery operating-point result at the terminal electrical boundary.

    Positive terminal power/current means discharge. Negative means charging.
    For infeasible points, electrical quantities are populated when a real
    current solution exists; they remain ``None`` if the power equation has no
    real solution or a power limit rejects the request before solving it.
    """

    status: BatteryFeasibilityStatus
    terminal_power_demand_w: float
    open_circuit_voltage_v: float
    resistance_ohm: float
    current_a: float | None
    terminal_voltage_v: float | None
    chemical_power_w: float | None
    resistive_loss_w: float | None
    operation: str
    rejection_reasons: tuple[str, ...] = ()
    parameter_set_id: str = ""
    model_version: str = MODEL_VERSION


class BatteryModel:
    """Evaluate signed terminal power using a simple Thevenin equivalent."""

    def __init__(self, parameters: BatteryParameters, limits: BatteryOperatingLimits) -> None:
        if not isinstance(parameters, BatteryParameters):
            raise TypeError("parameters must be BatteryParameters")
        if not isinstance(limits, BatteryOperatingLimits):
            raise TypeError("limits must be BatteryOperatingLimits")
        self.parameters = parameters
        self.limits = limits

    def _ocv_at_soc(self, soc: float) -> float:
        points = self.parameters.ocv_soc_voltage_points
        if soc == 0.0:
            return points[0][1]
        if soc == 1.0:
            return points[-1][1]
        for (soc0, voltage0), (soc1, voltage1) in zip(points, points[1:]):
            if soc0 <= soc <= soc1:
                fraction = (soc - soc0) / (soc1 - soc0)
                return voltage0 + fraction * (voltage1 - voltage0)
        raise ValueError("SOC is outside the configured OCV curve")

    def _resistance_at_temperature(self, temperature_c: float) -> float:
        params = self.parameters
        multiplier = 1.0 + params.resistance_temp_coefficient_per_c * (
            params.reference_temperature_c - temperature_c
        )
        resistance = params.resistance_ref_ohm * multiplier
        if not math.isfinite(resistance) or resistance <= 0.0:
            raise ValueError("temperature is outside the positive-resistance model domain")
        return resistance

    def evaluate(
        self,
        terminal_power_demand_w: float,
        soc: float,
        temperature_c: float,
    ) -> BatteryEvaluation:
        """Evaluate demanded battery terminal power and report feasibility.

        Current is solved from P_terminal = (OCV - I*R)*I using the numerically
        stable root I = 2*P / (OCV + sqrt(OCV**2 - 4*R*P)).
        """
        power = _finite_float(terminal_power_demand_w, "terminal_power_demand_w")
        soc_value = _finite_float(soc, "soc")
        temperature = _finite_float(temperature_c, "temperature_c")
        if not 0.0 <= soc_value <= 1.0:
            raise ValueError("soc must be between 0 and 1")

        ocv = self._ocv_at_soc(soc_value)
        resistance = self._resistance_at_temperature(temperature)
        operation = "discharge" if power > 0.0 else "charge" if power < 0.0 else "idle"
        reasons: list[str] = []

        if power > self.limits.max_discharge_power_w:
            reasons.append("discharge_power_limit")
        elif -power > self.limits.max_charge_power_w:
            reasons.append("charge_power_limit")
        if reasons:
            return BatteryEvaluation(
                status=BatteryFeasibilityStatus.INFEASIBLE,
                terminal_power_demand_w=power,
                open_circuit_voltage_v=ocv,
                resistance_ohm=resistance,
                current_a=None,
                terminal_voltage_v=None,
                chemical_power_w=None,
                resistive_loss_w=None,
                operation=operation,
                rejection_reasons=tuple(reasons),
                parameter_set_id=self.parameters.parameter_set_id,
            )

        discriminant = ocv * ocv - 4.0 * resistance * power
        if not math.isfinite(discriminant) or discriminant < 0.0:
            return BatteryEvaluation(
                status=BatteryFeasibilityStatus.INFEASIBLE,
                terminal_power_demand_w=power,
                open_circuit_voltage_v=ocv,
                resistance_ohm=resistance,
                current_a=None,
                terminal_voltage_v=None,
                chemical_power_w=None,
                resistive_loss_w=None,
                operation=operation,
                rejection_reasons=("power_discriminant_negative",),
                parameter_set_id=self.parameters.parameter_set_id,
            )

        denominator = ocv + math.sqrt(discriminant)
        if denominator <= 0.0 or not math.isfinite(denominator):
            return BatteryEvaluation(
                status=BatteryFeasibilityStatus.INFEASIBLE,
                terminal_power_demand_w=power,
                open_circuit_voltage_v=ocv,
                resistance_ohm=resistance,
                current_a=None,
                terminal_voltage_v=None,
                chemical_power_w=None,
                resistive_loss_w=None,
                operation=operation,
                rejection_reasons=("invalid_current_solution",),
                parameter_set_id=self.parameters.parameter_set_id,
            )

        current = 2.0 * power / denominator
        terminal_voltage = ocv - current * resistance
        chemical_power = ocv * current
        resistive_loss = current * current * resistance
        if not all(math.isfinite(value) for value in (current, terminal_voltage, chemical_power, resistive_loss)):
            raise ValueError("computed battery operating point is outside the finite numeric range")

        if current > self.limits.max_discharge_current_a:
            reasons.append("discharge_current_limit")
        elif -current > self.limits.max_charge_current_a:
            reasons.append("charge_current_limit")

        return BatteryEvaluation(
            status=BatteryFeasibilityStatus.INFEASIBLE if reasons else BatteryFeasibilityStatus.VALID,
            terminal_power_demand_w=power,
            open_circuit_voltage_v=ocv,
            resistance_ohm=resistance,
            current_a=current,
            terminal_voltage_v=terminal_voltage,
            chemical_power_w=chemical_power,
            resistive_loss_w=resistive_loss,
            operation=operation,
            rejection_reasons=tuple(reasons),
            parameter_set_id=self.parameters.parameter_set_id,
        )


@dataclass(frozen=True, slots=True)
class BatteryEnergySnapshot:
    """Cumulative energy totals from successfully committed plant steps."""

    committed_steps: int
    ignored_steps: int
    elapsed_seconds: float
    terminal_net_energy_wh: float
    chemical_net_energy_wh: float
    discharge_chemical_energy_wh: float
    recovered_chemical_energy_wh: float
    resistive_loss_energy_wh: float


class BatteryEnergyAccumulator:
    """Accumulate signed battery energy only for committed plant steps.

    The caller must pass ``committed=True`` only after the plant confirms that
    the step was committed. Rejected, blocked, or skipped steps are recorded as
    ignored and contribute neither elapsed time nor energy.
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._committed_steps = 0
        self._ignored_steps = 0
        self._elapsed_seconds = 0.0
        self._terminal_net_wh = 0.0
        self._chemical_net_wh = 0.0
        self._discharge_chemical_wh = 0.0
        self._recovered_chemical_wh = 0.0
        self._resistive_loss_wh = 0.0

    def record_step(
        self,
        evaluation: BatteryEvaluation | None,
        duration_s: float,
        *,
        committed: bool,
    ) -> None:
        """Record one plant integration step or explicitly ignore it."""
        duration = _finite_float(duration_s, "duration_s")
        if duration <= 0.0:
            raise ValueError("duration_s must be greater than zero")
        if not isinstance(committed, bool):
            raise TypeError("committed must be a bool")
        if not committed:
            self._ignored_steps += 1
            return
        if not isinstance(evaluation, BatteryEvaluation):
            raise TypeError("a committed step requires a BatteryEvaluation")
        if evaluation.status is not BatteryFeasibilityStatus.VALID:
            raise ValueError("an infeasible battery evaluation cannot be committed")
        required_values = (
            evaluation.terminal_power_demand_w,
            evaluation.chemical_power_w,
            evaluation.resistive_loss_w,
        )
        if any(value is None or not math.isfinite(value) for value in required_values):
            raise ValueError("a committed battery evaluation must contain finite power values")
        terminal_power, chemical_power, resistive_loss = required_values
        if resistive_loss < 0.0:
            raise ValueError("resistive_loss_w must be non-negative")

        scale = duration / 3600.0
        terminal_increment = terminal_power * scale
        chemical_increment = chemical_power * scale
        discharge_increment = max(chemical_power, 0.0) * scale
        recovered_increment = max(-chemical_power, 0.0) * scale
        loss_increment = resistive_loss * scale

        self._committed_steps += 1
        self._elapsed_seconds += duration
        self._terminal_net_wh += terminal_increment
        self._chemical_net_wh += chemical_increment
        self._discharge_chemical_wh += discharge_increment
        self._recovered_chemical_wh += recovered_increment
        self._resistive_loss_wh += loss_increment

    def snapshot(self) -> BatteryEnergySnapshot:
        """Return an immutable copy of the cumulative accounting totals."""
        return BatteryEnergySnapshot(
            committed_steps=self._committed_steps,
            ignored_steps=self._ignored_steps,
            elapsed_seconds=self._elapsed_seconds,
            terminal_net_energy_wh=self._terminal_net_wh,
            chemical_net_energy_wh=self._chemical_net_wh,
            discharge_chemical_energy_wh=self._discharge_chemical_wh,
            recovered_chemical_energy_wh=self._recovered_chemical_wh,
            resistive_loss_energy_wh=self._resistive_loss_wh,
        )
