
import csv
import json
import statistics
from pathlib import Path


# Locate the project directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCENARIO_DIR = PROJECT_ROOT / "results" / "synthetic_scenarios"

NOMINAL_CSV = SCENARIO_DIR / "nominal" / "v044_nominal.csv"
FAULTED_CSV = (
    SCENARIO_DIR
    / "temperature_sensor_underreport"
    / "v044_temp_sensor_underreport.csv"
)

NOMINAL_JSON = (
    SCENARIO_DIR / "nominal" / "v044_nominal_features.json"
)
FAULTED_JSON = (
    SCENARIO_DIR
    / "temperature_sensor_underreport"
    / "v044_temp_sensor_underreport_features.json"
)

FAULT_START_S = 1.0
FAULT_END_S = 2.0


def load_csv(path):
    """Load a scenario CSV into a list of dictionaries."""

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def load_json(path):
    """Load a generated feature JSON file."""

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def mean(values):
    """Calculate the average when values are available."""

    return statistics.mean(values) if values else None


def get_feature_values(records, feature_name, start, end):
    """Collect valid feature values inside a time interval."""

    values = []

    for record in records:
        time_s = record.get("time_s")

        if time_s is None or not start <= time_s < end:
            continue

        feature = record["features"].get(feature_name, {})

        if feature.get("valid") and feature.get("value") is not None:
            values.append(feature["value"])

    return values


def print_raw_comparison(nominal, faulted):
    """Compare original temperature signals and residuals."""

    fields = [
        "battery_temp_reported_C",
        "battery_temp_true_C",
        "observer_temp_C",
        "thermal_residual_C",
    ]

    print("\nRAW TELEMETRY COMPARISON")
    print(
        f"{'Signal':35} {'Nominal mean':>15} "
        f"{'Faulted mean':>15}"
    )

    for field in fields:
        normal_values = [
            float(row[field])
            for row in nominal
            if row["battery_temp_reported_C"] != ""
        ]

        faulty_values = [
            float(row[field])
            for row in faulted
            if row["battery_temp_reported_C"] != ""
        ]

        print(
            f"{field:35} "
            f"{mean(normal_values):15.6f} "
            f"{mean(faulty_values):15.6f}"
        )


def print_feature_comparison(nominal, faulted):
    """Compare selected engineered features during the fault."""

    features = [
        "absolute_thermal_residual_C",
        "thermal_residual_rate_C_per_s",
        "rolling_mean_100_samples_abs_thermal_residual_C",
        "rolling_max_100_samples_abs_thermal_residual_C",
    ]

    print("\nFEATURE COMPARISON DURING FAULT INTERVAL")
    print(f"Interval: {FAULT_START_S} to {FAULT_END_S} seconds")
    print(
        f"{'Feature':58} {'Nominal mean':>14} "
        f"{'Faulted mean':>14}"
    )

    for name in features:
        normal_values = get_feature_values(
            nominal, name, FAULT_START_S, FAULT_END_S
        )

        faulty_values = get_feature_values(
            faulted, name, FAULT_START_S, FAULT_END_S
        )

        normal_mean = mean(normal_values)
        faulty_mean = mean(faulty_values)

        print(
            f"{name:58} "
            f"{normal_mean if normal_mean is not None else 'N/A':>14} "
            f"{faulty_mean if faulty_mean is not None else 'N/A':>14}"
        )


def main():
    """Compare the nominal and temperature-faulted scenarios."""

    for path in [NOMINAL_CSV, FAULTED_CSV, NOMINAL_JSON, FAULTED_JSON]:
        if not path.exists():
            raise FileNotFoundError(f"Required file not found: {path}")

    nominal_raw = load_csv(NOMINAL_CSV)
    faulted_raw = load_csv(FAULTED_CSV)

    nominal_json = load_json(NOMINAL_JSON)
    faulted_json = load_json(FAULTED_JSON)

    print("JEV SCENARIO COMPARISON")
    print(f"Nominal records: {len(nominal_raw)}")
    print(f"Faulted records: {len(faulted_raw)}")

    print_raw_comparison(nominal_raw, faulted_raw)

    print_feature_comparison(
        nominal_json["records"],
        faulted_json["records"],
    )

    print("\nCOMPARISON COMPLETE")


if __name__ == "__main__":
    main()
