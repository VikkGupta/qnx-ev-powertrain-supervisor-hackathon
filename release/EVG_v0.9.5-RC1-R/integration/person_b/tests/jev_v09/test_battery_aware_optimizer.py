"""Integration tests for battery-aware torque-split optimisation."""

import pytest

from scripts.jev_v09.battery_model import (
    BatteryFeasibilityStatus,
    BatteryModel,
    BatteryOperatingLimits,
    BatteryParameters,
)
from scripts.jev_v09.motor_loss import MotorLossModel, MotorLossParameters
from scripts.jev_v09.torque_split_optimizer import (
    DrivetrainParameters,
    MotorOperatingLimits,
    OptimizationStatus,
    TorqueSplitOptimizer,
)


def make_motor(parameter_set_id, *, a=0.12, b=0.0, c=0.0, d=0.0):
    return MotorLossModel(MotorLossParameters(
        a_w_per_nm2=a,
        b_w_per_rad_s=b,
        c_w_per_rad_s2=c,
        d_w=d,
        parameter_set_id=parameter_set_id,
        provenance="synthetic integration-test coefficients; not calibrated",
    ))


def make_motor_limits():
    return MotorOperatingLimits(
        max_motoring_torque_nm=1000.0,
        max_regen_torque_nm=1000.0,
        max_angular_speed_rad_s=2000.0,
    )


def make_battery(*, max_discharge_power_w=250_000.0, max_charge_power_w=140_000.0,
                 max_discharge_current_a=360.0, max_charge_current_a=200.0):
    parameters = BatteryParameters(
        capacity_ah=120.0,
        ocv_soc_voltage_points=((0.0, 620.0), (0.5, 713.0), (1.0, 806.0)),
        resistance_ref_ohm=0.035,
        parameter_set_id="synthetic_battery_integration_v1",
        provenance="synthetic integration-test values; not calibrated vehicle data",
    )
    limits = BatteryOperatingLimits(
        max_discharge_current_a=max_discharge_current_a,
        max_charge_current_a=max_charge_current_a,
        max_discharge_power_w=max_discharge_power_w,
        max_charge_power_w=max_charge_power_w,
    )
    return BatteryModel(parameters, limits)


def make_optimizer(*, battery_model=None, front_motor=None, rear_motor=None,
                   grid_intervals=100):
    return TorqueSplitOptimizer(
        front_motor=front_motor or make_motor("front_synthetic"),
        rear_motor=rear_motor or make_motor("rear_synthetic"),
        front_limits=make_motor_limits(),
        rear_limits=make_motor_limits(),
        drivetrain=DrivetrainParameters(),
        grid_intervals=grid_intervals,
        battery_model=battery_model,
    )


def test_motor_only_path_remains_backward_compatible():
    result = make_optimizer().optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.VALID
    assert result.objective_name == "dc_terminal_power_w"
    assert result.feasibility_scope == "provided_motor_limits_only"
    assert result.best_candidate is not None
    assert result.best_candidate.battery_chemical_power_w is None


def test_battery_aware_path_returns_electrical_and_chemical_results():
    battery = make_battery()
    optimizer = make_optimizer(battery_model=battery)

    result = optimizer.optimize(
        300.0, 100.0, 100.0, auxiliary_power_w=1500.0,
        battery_soc=0.5, battery_temperature_c=25.0,
    )

    assert result.status is OptimizationStatus.VALID
    assert result.objective_name == "battery_chemical_power_w"
    assert result.feasibility_scope == "provided_motor_and_battery_limits_only"
    candidate = result.best_candidate
    assert candidate is not None
    assert candidate.battery_current_a is not None and candidate.battery_current_a > 0.0
    assert candidate.battery_terminal_voltage_v is not None
    assert candidate.battery_chemical_power_w is not None
    assert candidate.battery_resistive_loss_w is not None
    assert candidate.battery_chemical_power_w == pytest.approx(
        candidate.dc_terminal_power_w + candidate.battery_resistive_loss_w
    )


def test_battery_soc_and_temperature_are_required_when_battery_is_configured():
    optimizer = make_optimizer(battery_model=make_battery())

    with pytest.raises(ValueError, match="battery_soc and battery_temperature_c are required"):
        optimizer.optimize(100.0, 100.0, 100.0)


def test_battery_inputs_are_rejected_without_configured_battery_model():
    optimizer = make_optimizer()

    with pytest.raises(ValueError, match="without a configured BatteryModel"):
        optimizer.optimize(100.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0)


