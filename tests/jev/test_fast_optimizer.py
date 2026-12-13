"""Parity tests for Person B's faster v0.9.5 optimizer candidate."""

import math
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jev.optimizer.battery_model import (
    BatteryModel,
    BatteryOperatingLimits,
    BatteryParameters,
)
from jev.optimizer.motor_loss import (
    MotorLossModel,
    MotorLossParameters,
)
from jev.optimizer.torque_split_optimizer import (
    DrivetrainParameters,
    MotorOperatingLimits,
    OptimizationStatus,
    TorqueSplitOptimizer,
)
from jev.optimizer.fast_optimizer import FastTorqueSplitOptimizer


def make_motor(name, a=0.12, b=1.5, c=0.02, d=8.0):
    return MotorLossModel(MotorLossParameters(
        a_w_per_nm2=a,
        b_w_per_rad_s=b,
        c_w_per_rad_s2=c,
        d_w=d,
        parameter_set_id=f"{name}-test-v1",
        provenance="synthetic test coefficients; not measured or calibrated",
    ))


def make_battery(soc=0.5, temp=25.0, *, max_discharge=150_000.0, max_charge=100_000.0,
                 max_discharge_current=300.0, max_charge_current=200.0):
    del soc, temp  # SOC/temperature are per-call inputs, not battery parameters.
    params = BatteryParameters(
        capacity_ah=100.0,
        ocv_soc_voltage_points=((0.0, 620.0), (0.5, 713.0), (1.0, 806.0)),
        resistance_ref_ohm=0.035,
        parameter_set_id="synthetic-test-battery-v1",
        provenance="synthetic test battery; not measured or calibrated",
    )
    limits = BatteryOperatingLimits(
        max_discharge_current_a=max_discharge_current,
        max_charge_current_a=max_charge_current,
        max_discharge_power_w=max_discharge,
        max_charge_power_w=max_charge,
    )
    return BatteryModel(params, limits)


def make_pair(*, battery=None, front_a=0.12, rear_a=0.065,
              front_limits=None, rear_limits=None, grid=200):
    front = make_motor("front", a=front_a)
    rear = make_motor("rear", a=rear_a)
    default_limits = MotorOperatingLimits(150.0, 150.0, 1700.0)
    front_limits = front_limits or default_limits
    rear_limits = rear_limits or default_limits
    drivetrain = DrivetrainParameters(9.0, 9.0, 0.97, 0.97)
    kwargs = dict(
        front_motor=front,
        rear_motor=rear,
        front_limits=front_limits,
        rear_limits=rear_limits,
        drivetrain=drivetrain,
        grid_intervals=grid,
        battery_model=battery,
    )
    return TorqueSplitOptimizer(**kwargs), FastTorqueSplitOptimizer(**kwargs)


def assert_results_match(reference, fast):
    assert fast.status is reference.status
    assert fast.candidate_count == reference.candidate_count
    assert fast.feasible_candidate_count == reference.feasible_candidate_count
    assert fast.grid_intervals == reference.grid_intervals
    assert fast.rejection_reasons == reference.rejection_reasons
    assert fast.objective_name == reference.objective_name
    assert fast.feasibility_scope == reference.feasibility_scope

    if reference.best_candidate is None:
        assert fast.best_candidate is None
        return

    assert fast.best_candidate is not None
    a = reference.best_candidate
    b = fast.best_candidate
    for name in a.__dataclass_fields__:
        av = getattr(a, name)
        bv = getattr(b, name)
        if av is None or bv is None:
            assert av is bv
        else:
            assert bv == pytest.approx(av, rel=1e-12, abs=1e-9), name


def test_motor_only_motoring_regeneration_and_zero_demand_match():
    reference, fast = make_pair(grid=200)
    for demand, wf, wr, aux in (
        (300.0, 320.0, 315.0, 1500.0),
        (-240.0, 450.0, 410.0, 1500.0),
        (0.0, 100.0, 120.0, 1500.0),
        (450.0, 700.0, 500.0, 800.0),
        (-100.0, 50.0, 90.0, 0.0),
    ):
        expected = reference.optimize(demand, wf, wr, aux)
        actual = fast.optimize(demand, wf, wr, aux)
        assert_results_match(expected, actual)


def test_battery_aware_drive_and_regen_match_with_active_limits():
    battery = make_battery(max_discharge=12_000.0, max_charge=5_000.0,
                           max_discharge_current=80.0, max_charge_current=40.0)
    reference, fast = make_pair(battery=battery, grid=200)
    for demand, wf, wr, soc, temp in (
        (300.0, 320.0, 320.0, 0.50, 25.0),
        (-300.0, 320.0, 320.0, 0.50, 25.0),
        (200.0, 800.0, 700.0, 0.20, -5.0),
        (-180.0, 600.0, 650.0, 0.90, 45.0),
        (500.0, 900.0, 850.0, 0.50, 25.0),
    ):
        expected = reference.optimize(
            demand, wf, wr, 1500.0,
            battery_soc=soc, battery_temperature_c=temp,
        )
        actual = fast.optimize(
            demand, wf, wr, 1500.0,
            battery_soc=soc, battery_temperature_c=temp,
        )
        assert_results_match(expected, actual)


