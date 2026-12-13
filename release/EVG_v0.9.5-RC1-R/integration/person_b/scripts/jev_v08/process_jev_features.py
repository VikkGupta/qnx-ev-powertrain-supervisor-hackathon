
"""Process JEV release traces into features and a processing report."""

import argparse
import csv
from pathlib import Path

try:
    from feature_extraction import extract_features
    from decision_point_filter import classify_release
    from parse_v08_traces import parse_release_csv
except ModuleNotFoundError:
    from scripts.jev_v08.feature_extraction import extract_features
    from scripts.jev_v08.decision_point_filter import classify_release
    from scripts.jev_v08.parse_v08_traces import parse_release_csv


# Find the repository root relative to this script.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Default location of the original reference scenarios.
DEFAULT_FIXTURE_DIR = (
    PROJECT_ROOT
    / "runtime"
    / "EVG_QNX_RT_Application_v0.8"
    / "docs"
    / "jev_fixtures"
)

# Default location for generated feature files.
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "v08_reference" / "features"

# The four approved JEV observation inputs.
INPUT_FIELDS = ("request_f", "request_r", "soc", "temp")

# The six derived features from our existing feature extractor.
FEATURE_FIELDS = (
    "front_demand_abs",
    "rear_demand_abs",
    "total_demand_abs",
    "front_torque_share",
    "soc_lower_margin",
    "temperature_margin",
)

# Columns included in the processing report.
REPORT_FIELDS = (
    "slot",
    "schema_version",
    "decision_reached",
    "guardian_called",
    "observation_usable",
    "batch_outcome",
    "batch_complete",
    "steps",
    "included_in_features",
    "exclusion_reason",
    "validation_errors",
)


def process_release_csv(input_path, output_path, report_path=None):
    """Parse a release trace and generate features and a processing report."""

    # Parse the trace and automatically detect its schema version.
    table = parse_release_csv(input_path)

    # Do not silently process traces with structural or parsing errors.
    if table.has_errors:
        raise ValueError(
            f"Trace contains parsing issues: {table.issues}; "
            f"malformed rows: {len(table.malformed_rows)}"
        )

    processed_rows = []
    report_rows = []

    # Classify every successfully parsed release record.
    for row in table.rows:
        classification = classify_release(row)
        validation = classification["validation"]

        # Keep validation errors readable in the report.
        validation_errors = "; ".join(validation["errors"])

        # Only usable decision-point observations enter feature extraction.
        if classification["observation_usable"]:
            input_values = validation["values"]

            # Calculate the existing six features without changing their logic.
            features = extract_features(**input_values)

            processed_rows.append({
                "slot": row["slot"],
                "batch": row["batch"],
                "schema_version": table.schema_version,
                **input_values,
                **{
                    field: features[field]
                    for field in FEATURE_FIELDS
                },
                "batch_outcome": classification["batch_outcome"],
                "batch_complete": classification["batch_complete"],
                "steps": classification["steps"],
            })

            exclusion_reason = ""

        else:
            # Explain why this observation was not used for feature extraction.
            if not classification["decision_reached"]:
                exclusion_reason = "decision_not_reached"
            elif not classification["guardian_called"]:
                exclusion_reason = "guardian_not_called"
            else:
                exclusion_reason = (
                    validation_errors or "inputs_not_advisory_usable"
                )

        # Record every release, including those excluded from feature extraction.
        report_rows.append({
            "slot": row["slot"],
            "schema_version": table.schema_version,
            "decision_reached": classification["decision_reached"],
            "guardian_called": classification["guardian_called"],
            "observation_usable": classification["observation_usable"],
            "batch_outcome": classification["batch_outcome"],
            "batch_complete": classification["batch_complete"],
            "steps": classification["steps"],
            "included_in_features": classification["observation_usable"],
            "exclusion_reason": exclusion_reason,
            "validation_errors": validation_errors,
        })

    # Define the output columns and their order.
    feature_fields = [
        "slot",
        "batch",
        "schema_version",
        *INPUT_FIELDS,
        *FEATURE_FIELDS,
        "batch_outcome",
        "batch_complete",
        "steps",
    ]

    # Create output directories if they do not already exist.
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Write the engineered feature dataset.
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=feature_fields)
        writer.writeheader()
        writer.writerows(processed_rows)

    # Create a separate report path if one was not supplied.
    if report_path is None:
        report_path = output_path.with_name(
            output_path.stem + "_processing_report.csv"
        )

    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    # Write the classification and exclusion report.
    with report_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(report_rows)

    return len(processed_rows), len(report_rows), table.schema_version