def test_battery_discharge_limit_filters_candidates_and_can_change_feasible_set():
    # With quadratic-only motor losses, the balanced split has the lowest terminal power.
    # The battery limit is selected so that only candidates near that minimum remain feasible.
    optimizer = make_optimizer(battery_model=make_battery(max_discharge_power_w=3550.0))

    result = optimizer.optimize(
        300.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0
    )

    assert result.status is OptimizationStatus.VALID
    assert 0 < result.feasible_candidate_count < result.candidate_count
    assert result.best_candidate is not None
    assert result.best_candidate.battery_chemical_power_w is not None
    assert result.rejection_reasons
    assert any(reason.startswith("battery_") for reason in result.rejection_reasons)


def test_no_battery_feasible_candidate_returns_explicit_infeasible():
    optimizer = make_optimizer(battery_model=make_battery(max_discharge_power_w=100.0))

    result = optimizer.optimize(
        300.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0
    )

    assert result.status is OptimizationStatus.INFEASIBLE
    assert result.best_candidate is None
    assert result.feasible_candidate_count == 0
    assert "battery_discharge_power_limit" in result.rejection_reasons
    assert result.objective_name == "battery_chemical_power_w"


def test_battery_current_limit_is_applied_to_candidate():
    optimizer = make_optimizer(battery_model=make_battery(
        max_discharge_power_w=100_000.0,
        max_discharge_current_a=1.0,
    ))

    result = optimizer.optimize(
        300.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0
    )

    assert result.status is OptimizationStatus.INFEASIBLE
    assert "battery_discharge_current_limit" in result.rejection_reasons


def test_regenerative_candidate_uses_battery_charge_limits_and_negative_chemical_power():
    optimizer = make_optimizer(battery_model=make_battery())

    result = optimizer.optimize(
        -300.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0
    )

    assert result.status is OptimizationStatus.VALID
    candidate = result.best_candidate
    assert candidate is not None
    assert candidate.battery_current_a is not None and candidate.battery_current_a < 0.0
    assert candidate.battery_chemical_power_w is not None
    assert candidate.battery_chemical_power_w < 0.0


def test_battery_charge_limit_can_make_regeneration_infeasible():
    optimizer = make_optimizer(battery_model=make_battery(max_charge_power_w=100.0))

    result = optimizer.optimize(
        -300.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=25.0
    )

    assert result.status is OptimizationStatus.INFEASIBLE
    assert result.best_candidate is None
    assert "battery_charge_power_limit" in result.rejection_reasons


def test_battery_soc_is_validated_before_candidate_search():
    optimizer = make_optimizer(battery_model=make_battery())

    with pytest.raises(ValueError, match="battery_soc must be between 0 and 1"):
        optimizer.optimize(
            100.0, 100.0, 100.0, battery_soc=1.2, battery_temperature_c=25.0
        )


def test_battery_temperature_must_be_finite():
    optimizer = make_optimizer(battery_model=make_battery())

    with pytest.raises(ValueError, match="battery_temperature_c must be finite"):
        optimizer.optimize(
            100.0, 100.0, 100.0, battery_soc=0.5, battery_temperature_c=float("nan")
        )


def test_battery_optimizer_minimises_chemical_power_among_feasible_grid_candidates():
    battery = make_battery()
    optimizer = make_optimizer(battery_model=battery, grid_intervals=40)
    result = optimizer.optimize(
        300.0, 100.0, 100.0, auxiliary_power_w=500.0,
        battery_soc=0.5, battery_temperature_c=25.0,
    )

    assert result.best_candidate is not None
    # Independently re-evaluate every beta grid point using the battery model.
    feasible_objectives = []
    drivetrain = DrivetrainParameters()
    for index in range(41):
        beta = index / 40
        front_wheel = beta * 300.0
        rear_wheel = (1.0 - beta) * 300.0
        front_shaft = front_wheel / (drivetrain.front_gear_ratio * drivetrain.front_gear_efficiency)
        rear_shaft = rear_wheel / (drivetrain.rear_gear_ratio * drivetrain.rear_gear_efficiency)
        front_eval = make_motor("oracle_front").evaluate(front_shaft, 100.0)
        rear_eval = make_motor("oracle_rear").evaluate(rear_shaft, 100.0)
        terminal_demand = front_eval.dc_power_w + rear_eval.dc_power_w + 500.0
        battery_eval = battery.evaluate(terminal_demand, soc=0.5, temperature_c=25.0)
        if battery_eval.status is BatteryFeasibilityStatus.VALID:
            feasible_objectives.append(battery_eval.chemical_power_w)

    assert feasible_objectives
    assert result.best_candidate.battery_chemical_power_w == pytest.approx(min(feasible_objectives))
