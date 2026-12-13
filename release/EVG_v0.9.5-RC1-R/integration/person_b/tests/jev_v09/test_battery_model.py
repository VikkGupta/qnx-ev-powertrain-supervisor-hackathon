"""Tests for the provisional Thevenin battery model and signed energy accounting."""

from dataclasses import FrozenInstanceError
import math

import pytest

from scripts.jev_v09.battery_model import (
    BatteryEnergyAccumulator,
    BatteryFeasibilityStatus,
    BatteryModel,
    BatteryOperatingLimits,
    BatteryParameters,
)


def make_parameters(**overrides):
    values = {
        "capacity_ah": 120.0,
        "ocv_soc_voltage_points": ((0.0, 620.0), (0.5, 713.0), (1.0, 806.0)),
        "resistance_ref_ohm": 0.035,
        "parameter_set_id": "synthetic_battery_demo_v1",
        "provenance": "synthetic/prototype test values; not calibrated vehicle data",
        "reference_temperature_c": 25.0,
        "resistance_temp_coefficient_per_c": 0.006,
    }
    values.update(overrides)
    return BatteryParameters(**values)


def make_limits(**overrides):
    values = {
        "max_discharge_current_a": 360.0,
        "max_charge_current_a": 200.0,
        "max_discharge_power_w": 250_000.0,
        "max_charge_power_w": 140_000.0,
    }
    values.update(overrides)
    return BatteryOperatingLimits(**values)


def make_battery(parameters=None, limits=None):
    return BatteryModel(parameters or make_parameters(), limits or make_limits())


def test_ocv_is_interpolated_linearly_between_soc_points():
    result = make_battery().evaluate(10_000.0, soc=0.25, temperature_c=25.0)
    assert result.open_circuit_voltage_v == pytest.approx(666.5)


def test_ocv_curve_endpoints_are_used_at_zero_and_full_soc():
    battery = make_battery()
    low = battery.evaluate(1_000.0, soc=0.0, temperature_c=25.0)
    high = battery.evaluate(1_000.0, soc=1.0, temperature_c=25.0)
    assert low.open_circuit_voltage_v == pytest.approx(620.0)
    assert high.open_circuit_voltage_v == pytest.approx(806.0)


def test_resistance_equals_reference_value_at_reference_temperature():
    result = make_battery().evaluate(10_000.0, soc=0.5, temperature_c=25.0)
    assert result.resistance_ohm == pytest.approx(0.035)


def test_colder_temperature_increases_resistance_under_provisional_model():
    cold = make_battery().evaluate(10_000.0, soc=0.5, temperature_c=0.0)
    reference = make_battery().evaluate(10_000.0, soc=0.5, temperature_c=25.0)
    assert cold.resistance_ohm == pytest.approx(0.04025)
    assert cold.resistance_ohm > reference.resistance_ohm


def test_discharge_current_uses_stable_quadratic_root():
    power = 50_000.0
    result = make_battery().evaluate(power, soc=0.5, temperature_c=25.0)
    expected = 2.0 * power / (713.0 + math.sqrt(713.0**2 - 4.0 * 0.035 * power))
    assert result.status is BatteryFeasibilityStatus.VALID
    assert result.current_a == pytest.approx(expected)
    assert result.current_a > 0.0


def test_terminal_voltage_and_power_reconstruct_demand():
    power = 50_000.0
    result = make_battery().evaluate(power, soc=0.5, temperature_c=25.0)
    assert result.terminal_voltage_v * result.current_a == pytest.approx(power)
    assert result.terminal_voltage_v == pytest.approx(
        result.open_circuit_voltage_v - result.current_a * result.resistance_ohm
    )


def test_chemical_power_equals_terminal_power_plus_internal_resistive_loss():
    result = make_battery().evaluate(50_000.0, soc=0.5, temperature_c=25.0)
    assert result.chemical_power_w == pytest.approx(
        result.terminal_power_demand_w + result.resistive_loss_w
    )
    assert result.resistive_loss_w > 0.0


