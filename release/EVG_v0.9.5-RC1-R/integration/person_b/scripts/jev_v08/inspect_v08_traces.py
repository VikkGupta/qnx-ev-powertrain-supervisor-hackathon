
import argparse
import csv
from collections import Counter
from pathlib import Path


# Find the root directory of our repository.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Locate Person A's original QNX fixture files.
FIXTURE_DIR = (
    PROJECT_ROOT
    / "runtime"
    / "EVG_QNX_RT_Application_v0.8"
    / "docs"
    / "jev_fixtures"
)

# These are the original contract fields.
# v0.8.3 may contain additional columns.
REQUIRED_RELEASE_FIELDS = [
    "slot", "batch", "skipped", "skipped_after",
    "scheduled", "wake", "start", "decision", "finish",
    "tick_before", "tick_after",
    "t_slot", "t_batches", "t_skipped", "t_wake",
    "t_sched", "t_sim", "t_late", "t_full",
    "request_f", "request_r", "soc", "temp",
    "advice_present", "seq", "receipt", "session",
    "cap_f", "cap_r",
    "approved_f", "approved_r", "flags", "applied",
    "injected", "delay", "called", "completed",
    "terminal", "strict_stop", "steps",
]

REQUIRED_STEP_FIELDS = [
    "slot", "sub", "tick_before", "tick_after",
    "sample_tick", "dispatch_ns", "status",
    "output_status", "plant_f", "plant_r",
    "steer", "mu", "grade", "mass", "initialized",
]

# The initial four signals approved for JEV.
INITIAL_JEV_INPUTS = [
    "request_f",
    "request_r",
    "soc",
    "temp",
]

SCENARIOS = [
    "nominal_r01",
    "advice_valid_r01",
    "advice_expire_dispatch_r01",
    "partial_fault_r01",
]


def inspect_csv(file_path, required_fields, trace_type):
    """Inspect one trace CSV without modifying its contents."""

    print("\n" + "=" * 70)
    print(f"INSPECTING {trace_type}: {file_path.name}")
    print("=" * 70)

    if not file_path.exists():
        raise FileNotFoundError(f"Trace file not found: {file_path}")

    with file_path.open(
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        reader = csv.reader(file)

        # Read the first row containing the column names.
        headers = next(reader, None)

        if headers is None:
            raise ValueError(f"{file_path.name} is empty.")

        # Identify duplicated column names.
        header_counts = Counter(headers)

        duplicates = [
            name
            for name, count in header_counts.items()
            if count > 1
        ]

        # Identify required fields that are missing.
        missing_fields = [
            name
            for name in required_fields
            if name not in headers
        ]

        # Identify additional fields.
        extra_fields = [
            name
            for name in headers
            if name not in required_fields
        ]

        record_count = 0
        blank_rows = 0
        malformed_rows = []
        sample_rows = []

        # Read records without converting values yet.
        for row in reader:

            # Count empty physical records separately.
            if not row or all(value == "" for value in row):
                blank_rows += 1
                continue

            record_count += 1

            # Check the number of values against the header.
            if len(row) != len(headers):
                malformed_rows.append(
                    {
                        "record": record_count,
                        "expected": len(headers),
                        "actual": len(row),
                    }
                )

            if len(sample_rows) < 3:
                sample_rows.append(row)

    print(f"\nRecords: {record_count}")
    print(f"Columns: {len(headers)}")
    print(f"Blank rows: {blank_rows}")
    print(f"Malformed row widths: {len(malformed_rows)}")

    print("\nCOLUMN NAMES")

    for index, name in enumerate(headers):
        print(f"{index:02d}: {name}")

    print("\nSCHEMA CHECK")

    print(f"Missing required columns: {missing_fields}")
    print(f"Duplicate columns: {duplicates}")
    print(f"Additional columns: {extra_fields}")

    # Show the four inputs relevant to the initial JEV advisor.
    if trace_type == "RELEASE":

        print("\nINITIAL JEV INPUT AVAILABILITY")

        for signal in INITIAL_JEV_INPUTS:

            if signal in headers:
                print(f"{signal}: PRESENT")
            else:
                print(f"{signal}: MISSING")

        # Display example values without changing them.
        print("\nSAMPLE JEV INPUT VALUES")

        for number, row in enumerate(sample_rows, start=1):

            print(f"\nRecord {number}:")

            for signal in INITIAL_JEV_INPUTS:

                if signal in headers:
                    index = headers.index(signal)
                    value = row[index] if index < len(row) else None

                    print(f"  {signal}: {value}")

    # Show examples of malformed records.
    if malformed_rows:

        print("\nMALFORMED ROW EXAMPLES")

        for issue in malformed_rows[:5]:
            print(issue)

    return {
        "file_name": file_path.name,
        "record_count": record_count,
        "column_count": len(headers),
        "missing_fields": missing_fields,
        "duplicates": duplicates,
        "malformed_rows": malformed_rows,
    }


def inspect_scenario(scenario):
    """Inspect the release and plant-step traces for one scenario."""

    release_file = FIXTURE_DIR / f"{scenario}_release.csv"
    steps_file = FIXTURE_DIR / f"{scenario}_steps.csv"

    release_result = inspect_csv(
        release_file,
        REQUIRED_RELEASE_FIELDS,
        "RELEASE",
    )

    steps_result = inspect_csv(
        steps_file,
        REQUIRED_STEP_FIELDS,
        "PLANT STEPS",
    )

    return release_result, steps_result


def main():
    """Inspect the selected QNX trace scenario."""

    parser = argparse.ArgumentParser(
        description="Inspect v0.8.3 QNX trace files."
    )

    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default="nominal_r01",
        help="Scenario to inspect.",
    )

    args = parser.parse_args()

    print("JEV v0.8.3 TRACE INSPECTION")
    print(f"Scenario: {args.scenario}")

    results = inspect_scenario(args.scenario)

    print("\n" + "=" * 70)
    print("INSPECTION SUMMARY")
    print("=" * 70)

    for result in results:

        print(
            f"{result['file_name']}: "
            f"{result['record_count']} records, "
            f"{result['column_count']} columns"
        )

    print("\nINSPECTION COMPLETE")


if __name__ == "__main__":
    main()
