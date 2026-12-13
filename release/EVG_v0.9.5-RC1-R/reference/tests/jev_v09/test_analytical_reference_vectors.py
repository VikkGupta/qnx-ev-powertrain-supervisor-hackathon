"""Validate Python models against language-neutral analytical reference vectors.

The JSON vectors are the reference source. Expected values are calculated directly
from the equations, not by calling model helpers or copying runtime results.
"""

from __future__ import annotations

import json
from pathlib import Path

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


ROOT = Path(__file__).resolve().parents[2]
VECTOR_PATH = ROOT / "verification" / "jev_v09" / "analytical_reference_vectors_v1.json"
VECTORS = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
ABS_TOL = VECTORS["numeric_tolerance"]["absolute"]
REL_TOL = VECTORS["numeric_tolerance"]["relative"]


def assert_reference_close(actual: float, expected: float) -> None:
    """Apply the proposed shared C/Python absolute-plus-relative tolerance."""
    assert abs(actual - expected) <= ABS_TOL + REL_TOL * abs(expected)


def make_battery_parameters() -> BatteryParameters:
    raw = VECTORS["battery_parameters"]
    return BatteryParameters(
        capacity_ah=raw["capacity_ah"],
        ocv_soc_voltage_points=tuple(tuple(point) for point in raw["ocv_soc_voltage_points"]),
        resistance_ref_ohm=raw["resistance_ref_ohm"],
        parameter_set_id=raw["parameter_set_id"],
        provenance=raw["provenance"],
        reference_temperature_c=raw["reference_temperature_c"],
        resistance_temp_coefficient_per_c=raw["resistance_temp_coefficient_per_c"],
    )


def make_battery(limits: dict | None = None) -> BatteryModel:
    return BatteryModel(
        make_battery_parameters(),
        BatteryOperatingLimits(**(limits or VECTORS["standard_battery_limits"])),
    )


def make_motor(raw: dict) -> MotorLossModel:
    return MotorLossModel(MotorLossParameters(**raw))


def battery_reference_ocv_and_resistance(soc: float, temperature_c: float) -> tuple[float, float]:
    """Independently interpolate the vector's OCV curve and calculate R(T)."""
    parameters = VECTORS["battery_parameters"]
    points = parameters["ocv_soc_voltage_points"]

    if soc == 0.0:
        ocv = points[0][1]
    elif soc == 1.0:
        ocv = points[-1][1]
    else:
        for (soc0, voltage0), (soc1, voltage1) in zip(points, points[1:]):
            if soc0 <= soc <= soc1:
                fraction = (soc - soc0) / (soc1 - soc0)
                ocv = voltage0 + fraction * (voltage1 - voltage0)
                break
        else:
            raise AssertionError("Reference SOC is outside the OCV curve")

    resistance = parameters["resistance_ref_ohm"] * (
        1.0
        + parameters["resistance_temp_coefficient_per_c"]
        * (parameters["reference_temperature_c"] - temperature_c)
    )
    return ocv, resistance


@pytest.mark.parametrize(
    "case",
    VECTORS["motor_loss_cases"],
    ids=lambda case: case["id"],
)
def test_motor_loss_matches_independent_analytical_vectors(case: dict) -> None:
    evaluation = make_motor(case["parameters"]).evaluate(
        torque_nm=case["input"]["torque_nm"],
        angular_speed_rad_s=case["input"]["angular_speed_rad_s"],
    )

    for field, expected in case["expected"].items():
        assert_reference_close(getattr(evaluation, field), expected)


@pytest.mark.parametrize(
    "case",
    VECTORS["battery_valid_cases"],
    ids=lambda case: case["id"],
)
def test_battery_valid_operating_points_match_independent_vectors(case: dict) -> None:
    operating_point = case["input"]
    expected = case["expected"]

    # Independently validate OCV, R(T), and the quadratic discriminant.
    ocv, resistance = battery_reference_ocv_and_resistance(
        operating_point["soc"], operating_point["temperature_c"]
    )
    discriminant = ocv**2 - 4.0 * resistance * operating_point["terminal_power_demand_w"]
    assert_reference_close(ocv, expected["ocv_v"])
    assert_reference_close(resistance, expected["resistance_ohm"])
    assert_reference_close(discriminant, expected["discriminant_v2"])

    evaluation = make_battery().evaluate(
        terminal_power_demand_w=operating_point["terminal_power_demand_w"],
        soc=operating_point["soc"],
        temperature_c=operating_point["temperature_c"],
    )
    assert evaluation.status is BatteryFeasibilityStatus.VALID

    for field in (
        "current_a",
        "terminal_voltage_v",
        "chemical_power_w",
        "resistive_loss_w",
    ):
        assert_reference_close(getattr(evaluation, field), expected[field])

    assert_reference_close(
        evaluation.chemical_power_w,
        operating_point["terminal_power_demand_w"] + evaluation.resistive_loss_w,
    )


