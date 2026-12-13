"""Tests for the v0.9 deterministic torque-split optimiser."""

import math

import pytest

from scripts.jev_v09.motor_loss import MotorLossModel, MotorLossParameters
from scripts.jev_v09.torque_split_optimizer import (
    DrivetrainParameters,
    MotorOperatingLimits,
    OptimizationStatus,
    TorqueSplitOptimizer,
)


def make_motor(parameter_set_id, *, a=0.12, b=1.5, c=0.02, d=8.0):
    parameters = MotorLossParameters(
        a_w_per_nm2=a,
        b_w_per_rad_s=b,
        c_w_per_rad_s2=c,
        d_w=d,
        parameter_set_id=parameter_set_id,
        provenance="synthetic test coefficients; not measured or calibrated",
    )
    return MotorLossModel(parameters)


def make_limits(
    *,
    max_motoring_torque_nm=1000.0,
    max_regen_torque_nm=1000.0,
    max_speed_rad_s=2000.0,
    max_motoring_power_w=None,
    max_regen_power_w=None,
):
    return MotorOperatingLimits(
        max_motoring_torque_nm=max_motoring_torque_nm,
        max_regen_torque_nm=max_regen_torque_nm,
        max_angular_speed_rad_s=max_speed_rad_s,
        max_motoring_mechanical_power_w=max_motoring_power_w,
        max_regen_mechanical_power_w=max_regen_power_w,
    )


def make_optimizer(front_motor=None, rear_motor=None, front_limits=None, rear_limits=None, **kwargs):
    return TorqueSplitOptimizer(
        front_motor=front_motor or make_motor("front_synthetic"),
        rear_motor=rear_motor or make_motor("rear_synthetic"),
        front_limits=front_limits or make_limits(),
        rear_limits=rear_limits or make_limits(),
        **kwargs,
    )


def test_symmetric_motors_have_balanced_analytical_optimum():
    optimizer = make_optimizer(grid_intervals=1000)

    result = optimizer.optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == pytest.approx(0.5)
    assert result.candidate_count == 1001


def test_asymmetric_quadratic_losses_match_analytical_split():
    front = make_motor("front_asymmetric", a=0.12)
    rear = make_motor("rear_asymmetric", a=0.065)
    optimizer = make_optimizer(front_motor=front, rear_motor=rear, grid_intervals=1000)

    result = optimizer.optimize(300.0, 100.0, 100.0)

    expected_beta = 0.065 / (0.12 + 0.065)
    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == pytest.approx(expected_beta, abs=0.001)


def test_flat_objective_uses_balanced_deterministic_tie_break():
    front = make_motor("front_flat", a=0.0)
    rear = make_motor("rear_flat", a=0.0)
    optimizer = make_optimizer(front_motor=front, rear_motor=rear, grid_intervals=20)

    result = optimizer.optimize(200.0, 100.0, 100.0)

    assert result.best_candidate is not None
    assert result.best_candidate.beta == pytest.approx(0.5)


def test_motoring_split_preserves_positive_torque_and_power_signs():
    optimizer = make_optimizer()

    result = optimizer.optimize(300.0, 100.0, 100.0, auxiliary_power_w=1500.0)

    candidate = result.best_candidate
    assert candidate is not None
    assert candidate.front_wheel_torque_nm >= 0.0
    assert candidate.rear_wheel_torque_nm >= 0.0
    assert candidate.front_motor_torque_nm >= 0.0
    assert candidate.rear_motor_torque_nm >= 0.0
    assert candidate.dc_terminal_power_w > 0.0
    assert candidate.dc_terminal_power_w == pytest.approx(
        candidate.front_motor_dc_power_w
        + candidate.rear_motor_dc_power_w
        + candidate.auxiliary_power_w
    )


def test_regen_split_preserves_negative_torque_and_signed_dc_power():
    optimizer = make_optimizer()

    result = optimizer.optimize(-300.0, 100.0, 100.0)

    candidate = result.best_candidate
    assert candidate is not None
    assert candidate.front_wheel_torque_nm <= 0.0
    assert candidate.rear_wheel_torque_nm <= 0.0
    assert candidate.front_motor_torque_nm <= 0.0
    assert candidate.rear_motor_torque_nm <= 0.0
    assert candidate.dc_terminal_power_w < 0.0


