"""Independent mathematical verification for the v0.9 torque-split optimiser.

These tests deliberately calculate reference powers without calling the
optimiser's private conversion, loss, or candidate-evaluation helpers.
"""

import pytest

from scripts.jev_v09.motor_loss import MotorLossModel, MotorLossParameters
from scripts.jev_v09.torque_split_optimizer import (
    DrivetrainParameters,
    MotorOperatingLimits,
    OptimizationStatus,
    TorqueSplitOptimizer,
)


def make_motor(parameter_set_id, *, a, b=1.5, c=0.02, d=8.0):
    return MotorLossModel(
        MotorLossParameters(
            a_w_per_nm2=a,
            b_w_per_rad_s=b,
            c_w_per_rad_s2=c,
            d_w=d,
            parameter_set_id=parameter_set_id,
            provenance="synthetic verification coefficients; not calibrated",
        )
    )


def make_limits(*, max_motoring_torque_nm=1000.0, max_regen_torque_nm=1000.0):
    return MotorOperatingLimits(
        max_motoring_torque_nm=max_motoring_torque_nm,
        max_regen_torque_nm=max_regen_torque_nm,
        max_angular_speed_rad_s=2000.0,
    )


def independent_dc_power(
    beta,
    *,
    demand_nm,
    front_speed_rad_s,
    rear_speed_rad_s,
    front_a,
    rear_a,
    gear_ratio=9.0,
    gear_efficiency=0.97,
    b=1.5,
    c=0.02,
    d=8.0,
    auxiliary_power_w=0.0,
):
    """Direct equation-based reference, independent of production helpers."""
    front_wheel_nm = beta * demand_nm
    rear_wheel_nm = (1.0 - beta) * demand_nm

    if demand_nm >= 0.0:
        front_shaft_nm = front_wheel_nm / (gear_ratio * gear_efficiency)
        rear_shaft_nm = rear_wheel_nm / (gear_ratio * gear_efficiency)
    else:
        front_shaft_nm = front_wheel_nm * gear_efficiency / gear_ratio
        rear_shaft_nm = rear_wheel_nm * gear_efficiency / gear_ratio

    front_mech_w = front_shaft_nm * front_speed_rad_s
    rear_mech_w = rear_shaft_nm * rear_speed_rad_s
    front_loss_w = (
        front_a * front_shaft_nm**2
        + b * abs(front_speed_rad_s)
        + c * front_speed_rad_s**2
        + d
    )
    rear_loss_w = (
        rear_a * rear_shaft_nm**2
        + b * abs(rear_speed_rad_s)
        + c * rear_speed_rad_s**2
        + d
    )
    return front_mech_w + front_loss_w + rear_mech_w + rear_loss_w + auxiliary_power_w


def test_symmetric_motors_have_analytical_half_split_and_dense_grid_reference():
    motor_a = 0.08
    intervals = 1000
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_symmetric_verify", a=motor_a),
        rear_motor=make_motor("rear_symmetric_verify", a=motor_a),
        front_limits=make_limits(),
        rear_limits=make_limits(),
        grid_intervals=intervals,
    )

    result = optimizer.optimize(300.0, 100.0, 100.0)

    # With identical motors, speeds, and drivetrains, the convex torque-loss
    # terms are minimised by dividing the demand equally.
    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == pytest.approx(0.5)

    dense_intervals = 100_000
    dense_best = min(
        (
            independent_dc_power(
                index / dense_intervals,
                demand_nm=300.0,
                front_speed_rad_s=100.0,
                rear_speed_rad_s=100.0,
                front_a=motor_a,
                rear_a=motor_a,
            ),
            index / dense_intervals,
        )
        for index in range(dense_intervals + 1)
    )
    assert dense_best[1] == pytest.approx(0.5)
    assert result.best_candidate.dc_terminal_power_w == pytest.approx(dense_best[0], abs=1e-8)