def test_weak_regeneration_can_still_request_positive_battery_power() -> None:
    motor_case = next(
        case for case in VECTORS["motor_loss_cases"]
        if case["id"] == "motor_weak_regeneration_loss_exceeds_recovery"
    )
    battery_case = next(
        case for case in VECTORS["battery_valid_cases"]
        if case["id"] == "battery_small_positive_terminal_power_after_weak_regeneration"
    )
    motor_evaluation = make_motor(motor_case["parameters"]).evaluate(
        torque_nm=motor_case["input"]["torque_nm"],
        angular_speed_rad_s=motor_case["input"]["angular_speed_rad_s"],
    )

    assert motor_evaluation.mechanical_power_w < 0.0
    assert motor_evaluation.dc_power_w > 0.0
    assert_reference_close(motor_evaluation.dc_power_w, battery_case["input"]["terminal_power_demand_w"])

    battery_point = battery_case["input"]
    battery_evaluation = make_battery().evaluate(
        terminal_power_demand_w=motor_evaluation.dc_power_w,
        soc=battery_point["soc"],
        temperature_c=battery_point["temperature_c"],
    )
    assert battery_evaluation.status is BatteryFeasibilityStatus.VALID
    assert battery_evaluation.current_a > 0.0
    assert_reference_close(
        battery_evaluation.chemical_power_w,
        battery_case["expected"]["chemical_power_w"],
    )


@pytest.mark.parametrize(
    "case",
    VECTORS["battery_infeasible_cases"],
    ids=lambda case: case["id"],
)
def test_battery_infeasible_points_are_rejected(case: dict) -> None:
    operating_point = case["input"]
    evaluation = make_battery(case["limits"]).evaluate(
        terminal_power_demand_w=operating_point["terminal_power_demand_w"],
        soc=operating_point["soc"],
        temperature_c=operating_point["temperature_c"],
    )

    assert evaluation.status is BatteryFeasibilityStatus.INFEASIBLE
    expected_reason = case["expected_reason_contains"]
    assert any(expected_reason in reason for reason in evaluation.rejection_reasons)


@pytest.mark.parametrize(
    "case",
    VECTORS["combined_axle_cases"],
    ids=lambda case: case["id"],
)
def test_combined_axle_power_chain_matches_independent_vectors(case: dict) -> None:
    operating_point = case["input"]
    expected = case["expected"]
    demand = operating_point["total_wheel_torque_demand_nm"]
    beta = operating_point["beta"]
    gear_ratio = operating_point["gear_ratio"]
    gear_efficiency = operating_point["gear_efficiency"]

    front_wheel_torque = beta * demand
    rear_wheel_torque = (1.0 - beta) * demand

    if demand >= 0.0:
        front_shaft_torque = front_wheel_torque / (gear_ratio * gear_efficiency)
        rear_shaft_torque = rear_wheel_torque / (gear_ratio * gear_efficiency)
    else:
        front_shaft_torque = front_wheel_torque * gear_efficiency / gear_ratio
        rear_shaft_torque = rear_wheel_torque * gear_efficiency / gear_ratio

    assert_reference_close(front_wheel_torque, expected["front_wheel_torque_nm"])
    assert_reference_close(rear_wheel_torque, expected["rear_wheel_torque_nm"])
    assert_reference_close(front_shaft_torque, expected["front_shaft_torque_nm"])
    assert_reference_close(rear_shaft_torque, expected["rear_shaft_torque_nm"])

    front = make_motor(case["front_motor"]).evaluate(
        front_shaft_torque, operating_point["front_motor_speed_rad_s"]
    )
    rear = make_motor(case["rear_motor"]).evaluate(
        rear_shaft_torque, operating_point["rear_motor_speed_rad_s"]
    )

    for axle_name, evaluation in (("front", front), ("rear", rear)):
        for field in ("mechanical_power_w", "loss_power_w", "dc_power_w"):
            assert_reference_close(
                getattr(evaluation, field),
                expected[f"{axle_name}_{field}"],
            )

    terminal_power = (
        front.dc_power_w + rear.dc_power_w + operating_point["auxiliary_power_w"]
    )
    assert_reference_close(terminal_power, expected["combined_terminal_power_w"])

    battery_evaluation = make_battery().evaluate(
        terminal_power_demand_w=terminal_power,
        soc=operating_point["soc"],
        temperature_c=operating_point["temperature_c"],
    )
    assert battery_evaluation.status is BatteryFeasibilityStatus.VALID
    for field in (
        "current_a",
        "terminal_voltage_v",
        "chemical_power_w",
        "resistive_loss_w",
    ):
        assert_reference_close(
            getattr(battery_evaluation, field),
            expected[f"battery_{field}"],
        )


