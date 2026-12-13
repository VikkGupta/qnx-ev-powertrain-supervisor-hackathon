
"""Calculate descriptive statistics for the four approved JEV inputs."""

import argparse
import csv
import math
import statistics
from pathlib import Path


# These are the only four inputs approved for the initial JEV pipeline.
INPUT_FIELDS = ("request_f", "request_r", "soc", "temp")

# Locate the repository root relative to this script.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Location of the currently available reference fixtures.
DEFAULT_FIXTURE_DIR = (
    PROJECT_ROOT
    / "runtime"
    / "EVG_QNX_RT_Application_v0.8"
    / "docs"
    / "jev_fixtures"
)


def analyze_field(rows, field):
    """Calculate statistics and data-quality counts for one input."""

    values = []
    missing = 0
    invalid = 0

    for row in rows:
        raw_value = row.get(field, "").strip()

        if not raw_value:
            missing += 1
            continue

        try:
            value = float(raw_value)
        except ValueError:
            invalid += 1
            continue

        if not math.isfinite(value):
            invalid += 1
            continue

        values.append(value)

    result = {
        "records": len(rows),
        "valid": len(values),
        "missing": missing,
        "invalid": invalid,
    }

    if values:
        result.update({
            "min": min(values),
            "max": max(values),
            "mean": statistics.mean(values),
            "std_dev": statistics.pstdev(values),
        })

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Analyse the four approved JEV input signals."
    )

    parser.add_argument(
        "--scenario",
        default="nominal_r01",
        choices=[
            "nominal_r01",
            "advice_valid_r01",
            "advice_expire_dispatch_r01",
            "partial_fault_r01",
        ],
        help="Fixture scenario to analyse.",
    )

    parser.add_argument(
        "--fixture-dir",
        type=Path,
        default=DEFAULT_FIXTURE_DIR,
        help="Directory containing the reference fixtures.",
    )

    args = parser.parse_args()

    csv_path = (
        args.fixture_dir / f"{args.scenario}_release.csv"
    )

    if not csv_path.exists():
        raise FileNotFoundError(f"Fixture not found: {csv_path}")

    # Read the release CSV as dictionaries, using column names.
    with csv_path.open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    print("=" * 65)
    print("JEV INPUT STATISTICAL ANALYSIS")
    print("=" * 65)
    print(f"Scenario: {args.scenario}")
    print(f"Records:  {len(rows)}")

    for field in INPUT_FIELDS:
        result = analyze_field(rows, field)

        print(f"\n{field}")
        print("-" * 40)
        print(f"Valid values: {result['valid']}")
        print(f"Missing:      {result['missing']}")
        print(f"Invalid:      {result['invalid']}")

        if result["valid"]:
            print(f"Minimum:      {result['min']:.6f}")
            print(f"Maximum:      {result['max']:.6f}")
            print(f"Mean:         {result['mean']:.6f}")
            print(f"Std dev:      {result['std_dev']:.6f}")
        else:
            print("No valid numerical values available.")

    print("\nANALYSIS COMPLETE")


if __name__ == "__main__":
    main()