def test_no_feasible_battery_candidate_matches_reference():
    battery = make_battery(max_discharge=1.0, max_charge=1.0,
                           max_discharge_current=0.1, max_charge_current=0.1)
    reference, fast = make_pair(battery=battery, grid=200)
    expected = reference.optimize(300.0, 320.0, 320.0, 1500.0,
                                  battery_soc=0.5, battery_temperature_c=25.0)
    actual = fast.optimize(300.0, 320.0, 320.0, 1500.0,
                           battery_soc=0.5, battery_temperature_c=25.0)
    assert_results_match(expected, actual)
    assert actual.status is OptimizationStatus.INFEASIBLE


def test_motor_limit_boundary_and_infeasible_case_match():
    tight = MotorOperatingLimits(10.0, 10.0, 500.0)
    reference, fast = make_pair(front_limits=tight, rear_limits=tight, grid=200)
    assert_results_match(
        reference.optimize(300.0, 100.0, 100.0),
        fast.optimize(300.0, 100.0, 100.0),
    )


def test_adaptive_front_rear_coefficients_match_reference():
    battery = make_battery()
    reference, fast = make_pair(battery=battery, front_a=0.14, rear_a=0.055)
    kwargs = dict(battery_soc=0.72, battery_temperature_c=31.0)
    assert_results_match(
        reference.optimize(380.0, 500.0, 460.0, 1500.0, **kwargs),
        fast.optimize(380.0, 500.0, 460.0, 1500.0, **kwargs),
    )


def test_randomized_reference_parity_for_nominal_and_adaptive_coefficients():
    rng = random.Random(20261211)
    for case in range(120):
        battery = make_battery(
            max_discharge=rng.uniform(8_000.0, 90_000.0),
            max_charge=rng.uniform(3_000.0, 50_000.0),
            max_discharge_current=rng.uniform(30.0, 250.0),
            max_charge_current=rng.uniform(20.0, 180.0),
        )
        front_a = rng.uniform(0.06, 0.20)
        rear_a = rng.uniform(0.04, 0.15)
        reference, fast = make_pair(
            battery=battery,
            front_a=front_a,
            rear_a=rear_a,
            grid=200,
        )
        demand = rng.uniform(-500.0, 700.0)
        wf = rng.uniform(0.0, 1400.0)
        wr = rng.uniform(0.0, 1400.0)
        soc = rng.uniform(0.05, 0.95)
        temp = rng.uniform(-20.0, 60.0)
        aux = rng.uniform(0.0, 2500.0)
        expected = reference.optimize(
            demand, wf, wr, aux, battery_soc=soc, battery_temperature_c=temp
        )
        actual = fast.optimize(
            demand, wf, wr, aux, battery_soc=soc, battery_temperature_c=temp
        )
        try:
            assert_results_match(expected, actual)
        except AssertionError as exc:
            raise AssertionError(f"random parity case {case} failed: {exc}") from exc


@pytest.mark.parametrize(
    "args,kwargs,exception",
    [
        ((float("nan"), 100.0, 100.0), {}, ValueError),
        ((100.0, float("inf"), 100.0), {}, ValueError),
        ((100.0, -1.0, 100.0), {}, ValueError),
        ((100.0, 100.0, 100.0), {"auxiliary_power_w": -1.0}, ValueError),
        ((True, 100.0, 100.0), {}, TypeError),
    ],
)
def test_invalid_inputs_keep_reference_exception_type(args, kwargs, exception):
    reference, fast = make_pair()
    with pytest.raises(exception):
        reference.optimize(*args, **kwargs)
    with pytest.raises(exception):
        fast.optimize(*args, **kwargs)


def test_battery_inputs_are_required_and_validated_like_reference():
    battery = make_battery()
    reference, fast = make_pair(battery=battery)
    for optimizer in (reference, fast):
        with pytest.raises(ValueError, match="battery_soc and battery_temperature_c are required"):
            optimizer.optimize(100.0, 100.0, 100.0)
        with pytest.raises(ValueError, match="battery_soc must be between 0 and 1"):
            optimizer.optimize(100.0, 100.0, 100.0,
                               battery_soc=1.1, battery_temperature_c=25.0)


def test_exact_grid_and_candidate_count_are_retained():
    reference, fast = make_pair(grid=200)
    expected = reference.optimize(300.0, 320.0, 320.0)
    actual = fast.optimize(300.0, 320.0, 320.0)
    assert_results_match(expected, actual)
    assert actual.candidate_count == 201
