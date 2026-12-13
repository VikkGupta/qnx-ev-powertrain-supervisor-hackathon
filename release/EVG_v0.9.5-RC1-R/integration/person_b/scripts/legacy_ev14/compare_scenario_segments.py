
import csv
import json
import statistics
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCENARIO_DIR = PROJECT_ROOT / "results" / "synthetic_scenarios"

FILES = {
    "nominal": {
        "csv": SCENARIO_DIR / "nominal" / "v044_nominal.csv",
        "json": SCENARIO_DIR / "nominal" / "v044_nominal_features.json",
    },
    "faulted": {
        "csv": (
            SCENARIO_DIR
            / "temperature_sensor_underreport"
            / "v044_temp_sensor_underreport.csv"
        ),
        "json": (
            SCENARIO_DIR
            / "temperature_sensor_underreport"
            / "v044_temp_sensor_underreport_features.json"
        ),
    },
}

# Define the three periods of our experiment.
SEGMENTS = {
    "BEFORE FAULT": (0.0, 1.0),
    "FAULT ACTIVE": (1.0, 2.0),
    "AFTER FAULT": (2.0, 3.01),
}

RAW_SIGNALS = [
    "battery_temp_reported_C",
    "battery_temp_true_C",
    "observer_temp_C",
    "thermal_residual_C",
]

FEATURES = [
    "absolute_thermal_residual_C",
    "thermal_residual_rate_C_per_s",
    "rolling_mean_100_samples_abs_thermal_residual_C",
    "rolling_max_100_samples_abs_thermal_residual_C",
]


def load_csv(path):
    """Load scenario telemetry."""
    with path.open("r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def load_json(path):
    """Load generated feature records."""
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)["records"]


def calculate_mean(values):
    """Return a mean or N/A if no valid values exist."""
    return statistics.mean(values) if values else None


def collect_raw_values(rows, signal, start, end):
    """Collect raw signal values inside a selected time interval."""
    values = []

    for row in rows:
        time_s = float(row["time_s"])

        if start <= time_s < end:
            values.append(float(row[signal]))

    return values


def collect_feature_values(records, feature_name, start, end):
    """Collect valid feature values inside a selected time interval."""
    values = []

    for record in records:
        time_s = record["time_s"]

        if time_s is None or not start <= time_s < end:
            continue

        feature = record["features"][feature_name]

        if feature["valid"] and feature["value"] is not None:
            values.append(feature["value"])

    return values



def display_comparison(
    title, signals, collector, nominal_source, faulted_source
):
    """Print nominal-versus-faulted means for each time segment."""

    print(f"\n{title}")

    for segment_name, (start, end) in SEGMENTS.items():
        print(f"\n{segment_name} ({start:.2f} to {end:.2f} s)")
        print(f"{'Signal / feature':55} {'Nominal':>14} {'Faulted':>14}")

        for name in signals:

            # Use the correct source dataset for each comparison.
            normal_values = collector(
                nominal_source, name, start, end
            )

            faulty_values = collector(
                faulted_source, name, start, end
            )

            normal_mean = calculate_mean(normal_values)
            faulty_mean = calculate_mean(faulty_values)

            normal_text = (
                f"{normal_mean:.6f}" if normal_mean is not None else "N/A"
            )

            faulty_text = (
                f"{faulty_mean:.6f}" if faulty_mean is not None else "N/A"
            )

            print(
                f"{name:55} {normal_text:>14} {faulty_text:>14}"
            )




def main():
    """Compare nominal and faulted behaviour before, during and after."""

    # Load the original telemetry datasets.
    nominal_data = load_csv(FILES["nominal"]["csv"])
    faulted_data = load_csv(FILES["faulted"]["csv"])

    # Load the engineered feature datasets.
    nominal_features = load_json(FILES["nominal"]["json"])
    faulted_features = load_json(FILES["faulted"]["json"])

    print("JEV SEGMENTED SCENARIO COMPARISON")
    print(f"Nominal records: {len(nominal_data)}")
    print(f"Faulted records: {len(faulted_data)}")

    # Compare raw telemetry signals.
    display_comparison(
        "RAW TEMPERATURE SIGNALS AND RESIDUALS",
        RAW_SIGNALS,
        lambda rows, name, start, end: collect_raw_values(
            rows, name, start, end
        ),
        nominal_data,
        faulted_data,
    )

    # Compare engineered features.
    display_comparison(
        "ENGINEERED THERMAL FEATURES",
        FEATURES,
        lambda records, name, start, end: collect_feature_values(
            records, name, start, end
        ),
        nominal_features,
        faulted_features,
    )

    print("\nSEGMENTED COMPARISON COMPLETE")


if __name__ == "__main__":
    main()
