
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt


# Locate the project and scenario directories.
ROOT = Path(__file__).resolve().parents[2]

SCENARIOS = ROOT / "results" / "synthetic_scenarios"
OUTPUT_DIR = SCENARIOS / "comparison_plots"

# Define the input files.
FILES = {
    "nominal_csv": SCENARIOS / "nominal" / "v044_nominal.csv",
    "faulted_csv": (
        SCENARIOS
        / "temperature_sensor_underreport"
        / "v044_temp_sensor_underreport.csv"
    ),
    "nominal_json": (
        SCENARIOS / "nominal" / "v044_nominal_features.json"
    ),
    "faulted_json": (
        SCENARIOS
        / "temperature_sensor_underreport"
        / "v044_temp_sensor_underreport_features.json"
    ),
}

# The injected fault is active in this interval.
FAULT_START_S = 1.0
FAULT_END_S = 2.0


def load_csv(path):
    """Load scenario telemetry from a CSV file."""

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def load_json(path):
    """Load generated feature records from JSON."""

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)["records"]


def plot_comparison(
    title,
    ylabel,
    series,
    filename,
    threshold_lines=None,
):
    """Plot nominal and faulted signals on the same axes."""

    plt.figure(figsize=(11, 5))

    # Plot each scenario as a separate line.
    for label, times, values in series:
        plt.plot(times, values, label=label)

    # Shade the interval during which the synthetic fault is active.
    plt.axvspan(
        FAULT_START_S,
        FAULT_END_S,
        alpha=0.15,
        label="Fault interval",
    )

    # Add reference thresholds when they are applicable.
    if threshold_lines:
        for threshold, label in threshold_lines:
            plt.axhline(
                threshold,
                linestyle="--",
                label=label,
            )

    plt.title(title)
    plt.xlabel("Time (seconds)")
    plt.ylabel(ylabel)
    plt.grid(True)
    plt.legend()
    plt.tight_layout()

    # Save the graph as a PNG image.
    output_file = OUTPUT_DIR / filename
    plt.savefig(output_file, dpi=150)
    plt.close()

    print(f"Created: {output_file}")


def raw_series(records, column):
    """Extract time and values from a raw CSV signal."""

    times = [float(row["time_s"]) for row in records]
    values = [float(row[column]) for row in records]

    return times, values


def feature_series(records, feature_name):
    """Extract valid time-series values from feature records."""

    times = []
    values = []

    for record in records:
        feature = record["features"].get(feature_name, {})

        value = feature.get("value")
        time_s = record.get("time_s")

        if (
            feature.get("valid") is True
            and value is not None
            and time_s is not None
        ):
            times.append(time_s)
            values.append(value)

    return times, values


def main():
    """Generate the four nominal-versus-faulted comparison plots."""

    # Check that all four input files exist.
    for path in FILES.values():
        if not path.exists():
            raise FileNotFoundError(f"Required file not found: {path}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load raw telemetry and engineered features.
    nominal_csv = load_csv(FILES["nominal_csv"])
    faulted_csv = load_csv(FILES["faulted_csv"])

    nominal_features = load_json(FILES["nominal_json"])
    faulted_features = load_json(FILES["faulted_json"])

    print("JEV SCENARIO COMPARISON PLOTS")
    print(f"Nominal records: {len(nominal_csv)}")
    print(f"Faulted records: {len(faulted_csv)}")

    # -------------------------------------------------
    # Graph 1: Reported battery temperature
    # -------------------------------------------------

    t1, v1 = raw_series(
        nominal_csv, "battery_temp_reported_C"
    )
    t2, v2 = raw_series(
        faulted_csv, "battery_temp_reported_C"
    )
    t3, v3 = raw_series(
        faulted_csv, "battery_temp_true_C"
    )

    plot_comparison(
        "Reported Battery Temperature",
        "Temperature (°C)",
        [
            ("Nominal reported temperature", t1, v1),
            ("Faulted reported temperature", t2, v2),
            ("True simulated temperature", t3, v3),
        ],
        "reported_temperature_comparison.png",
    )

    # -------------------------------------------------
    # Graph 2: Signed thermal residual
    # -------------------------------------------------

    t1, v1 = raw_series(nominal_csv, "thermal_residual_C")
    t2, v2 = raw_series(faulted_csv, "thermal_residual_C")

    plot_comparison(
        "Thermal Residual Comparison",
        "Residual (°C)",
        [
            ("Nominal", t1, v1),
            ("Faulted", t2, v2),
        ],
        "thermal_residual_comparison.png",
        threshold_lines=[
            (1.0, "Upper immediate threshold (+1°C)"),
            (-1.0, "Lower immediate threshold (-1°C)"),
        ],
    )

    # -------------------------------------------------
    # Graph 3: Absolute thermal residual feature
    # -------------------------------------------------

    t1, v1 = feature_series(
        nominal_features,
        "absolute_thermal_residual_C",
    )
    t2, v2 = feature_series(
        faulted_features,
        "absolute_thermal_residual_C",
    )

    plot_comparison(
        "Absolute Thermal Residual",
        "Absolute residual (°C)",
        [
            ("Nominal", t1, v1),
            ("Faulted", t2, v2),
        ],
        "absolute_thermal_residual_comparison.png",
        threshold_lines=[
            (1.0, "Immediate residual threshold (1°C)"),
        ],
    )

    # -------------------------------------------------
    # Graph 4: Rolling mean absolute thermal residual
    # -------------------------------------------------

    t1, v1 = feature_series(
        nominal_features,
        "rolling_mean_100_samples_abs_thermal_residual_C",
    )
    t2, v2 = feature_series(
        faulted_features,
        "rolling_mean_100_samples_abs_thermal_residual_C",
    )

    plot_comparison(
        "Rolling Mean Absolute Thermal Residual",
        "Rolling mean (°C)",
        [
            ("Nominal", t1, v1),
            ("Faulted", t2, v2),
        ],
        "rolling_thermal_residual_comparison.png",
    )

    print("\nSCENARIO PLOTTING COMPLETE")


if __name__ == "__main__":
    main()