@pytest.mark.parametrize(
    "case",
    VECTORS["optimizer_analytical_cases"],
    ids=lambda case: case["id"],
)
def test_optimizer_matches_closed_form_asymmetric_quadratic_split(case: dict) -> None:
    front_motor = MotorLossModel(
        MotorLossParameters(
            a_w_per_nm2=case["front_a_w_per_nm2"],
            b_w_per_rad_s=0.0,
            c_w_per_rad_s2=0.0,
            d_w=0.0,
            parameter_set_id="ref_optimizer_front",
            provenance="Synthetic analytical reference vector.",
        )
    )
    rear_motor = MotorLossModel(
        MotorLossParameters(
            a_w_per_nm2=case["rear_a_w_per_nm2"],
            b_w_per_rad_s=0.0,
            c_w_per_rad_s2=0.0,
            d_w=0.0,
            parameter_set_id="ref_optimizer_rear",
            provenance="Synthetic analytical reference vector.",
        )
    )
    limits = MotorOperatingLimits(
        max_motoring_torque_nm=1000.0,
        max_regen_torque_nm=1000.0,
        max_angular_speed_rad_s=2000.0,
    )
    optimizer = TorqueSplitOptimizer(
        front_motor=front_motor,
        rear_motor=rear_motor,
        front_limits=limits,
        rear_limits=limits,
        drivetrain=DrivetrainParameters(),
        grid_intervals=case["input"]["grid_intervals"],
    )
    result = optimizer.optimize(
        total_wheel_torque_demand_nm=case["input"]["total_wheel_torque_demand_nm"],
        front_motor_speed_rad_s=case["input"]["front_motor_speed_rad_s"],
        rear_motor_speed_rad_s=case["input"]["rear_motor_speed_rad_s"],
        auxiliary_power_w=case["input"]["auxiliary_power_w"],
    )

    assert result.status is OptimizationStatus.VALID
    assert result.best_candidate is not None
    assert_reference_close(result.best_candidate.beta, case["expected_beta"])


@pytest.mark.parametrize(
    "case",
    VECTORS["energy_accounting_examples"],
    ids=lambda case: case["id"],
)
def test_energy_accounting_reference_arithmetic(case: dict) -> None:
    """Check language-neutral energy-vector arithmetic; accumulator state is tested separately."""
    operating_point = case["input"]
    expected = case["expected"]
    duration = operating_point["duration_s"]

    terminal_wh = operating_point["terminal_power_w"] * duration / 3600.0
    chemical_wh = operating_point["chemical_power_w"] * duration / 3600.0
    discharge_wh = max(operating_point["chemical_power_w"], 0.0) * duration / 3600.0
    recovered_wh = max(-operating_point["chemical_power_w"], 0.0) * duration / 3600.0
    loss_wh = operating_point["resistive_loss_w"] * duration / 3600.0

    if operating_point["committed"]:
        actual = {
            "terminal_net_wh": terminal_wh,
            "chemical_net_wh": chemical_wh,
            "discharge_chemical_wh": discharge_wh,
            "recovered_chemical_wh": recovered_wh,
            "resistive_loss_wh": loss_wh,
            "elapsed_seconds": duration,
        }
    else:
        actual = {
            "terminal_net_wh": 0.0,
            "chemical_net_wh": 0.0,
            "discharge_chemical_wh": 0.0,
            "recovered_chemical_wh": 0.0,
            "resistive_loss_wh": 0.0,
            "elapsed_seconds": 0.0,
        }

    for field, expected_value in expected.items():
        assert_reference_close(actual[field], expected_value)

    assert_reference_close(
        actual["chemical_net_wh"],
        actual["discharge_chemical_wh"] - actual["recovered_chemical_wh"],
    )
