"""Compare motor-only and battery-aware torque-split optimisation modes.

The paired runs within each scenario use the same synthetic front/rear motor models, drivetrain,
wheel-torque demand, motor speeds, auxiliary load, and beta grid in both modes.
Across scenarios, demand sign, auxiliary load and battery limits define each test case; motor models, speeds, drivetrain, SOC, temperature and grid size remain fixed.

The coefficients and limits are illustrative test parameters, not calibrated
or approved vehicle data. Run from the repository root:

    python -m scripts.jev_v09.compare_optimizer_modes
"""

from __future__ import annotations

from dataclasses import dataclass

from scripts.jev_v09.battery_model import (
    BatteryModel,
    BatteryOperatingLimits,
    BatteryParameters,
)
from scripts.jev_v09.motor_loss import MotorLossModel, MotorLossParameters
from scripts.jev_v09.torque_split_optimizer import (
    DrivetrainParameters,
    MotorOperatingLimits,
    OptimizationStatus,
    TorqueSplitOptimizationResult,
    TorqueSplitOptimizer,
)


@dataclass(frozen=True, slots=True)
class ComparisonScenario:
    """One common operating point and its configured battery limits."""

    name: str
    total_wheel_torque_demand_nm: float
    auxiliary_power_w: float
    max_discharge_power_w: float
    max_charge_power_w: float


@dataclass(frozen=True, slots=True)
class ComparisonRow:
    """Results from both optimizer modes for one scenario."""

    scenario: ComparisonScenario
    motor_only: TorqueSplitOptimizationResult
    battery_aware: TorqueSplitOptimizationResult


DEFAULT_GRID_INTERVALS = 100
DEFAULT_SOC = 0.5
DEFAULT_TEMPERATURE_C = 25.0
FRONT_LOSS_COEFFICIENT_A = 0.18
REAR_LOSS_COEFFICIENT_A = 0.06


SCENARIOS = (
    ComparisonScenario(
        name="propulsion_unrestricted",
        total_wheel_torque_demand_nm=300.0,
        auxiliary_power_w=1500.0,
        max_discharge_power_w=250_000.0,
        max_charge_power_w=140_000.0,
    ),
    ComparisonScenario(
        name="regeneration_unrestricted",
        total_wheel_torque_demand_nm=-300.0,
        auxiliary_power_w=0.0,
        max_discharge_power_w=250_000.0,
        max_charge_power_w=140_000.0,
    ),
    ComparisonScenario(
        name="propulsion_limited_discharge",
        total_wheel_torque_demand_nm=300.0,
        auxiliary_power_w=1500.0,
        # Chosen to reject some higher-loss candidates while retaining the
        # unconstrained minimum-power split for this synthetic case.
        max_discharge_power_w=5050.0,
        max_charge_power_w=140_000.0,
    ),
    ComparisonScenario(
        name="regeneration_limited_charge",
        total_wheel_torque_demand_nm=-300.0,
        auxiliary_power_w=0.0,
        # Chosen so the most regenerative motor-only optimum is excluded,
        # while less-negative, battery-feasible grid candidates remain.
        max_discharge_power_w=250_000.0,
        max_charge_power_w=3150.0,
    ),
)


def _make_motor(parameter_set_id: str, coefficient_a: float) -> MotorLossModel:
    """Create one explicitly synthetic quadratic motor-loss model."""
    parameters = MotorLossParameters(
        a_w_per_nm2=coefficient_a,
        b_w_per_rad_s=0.0,
        c_w_per_rad_s2=0.0,
        d_w=0.0,
        parameter_set_id=parameter_set_id,
        provenance="synthetic B1.5 comparison scenario; not calibrated vehicle data",
    )
    return MotorLossModel(parameters)


def _make_battery(scenario: ComparisonScenario) -> BatteryModel:
    """Create a provisional battery model with the scenario's power limits."""
    parameters = BatteryParameters(
        capacity_ah=120.0,
        ocv_soc_voltage_points=((0.0, 620.0), (0.5, 713.0), (1.0, 806.0)),
        resistance_ref_ohm=0.035,
        parameter_set_id=f"synthetic_b15_{scenario.name}",
        provenance="synthetic B1.5 comparison scenario; not calibrated vehicle data",
    )
    limits = BatteryOperatingLimits(
        max_discharge_current_a=360.0,
        max_charge_current_a=200.0,
        max_discharge_power_w=scenario.max_discharge_power_w,
        max_charge_power_w=scenario.max_charge_power_w,
    )
    return BatteryModel(parameters, limits)


