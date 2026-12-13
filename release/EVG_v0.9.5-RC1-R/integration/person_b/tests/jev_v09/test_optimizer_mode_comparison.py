"""Tests for the B1.5 motor-only vs battery-aware comparison experiment."""

import pytest

from scripts.jev_v09.compare_optimizer_modes import (
    SCENARIOS,
    run_comparison_suite,
)
from scripts.jev_v09.torque_split_optimizer import OptimizationStatus


def _row(rows, scenario_name):
    return next(row for row in rows if row.scenario.name == scenario_name)


def test_comparison_suite_contains_four_intended_scenarios():
    assert [scenario.name for scenario in SCENARIOS] == [
        "propulsion_unrestricted",
        "regeneration_unrestricted",
        "propulsion_limited_discharge",
        "regeneration_limited_charge",
    ]


def test_unrestricted_propulsion_and_regeneration_preserve_optimizer_result():
    rows = run_comparison_suite(grid_intervals=100)

    for scenario_name in ("propulsion_unrestricted", "regeneration_unrestricted"):
        row = _row(rows, scenario_name)
        assert row.motor_only.status is OptimizationStatus.VALID
        assert row.battery_aware.status is OptimizationStatus.VALID
        assert row.motor_only.best_candidate is not None
        assert row.battery_aware.best_candidate is not None
        assert row.motor_only.best_candidate.beta == pytest.approx(
            row.battery_aware.best_candidate.beta
        )
        assert row.battery_aware.feasible_candidate_count == row.battery_aware.candidate_count


def test_discharge_limit_filters_some_candidates_without_changing_best_split():
    row = _row(run_comparison_suite(grid_intervals=100), "propulsion_limited_discharge")

    assert row.motor_only.status is OptimizationStatus.VALID
    assert row.battery_aware.status is OptimizationStatus.VALID
    assert row.motor_only.best_candidate is not None
    assert row.battery_aware.best_candidate is not None
    assert row.battery_aware.feasible_candidate_count < row.battery_aware.candidate_count
    assert row.battery_aware.feasible_candidate_count > 0
    assert row.battery_aware.best_candidate.beta == pytest.approx(
        row.motor_only.best_candidate.beta
    )
    assert any(reason.startswith("battery_") for reason in row.battery_aware.rejection_reasons)


def test_charge_limit_rejects_motor_only_regen_optimum_and_changes_best_split():
    row = _row(run_comparison_suite(grid_intervals=100), "regeneration_limited_charge")

    assert row.motor_only.status is OptimizationStatus.VALID
    assert row.battery_aware.status is OptimizationStatus.VALID
    assert row.motor_only.best_candidate is not None
    assert row.battery_aware.best_candidate is not None
    assert row.battery_aware.feasible_candidate_count < row.battery_aware.candidate_count
    assert row.battery_aware.best_candidate.beta != pytest.approx(
        row.motor_only.best_candidate.beta
    )
    assert row.battery_aware.best_candidate.dc_terminal_power_w >= -3150.0
    assert row.battery_aware.best_candidate.battery_chemical_power_w is not None
    assert any(
        reason.startswith("battery_charge_")
        for reason in row.battery_aware.rejection_reasons
    )


def test_motor_only_results_do_not_report_battery_objective_values():
    rows = run_comparison_suite(grid_intervals=20)
    for row in rows:
        if row.motor_only.best_candidate is not None:
            assert row.motor_only.best_candidate.battery_chemical_power_w is None
        assert row.motor_only.objective_name == "dc_terminal_power_w"
        assert row.battery_aware.objective_name == "battery_chemical_power_w"