def test_asymmetric_motoring_optimum_matches_closed_form_and_independent_dense_grid():
    front_a = 0.12
    rear_a = 0.065
    intervals = 1000
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_verify", a=front_a),
        rear_motor=make_motor("rear_verify", a=rear_a),
        front_limits=make_limits(),
        rear_limits=make_limits(),
        drivetrain=DrivetrainParameters(),
        grid_intervals=intervals,
    )

    result = optimizer.optimize(300.0, 100.0, 100.0)

    # Equal speed and equal drivetrains make the linear mechanical-power term
    # constant in beta. Differentiating the remaining quadratic loss gives this.
    analytical_beta = rear_a / (front_a + rear_a)
    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert abs(result.best_candidate.beta - analytical_beta) <= (0.5 / intervals)

    # Independent dense-grid oracle: calculate the physical equations directly.
    dense_intervals = 200_000
    dense_best = min(
        (
            independent_dc_power(
                index / dense_intervals,
                demand_nm=300.0,
                front_speed_rad_s=100.0,
                rear_speed_rad_s=100.0,
                front_a=front_a,
                rear_a=rear_a,
            ),
            index / dense_intervals,
        )
        for index in range(dense_intervals + 1)
    )
    assert abs(result.best_candidate.beta - dense_best[1]) <= (0.5 / intervals + 1.0 / dense_intervals)
    assert result.best_candidate.dc_terminal_power_w <= dense_best[0] + 1e-3


def test_front_axle_only_is_the_optimum_when_front_has_no_quadratic_torque_loss():
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_zero_torque_loss", a=0.0),
        rear_motor=make_motor("rear_torque_loss", a=0.065),
        front_limits=make_limits(),
        rear_limits=make_limits(),
        grid_intervals=100,
    )

    result = optimizer.optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == 1.0


def test_rear_axle_only_is_the_optimum_when_rear_has_no_quadratic_torque_loss():
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_torque_loss", a=0.065),
        rear_motor=make_motor("rear_zero_torque_loss", a=0.0),
        front_limits=make_limits(),
        rear_limits=make_limits(),
        grid_intervals=100,
    )

    result = optimizer.optimize(300.0, 100.0, 100.0)

    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == 0.0


def test_front_motor_torque_limit_moves_optimum_to_feasible_grid_boundary():
    front_a = 0.12
    rear_a = 0.065
    intervals = 1000
    drivetrain = DrivetrainParameters()
    front_limits = make_limits(max_motoring_torque_nm=10.0)
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_limited", a=front_a),
        rear_motor=make_motor("rear_unlimited_for_test", a=rear_a),
        front_limits=front_limits,
        rear_limits=make_limits(),
        drivetrain=drivetrain,
        grid_intervals=intervals,
    )

    result = optimizer.optimize(300.0, 100.0, 100.0)

    # The front shaft torque is (beta * D) / (ratio * efficiency).
    # Its 10 Nm limit therefore caps beta at this independently derived value.
    beta_cap = (
        front_limits.max_motoring_torque_nm
        * drivetrain.front_gear_ratio
        * drivetrain.front_gear_efficiency
        / 300.0
    )
    feasible_grid_cap = int(beta_cap * intervals) / intervals
    unconstrained_beta = rear_a / (front_a + rear_a)

    assert unconstrained_beta > beta_cap
    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert result.best_candidate.beta == pytest.approx(feasible_grid_cap)
    assert result.best_candidate.beta <= beta_cap
    assert result.best_candidate.front_motor_torque_nm <= 10.0
    assert result.feasible_candidate_count > 0


def test_asymmetric_regeneration_matches_closed_form_and_independent_dense_grid():
    front_a = 0.12
    rear_a = 0.065
    intervals = 1000
    optimizer = TorqueSplitOptimizer(
        front_motor=make_motor("front_regen_verify", a=front_a),
        rear_motor=make_motor("rear_regen_verify", a=rear_a),
        front_limits=make_limits(),
        rear_limits=make_limits(),
        grid_intervals=intervals,
    )

    result = optimizer.optimize(-300.0, 100.0, 100.0)
    analytical_beta = rear_a / (front_a + rear_a)

    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert abs(result.best_candidate.beta - analytical_beta) <= (0.5 / intervals)
    assert result.best_candidate.dc_terminal_power_w < 0.0

    dense_intervals = 100_000
    dense_best = min(
        (
            independent_dc_power(
                index / dense_intervals,
                demand_nm=-300.0,
                front_speed_rad_s=100.0,
                rear_speed_rad_s=100.0,
                front_a=front_a,
                rear_a=rear_a,
            ),
            index / dense_intervals,
        )
        for index in range(dense_intervals + 1)
    )
    assert abs(result.best_candidate.beta - dense_best[1]) <= (0.5 / intervals + 1.0 / dense_intervals)
    assert result.best_candidate.dc_terminal_power_w <= dense_best[0] + 1e-3