def resolve_fixture_dir(campaign, custom_fixture_dir=None, campaign_root=None):
    """Resolve the directory containing a campaign's release CSV files."""

    # Define the default directory for each fixture campaign.
    campaign_dirs = {
        "legacy": DEFAULT_FIXTURE_DIR,
        "v082_qnx": (
            PROJECT_ROOT
            / "runtime"
            / "handover"
            / "EVG_v083_JEV_Energy_Handover"
            / "EVG_QNX_RT_Application_v0.8.3"
            / "docs"
            / "jev_fixtures_v083"
            / "v082_qnx"
        ),
        
        "v083_host": (
            PROJECT_ROOT
            / "runtime"
            / "handover"
            / "EVG_v083_JEV_Energy_Handover"
            / "EVG_QNX_RT_Application_v0.8.3"
            / "docs"
            / "jev_fixtures_v083"
            / "v083_host"
        ),
    }

    # Use a custom directory directly if the user supplied one.
    if custom_fixture_dir is not None:
        return Path(custom_fixture_dir)

    # Reject campaign names that are not supported.
    if campaign not in campaign_dirs:
        raise ValueError(f"Unknown campaign: {campaign}")

    # Use a test directory when supplied; otherwise use the default.
    fixture_dir = (
        Path(campaign_root)
        if campaign_root is not None
        else campaign_dirs[campaign]
    )

    # Legacy fixtures do not use nested campaign folders.
    if campaign == "legacy":
        return fixture_dir

    # Find all campaign-specific results directories.
    campaign_runs = sorted(fixture_dir.glob("campaign_*/results"))

    # Require exactly one campaign results directory.
    if len(campaign_runs) != 1:
        raise FileNotFoundError(
            f"Expected exactly one campaign results folder in "
            f"{fixture_dir}, found {len(campaign_runs)}"
        )

    return campaign_runs[0]



def main():
    parser = argparse.ArgumentParser(
        description="Generate engineered JEV features from a release trace."
    )

    parser.add_argument(
        "--scenario",
        default="nominal_r01",
        help="Scenario name, without the _release.csv suffix.",
    )

    parser.add_argument(
        "--campaign",
        choices=["legacy", "v082_qnx", "v083_host"],
        default="legacy",
        help="Fixture campaign to process.",
    )

    parser.add_argument(
        "--fixture-dir",
        type=Path,
        help="Optional custom directory containing release CSV files.",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated CSV files.",
    )

    args = parser.parse_args()

    # Find the correct directory containing the campaign's release CSV files.
    fixture_dir = resolve_fixture_dir(
        args.campaign,
        args.fixture_dir,
    )

    # Build the input and output file paths.
    input_path = fixture_dir / f"{args.scenario}_release.csv"

    output_path = (
        args.output_dir
        / args.campaign
        / f"{args.scenario}_features.csv"
    )

    # Check that the requested release trace exists.
    if not input_path.exists():
        raise FileNotFoundError(
            f"Input release CSV not found: {input_path}"
        )

    # Run the integrated feature-processing pipeline.
    feature_count, report_count, schema_version = process_release_csv(
        input_path,
        output_path,
    )

    # Reconstruct the processing report path.
    report_path = output_path.with_name(
        output_path.stem + "_processing_report.csv"
    )

    # Display the processing summary.
    print("=" * 60)
    print("JEV FEATURE PIPELINE")
    print("=" * 60)
    print(f"Campaign:                 {args.campaign}")
    print(f"Scenario:                 {args.scenario}")
    print(f"Detected schema:          {schema_version}")
    print(f"Usable observations:      {feature_count}")
    print(f"Reported release records: {report_count}")
    print(f"Feature file:             {output_path}")
    print(f"Processing report:        {report_path}")
    print("Processing complete.")


if __name__ == "__main__":
    main()