def test_gear_losses_are_reported_but_not_double_counted():
    optimizer = make_optimizer()

    result = optimizer.optimize(300.0, 100.0, 100.0, auxiliary_power_w=500.0)

    candidate = result.best_candidate
    assert candidate is not None
    assert candidate.front_gear_loss_w > 0.0
    assert candidate.rear_gear_loss_w > 0.0
    expected = (
        candidate.front_motor_dc_power_w
        + candidate.rear_motor_dc_power_w
        + candidate.auxiliary_power_w
    )
    assert candidate.dc_terminal_power_w == pytest.approx(expected)


def test_auxiliary_power_must_be_nonnegative():
    optimizer = make_optimizer()
    with pytest.raises(ValueError, match="auxiliary_power_w must be non-negative"):
        optimizer.optimize(100.0, 100.0, 100.0, auxiliary_power_w=-1.0)


def test_reverse_motor_speed_is_outside_initial_scope():
    optimizer = make_optimizer()
    with pytest.raises(ValueError, match="motor speeds must be non-negative"):
        optimizer.optimize(100.0, -10.0, 100.0)


def test_infeasible_result_is_explicit_when_no_grid_candidate_meets_motor_limits():
    tight_limits = make_limits(max_motoring_torque_nm=10.0, max_regen_torque_nm=10.0)
    optimizer = make_optimizer(front_limits=tight_limits, rear_limits=tight_limits)

    result = optimizer.optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.INFEASIBLE
    assert result.best_candidate is None
    assert result.feasible_candidate_count == 0
    assert result.candidate_count == result.grid_intervals + 1
    assert "front_motoring_torque_limit" in result.rejection_reasons
    assert "rear_motoring_torque_limit" in result.rejection_reasons


def test_speed_limit_can_make_the_entire_problem_infeasible():
    limits = make_limits(max_speed_rad_s=50.0)
    optimizer = make_optimizer(front_limits=limits, rear_limits=limits)

    result = optimizer.optimize(100.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.INFEASIBLE
    assert result.best_candidate is None
    assert "front_speed_limit" in result.rejection_reasons
    assert "rear_speed_limit" in result.rejection_reasons


def test_optional_mechanical_power_limits_are_enforced():
    limits = make_limits(max_motoring_power_w=100.0)
    optimizer = make_optimizer(front_limits=limits, rear_limits=limits)

    result = optimizer.optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.INFEASIBLE
    assert "front_motoring_power_limit" in result.rejection_reasons


@pytest.mark.parametrize(
    "field,value",
    [
        ("total_wheel_torque_demand_nm", float("nan")),
        ("front_motor_speed_rad_s", float("inf")),
        ("rear_motor_speed_rad_s", float("-inf")),
        ("auxiliary_power_w", float("nan")),
    ],
)
def test_non_finite_operating_inputs_are_rejected(field, value):
    optimizer = make_optimizer()
    values = {
        "total_wheel_torque_demand_nm": 100.0,
        "front_motor_speed_rad_s": 100.0,
        "rear_motor_speed_rad_s": 100.0,
        "auxiliary_power_w": 0.0,
    }
    values[field] = value
    with pytest.raises(ValueError, match="finite"):
        optimizer.optimize(**values)


def test_boolean_operating_input_is_rejected():
    optimizer = make_optimizer()
    with pytest.raises(TypeError, match="real number"):
        optimizer.optimize(True, 100.0, 100.0)


def test_grid_size_is_bounded_and_must_be_an_integer():
    with pytest.raises(TypeError, match="integer"):
        make_optimizer(grid_intervals=True)
    with pytest.raises(ValueError, match="between 1 and"):
        make_optimizer(grid_intervals=0)
    with pytest.raises(ValueError, match="between 1 and"):
        make_optimizer(grid_intervals=100001)


def test_motor_limits_reject_invalid_values():
    with pytest.raises(ValueError, match="non-negative"):
        make_limits(max_regen_torque_nm=-1.0)
    with pytest.raises(ValueError, match="greater than zero"):
        make_limits(max_speed_rad_s=0.0)


def test_drivetrain_parameters_validate_efficiency_and_ratio():
    with pytest.raises(ValueError, match="front_gear_ratio"):
        DrivetrainParameters(front_gear_ratio=0.0)
    with pytest.raises(ValueError, match="front_gear_efficiency"):
        DrivetrainParameters(front_gear_efficiency=1.1)


def test_grid_result_reports_search_size_and_feasible_count():
    optimizer = make_optimizer(grid_intervals=40)

    result = optimizer.optimize(100.0, 100.0, 100.0)

    assert result.candidate_count == 41
    assert result.feasible_candidate_count == 41
    assert result.grid_intervals == 40
    assert result.objective_name == "dc_terminal_power_w"
    assert result.feasibility_scope == "provided_motor_limits_only"
