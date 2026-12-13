
from pathlib import Path

from telemetry_io import (
    load_telemetry,
    validate_telemetry,
)


def main():

    # Locate the project root and reference dataset
    project_root = Path(__file__).resolve().parents[2]

    csv_path = (
        project_root
        / "data"
        / "reference"
        / "v044_host_reference.csv"
    )

    print("\nTELEMETRY VALIDATION")
    print("=" * 50)

    try:
        # Load the telemetry dataset
        fieldnames, rows = load_telemetry(csv_path)

        print(f"Dataset: {csv_path.name}")
        print(f"Records: {len(rows)}")
        print(f"Columns: {len(fieldnames)}")

        # Validate the loaded dataset
        issues = validate_telemetry(fieldnames, rows)

        print("\nVALIDATION RESULTS")
        print("-" * 50)

        if not issues:
            print("All implemented validation checks passed.")

        else:
            print(f"Found {len(issues)} validation issue(s):")

            for issue in issues:
                print(f"- {issue}")

    except (FileNotFoundError, ValueError) as error:

        print(f"Validation could not be completed: {error}")


if __name__ == "__main__":
    main()
