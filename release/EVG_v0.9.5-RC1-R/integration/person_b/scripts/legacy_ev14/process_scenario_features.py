
import argparse
import json
from pathlib import Path

try:
    from .telemetry_io import load_telemetry, validate_telemetry
    from .feature_extraction import (
        extract_features,
        extract_temporal_features,
        FEATURE_VERSION,
        WINDOW_SAMPLES,
    )
except ImportError:
    from telemetry_io import load_telemetry, validate_telemetry
    from feature_extraction import (
        extract_features,
        extract_temporal_features,
        FEATURE_VERSION,
        WINDOW_SAMPLES,
    )


def process_scenario(input_file, output_file):
    """Validate a scenario and generate its engineered features."""

    # Load the selected scenario CSV.
    fieldnames, rows = load_telemetry(input_file)

    # Refuse to process data that fails our existing validation rules.
    issues = validate_telemetry(fieldnames, rows)

    if issues:
        raise ValueError(
            "Scenario validation failed:\n" + "\n".join(issues)
        )

    print(f"\nProcessing: {input_file.name}")
    print(f"Records: {len(rows)}")

    # Calculate the seven basic features.
    feature_records = extract_features(rows, input_file.name)

    # Calculate the four temporal features.
    temporal_records = extract_temporal_features(
        rows, input_file.name
    )

    # Combine both feature groups into each record.
    for record, temporal in zip(feature_records, temporal_records):
        record["features"].update(temporal)

    # Prepare the output dataset.
    output_data = {
        "feature_contract_version": FEATURE_VERSION,
        "source_file": input_file.name,
        "record_count": len(feature_records),
        "temporal_window_samples": WINDOW_SAMPLES,
        "nominal_sampling_frequency_hz": 100,
        "feature_names": (
            list(feature_records[0]["features"].keys())
            if feature_records else []
        ),
        "records": feature_records,
    }

    # Create the destination directory.
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Save the generated features.
    with output_file.open("w", encoding="utf-8") as file:
        json.dump(output_data, file, indent=2, allow_nan=False)

    # Report valid feature counts.
    print("FEATURE VALIDITY")

    if feature_records:
        for name in output_data["feature_names"]:
            valid_count = sum(
                row["features"][name]["valid"]
                for row in feature_records
            )

            print(f"{name}: {valid_count}/{len(rows)} valid")

    print(f"Output saved to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate features for a selected telemetry scenario."
    )

    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to the scenario CSV file.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Path for the generated feature JSON.",
    )

    args = parser.parse_args()

    process_scenario(args.input, args.output)


if __name__ == "__main__":
    main()