def _make_optimizer(
    *,
    battery_model: BatteryModel | None,
    grid_intervals: int,
) -> TorqueSplitOptimizer:
    """Build an optimizer with identical synthetic motor/drivetrain settings."""
    return TorqueSplitOptimizer(
        front_motor=_make_motor("b15_front_synthetic", FRONT_LOSS_COEFFICIENT_A),
        rear_motor=_make_motor("b15_rear_synthetic", REAR_LOSS_COEFFICIENT_A),
        front_limits=MotorOperatingLimits(
            max_motoring_torque_nm=1000.0,
            max_regen_torque_nm=1000.0,
            max_angular_speed_rad_s=2000.0,
        ),
        rear_limits=MotorOperatingLimits(
            max_motoring_torque_nm=1000.0,
            max_regen_torque_nm=1000.0,
            max_angular_speed_rad_s=2000.0,
        ),
        drivetrain=DrivetrainParameters(),
        grid_intervals=grid_intervals,
        battery_model=battery_model,
    )


def run_comparison_scenario(
    scenario: ComparisonScenario,
    *,
    grid_intervals: int = DEFAULT_GRID_INTERVALS,
) -> ComparisonRow:
    """Run both modes at exactly the same operating point."""
    if not isinstance(scenario, ComparisonScenario):
        raise TypeError("scenario must be a ComparisonScenario")
    if isinstance(grid_intervals, bool) or not isinstance(grid_intervals, int):
        raise TypeError("grid_intervals must be an integer")
    if grid_intervals < 1:
        raise ValueError("grid_intervals must be at least 1")

    # Both modes receive the same operating point and model configuration.
    common_inputs = {
        "total_wheel_torque_demand_nm": scenario.total_wheel_torque_demand_nm,
        "front_motor_speed_rad_s": 100.0,
        "rear_motor_speed_rad_s": 100.0,
        "auxiliary_power_w": scenario.auxiliary_power_w,
    }

    motor_only_optimizer = _make_optimizer(
        battery_model=None,
        grid_intervals=grid_intervals,
    )
    battery_aware_optimizer = _make_optimizer(
        battery_model=_make_battery(scenario),
        grid_intervals=grid_intervals,
    )

    motor_only_result = motor_only_optimizer.optimize(**common_inputs)
    battery_aware_result = battery_aware_optimizer.optimize(
        **common_inputs,
        battery_soc=DEFAULT_SOC,
        battery_temperature_c=DEFAULT_TEMPERATURE_C,
    )

    return ComparisonRow(
        scenario=scenario,
        motor_only=motor_only_result,
        battery_aware=battery_aware_result,
    )


def run_comparison_suite(
    *, grid_intervals: int = DEFAULT_GRID_INTERVALS
) -> tuple[ComparisonRow, ...]:
    """Run all predefined B1.5 comparison scenarios."""
    return tuple(
        run_comparison_scenario(scenario, grid_intervals=grid_intervals)
        for scenario in SCENARIOS
    )


def _status_text(status: OptimizationStatus) -> str:
    return str(getattr(status, "value", status)).upper().split(".")[-1]


def _candidate_beta(result: TorqueSplitOptimizationResult) -> str:
    candidate = result.best_candidate
    return "--" if candidate is None else f"{candidate.beta:.3f}"


def _candidate_terminal_kw(result: TorqueSplitOptimizationResult) -> str:
    candidate = result.best_candidate
    return "--" if candidate is None else f"{candidate.dc_terminal_power_w / 1000.0:.3f}"


def _candidate_chemical_kw(result: TorqueSplitOptimizationResult) -> str:
    candidate = result.best_candidate
    if candidate is None or candidate.battery_chemical_power_w is None:
        return "--"
    return f"{candidate.battery_chemical_power_w / 1000.0:.3f}"


def format_comparison_table(rows: tuple[ComparisonRow, ...]) -> str:
    """Format the comparison results as a compact console table."""
    headers = (
        "Scenario",
        "Mode",
        "Status",
        "Best beta",
        "Terminal kW",
        "Chemical kW",
        "Feasible/grid",
    )
    table_rows: list[tuple[str, ...]] = []
    for row in rows:
        for mode_name, result in (
            ("motor-only", row.motor_only),
            ("battery-aware", row.battery_aware),
        ):
            table_rows.append((
                row.scenario.name,
                mode_name,
                _status_text(result.status),
                _candidate_beta(result),
                _candidate_terminal_kw(result),
                _candidate_chemical_kw(result),
                f"{result.feasible_candidate_count}/{result.candidate_count}",
            ))

    widths = [
        max(len(headers[index]), *(len(values[index]) for values in table_rows))
        for index in range(len(headers))
    ]

    def render(values: tuple[str, ...]) -> str:
        return " | ".join(value.ljust(widths[index]) for index, value in enumerate(values))

    separator = "-+-".join("-" * width for width in widths)
    return "\n".join((render(headers), separator, *(render(values) for values in table_rows)))


def main() -> None:
    rows = run_comparison_suite()
    print("B1.5 motor-only vs battery-aware comparison")
    print("Synthetic parameters only; not calibrated vehicle data.\n")
    print(format_comparison_table(rows))
    print("\nBattery-aware rejection reasons:")
    for row in rows:
        reasons = ", ".join(row.battery_aware.rejection_reasons) or "none"
        print(f"- {row.scenario.name}: {reasons}")


if __name__ == "__main__":
    main()