def test_charging_keeps_negative_current_and_negative_chemical_power():
    result = make_battery().evaluate(-50_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.VALID
    assert result.operation == "charge"
    assert result.current_a < 0.0
    assert result.chemical_power_w < 0.0
    assert result.resistive_loss_w > 0.0
    assert result.terminal_voltage_v > result.open_circuit_voltage_v


def test_idle_power_produces_zero_current_and_zero_resistive_loss():
    result = make_battery().evaluate(0.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.VALID
    assert result.operation == "idle"
    assert result.current_a == 0.0
    assert result.chemical_power_w == 0.0
    assert result.resistive_loss_w == 0.0


def test_discharge_power_limit_returns_explicit_infeasible_result():
    result = make_battery().evaluate(260_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.INFEASIBLE
    assert "discharge_power_limit" in result.rejection_reasons
    assert result.current_a is None


def test_charge_power_limit_returns_explicit_infeasible_result():
    result = make_battery().evaluate(-150_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.INFEASIBLE
    assert "charge_power_limit" in result.rejection_reasons


def test_negative_discriminant_returns_explicit_infeasible_result():
    limits = make_limits(max_discharge_power_w=4_000_000.0)
    result = make_battery(limits=limits).evaluate(4_000_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.INFEASIBLE
    assert "power_discriminant_negative" in result.rejection_reasons
    assert result.current_a is None


def test_discharge_current_limit_is_enforced():
    limits = make_limits(max_discharge_current_a=50.0, max_discharge_power_w=100_000.0)
    result = make_battery(limits=limits).evaluate(50_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.INFEASIBLE
    assert "discharge_current_limit" in result.rejection_reasons
    assert result.current_a > 50.0


def test_charge_current_limit_is_enforced():
    limits = make_limits(max_charge_current_a=50.0, max_charge_power_w=100_000.0)
    result = make_battery(limits=limits).evaluate(-50_000.0, soc=0.5, temperature_c=25.0)
    assert result.status is BatteryFeasibilityStatus.INFEASIBLE
    assert "charge_current_limit" in result.rejection_reasons
    assert result.current_a < -50.0


@pytest.mark.parametrize("soc", [-0.01, 1.01])
def test_soc_outside_physical_range_is_rejected(soc):
    with pytest.raises(ValueError, match="soc must be between"):
        make_battery().evaluate(1_000.0, soc=soc, temperature_c=25.0)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_power_or_temperature_is_rejected(value):
    with pytest.raises(ValueError, match="finite"):
        make_battery().evaluate(value, soc=0.5, temperature_c=25.0)
    with pytest.raises(ValueError, match="finite"):
        make_battery().evaluate(1_000.0, soc=0.5, temperature_c=value)


def test_invalid_resistance_temperature_domain_is_rejected():
    with pytest.raises(ValueError, match="positive-resistance model domain"):
        make_battery().evaluate(1_000.0, soc=0.5, temperature_c=300.0)


def test_parameters_reject_nonpositive_capacity_and_resistance():
    with pytest.raises(ValueError, match="capacity_ah"):
        make_parameters(capacity_ah=0.0)
    with pytest.raises(ValueError, match="resistance_ref_ohm"):
        make_parameters(resistance_ref_ohm=0.0)


def test_ocv_curve_must_cover_soc_endpoints():
    with pytest.raises(ValueError, match="SOC endpoints"):
        make_parameters(ocv_soc_voltage_points=((0.1, 650.0), (1.0, 806.0)))


def test_ocv_curve_requires_increasing_soc_and_non_decreasing_voltage():
    with pytest.raises(ValueError, match="strictly increasing"):
        make_parameters(ocv_soc_voltage_points=((0.0, 620.0), (0.5, 700.0), (0.5, 710.0), (1.0, 806.0)))
    with pytest.raises(ValueError, match="non-decreasing"):
        make_parameters(ocv_soc_voltage_points=((0.0, 620.0), (0.5, 720.0), (1.0, 700.0)))


def test_parameter_provenance_is_required():
    with pytest.raises(ValueError, match="provenance"):
        make_parameters(provenance=" ")


def test_battery_parameter_object_is_immutable():
    params = make_parameters()
    with pytest.raises(FrozenInstanceError):
        params.capacity_ah = 100.0


def test_energy_accumulator_counts_only_committed_steps():
    battery = make_battery()
    evaluation = battery.evaluate(50_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(evaluation, 0.001, committed=True)
    accumulator.record_step(None, 0.001, committed=False)  # blocked/skipped step
    snapshot = accumulator.snapshot()
    assert snapshot.committed_steps == 1
    assert snapshot.ignored_steps == 1
    assert snapshot.elapsed_seconds == pytest.approx(0.001)
    assert snapshot.chemical_net_energy_wh == pytest.approx(evaluation.chemical_power_w * 0.001 / 3600.0)


def test_discharge_step_accumulates_positive_chemical_discharge_energy():
    evaluation = make_battery().evaluate(50_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(evaluation, 1.0, committed=True)
    snapshot = accumulator.snapshot()
    assert snapshot.discharge_chemical_energy_wh > 0.0
    assert snapshot.recovered_chemical_energy_wh == 0.0
    assert snapshot.chemical_net_energy_wh == pytest.approx(snapshot.discharge_chemical_energy_wh)


def test_regen_step_accumulates_positive_recovered_energy_and_negative_net_energy():
    evaluation = make_battery().evaluate(-50_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(evaluation, 1.0, committed=True)
    snapshot = accumulator.snapshot()
    assert snapshot.recovered_chemical_energy_wh > 0.0
    assert snapshot.discharge_chemical_energy_wh == 0.0
    assert snapshot.chemical_net_energy_wh < 0.0
    assert snapshot.chemical_net_energy_wh == pytest.approx(-snapshot.recovered_chemical_energy_wh)


def test_mixed_discharge_and_regeneration_obey_signed_energy_identity():
    battery = make_battery()
    discharge = battery.evaluate(50_000.0, soc=0.5, temperature_c=25.0)
    regen = battery.evaluate(-20_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(discharge, 2.0, committed=True)
    accumulator.record_step(regen, 1.0, committed=True)
    snapshot = accumulator.snapshot()
    assert snapshot.chemical_net_energy_wh == pytest.approx(
        snapshot.discharge_chemical_energy_wh - snapshot.recovered_chemical_energy_wh
    )
    assert snapshot.chemical_net_energy_wh == pytest.approx(
        snapshot.terminal_net_energy_wh + snapshot.resistive_loss_energy_wh
    )
    assert snapshot.committed_steps == 2
    assert snapshot.elapsed_seconds == pytest.approx(3.0)


def test_uncommitted_step_does_not_add_time_or_energy_even_with_evaluation():
    evaluation = make_battery().evaluate(25_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(evaluation, 0.001, committed=False)
    snapshot = accumulator.snapshot()
    assert snapshot.ignored_steps == 1
    assert snapshot.committed_steps == 0
    assert snapshot.elapsed_seconds == 0.0
    assert snapshot.terminal_net_energy_wh == 0.0
    assert snapshot.chemical_net_energy_wh == 0.0


def test_infeasible_battery_step_cannot_be_recorded_as_committed():
    evaluation = make_battery().evaluate(300_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    with pytest.raises(ValueError, match="cannot be committed"):
        accumulator.record_step(evaluation, 0.001, committed=True)
    assert accumulator.snapshot().committed_steps == 0


@pytest.mark.parametrize("duration", [0.0, -0.001, float("nan"), float("inf")])
def test_invalid_step_duration_is_rejected(duration):
    with pytest.raises(ValueError):
        BatteryEnergyAccumulator().record_step(None, duration, committed=False)


def test_committed_step_requires_valid_evaluation():
    with pytest.raises(TypeError, match="requires a BatteryEvaluation"):
        BatteryEnergyAccumulator().record_step(None, 0.001, committed=True)


def test_accumulator_reset_clears_all_energy_and_step_counters():
    evaluation = make_battery().evaluate(10_000.0, soc=0.5, temperature_c=25.0)
    accumulator = BatteryEnergyAccumulator()
    accumulator.record_step(evaluation, 1.0, committed=True)
    accumulator.record_step(None, 0.001, committed=False)
    accumulator.reset()
    snapshot = accumulator.snapshot()
    assert snapshot.committed_steps == 0
    assert snapshot.ignored_steps == 0
    assert snapshot.elapsed_seconds == 0.0
    assert snapshot.chemical_net_energy_wh == 0.0
