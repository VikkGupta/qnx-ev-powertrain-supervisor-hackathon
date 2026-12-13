
import csv
import math
from pathlib import Path


# Columns required by our initial telemetry pipeline
REQUIRED_COLUMNS = [
    "schema_version",
    "time_s",
    "sequence",
    "speed_mps",
    "ax_mps2",
    "ay_mps2",
    "battery_soc_pct",
    "battery_voltage_V",
    "battery_current_A",
    "battery_terminal_power_W",
    "battery_temp_reported_C",
    "observer_temp_C",
    "thermal_residual_C",
    "voltage_residual_V",
    "terminal_power_residual_W",
    "conversion_residual_W",
    "soc_current_residual",
    "accelerator_0_1",
    "brake_0_1",
    "road_mu",
    "powertrain_limit_flags",
    "integrity_flags",
    "persistent_integrity_flags",
    "motion_flags",
    "motion_mode",
]


# Numeric columns that must contain finite numbers
NUMERIC_COLUMNS = [
    "time_s",
    "sequence",
    "speed_mps",
    "ax_mps2",
    "ay_mps2",
    "battery_soc_pct",
    "battery_voltage_V",
    "battery_current_A",
    "battery_terminal_power_W",
    "battery_temp_reported_C",
    "observer_temp_C",
    "thermal_residual_C",
    "voltage_residual_V",
    "terminal_power_residual_W",
    "conversion_residual_W",
    "soc_current_residual",
    "accelerator_0_1",
    "brake_0_1",
    "road_mu",
]


# Columns containing hexadecimal system flags
FLAG_COLUMNS = [
    "powertrain_limit_flags",
    "integrity_flags",
    "persistent_integrity_flags",
    "motion_flags",
]


# Initial physical and command constraints
# None means no upper or lower limit is defined here
PHYSICAL_RANGES = {
    "time_s": (0, None),
    "sequence": (1, None),
    "speed_mps": (0, None),
    "battery_soc_pct": (0, 100),
    "battery_voltage_V": (0, None),
    "accelerator_0_1": (0, 1),
    "brake_0_1": (0, 1),
}


def load_telemetry(csv_path):
    """Load a CSV file and return its column names and records."""

    csv_path = Path(csv_path)

    # Check whether the file exists
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Telemetry file not found: {csv_path}"
        )

    # Read the CSV file
    with open(
        csv_path,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        # Check for a header row
        if reader.fieldnames is None:
            raise ValueError("CSV file has no header row.")

        fieldnames = reader.fieldnames
        rows = list(reader)

    return fieldnames, rows


def validate_telemetry(fieldnames, rows):
    """Validate telemetry structure, values and basic physical ranges."""

    issues = []

    # Check for duplicate column names
    if len(fieldnames) != len(set(fieldnames)):
        issues.append("Duplicate column names found.")

    # Check that all required columns exist
    missing_columns = [
        column for column in REQUIRED_COLUMNS
        if column not in fieldnames
    ]

    if missing_columns:
        issues.append(
            f"Missing required columns: {missing_columns}"
        )
        return issues

    # Check that the dataset contains records
    if not rows:
        issues.append("Dataset contains no records.")
        return issues

    # Check for empty values in all columns
    for row_number, row in enumerate(rows, start=2):

        for column in fieldnames:
            value = row.get(column)

            if value is None or value.strip() == "":
                issues.append(
                    f"Empty value in row {row_number}, "
                    f"column {column}."
                )

    # Validate numeric columns
    for column in NUMERIC_COLUMNS:

        values = []

        for row_number, row in enumerate(rows, start=2):

            try:
                value = float(row[column])

                # Reject NaN and infinity
                if not math.isfinite(value):
                    raise ValueError("Non-finite number")

                values.append(value)

            except (ValueError, TypeError):
                issues.append(
                    f"Invalid numeric value in row {row_number}, "
                    f"column {column}."
                )

        # Check timestamp ordering
        if column == "time_s" and len(values) == len(rows):

            if any(
                values[i] <= values[i - 1]
                for i in range(1, len(values))
            ):
                issues.append(
                    "Timestamps are not strictly increasing."
                )

        # Check sequence number validity
        if column == "sequence" and len(values) == len(rows):

            if any(value != int(value) for value in values):
                issues.append(
                    "Sequence numbers must be integers."
                )

            elif any(
                values[i] != values[i - 1] + 1
                for i in range(1, len(values))
            ):
                issues.append(
                    "Sequence numbers are not continuous."
                )

    # Check basic physical and command ranges
    for column, (lower, upper) in PHYSICAL_RANGES.items():

        for row_number, row in enumerate(rows, start=2):

            try:
                value = float(row[column])

                if not math.isfinite(value):
                    continue

                if lower is not None and value < lower:
                    issues.append(
                        f"{column} below minimum in row "
                        f"{row_number}: {value}"
                    )

                if upper is not None and value > upper:
                    issues.append(
                        f"{column} above maximum in row "
                        f"{row_number}: {value}"
                    )

            except (ValueError, TypeError):
                # Numeric validation already reports this issue
                continue

    # Check schema version
    versions = {
        row["schema_version"] for row in rows
    }

    if versions != {"1"}:
        issues.append(
            f"Unexpected or mixed schema versions: "
            f"{sorted(versions)}"
        )

    # Validate hexadecimal flag values
    for column in FLAG_COLUMNS:

        for row_number, row in enumerate(rows, start=2):

            try:
                int(row[column], 0)

            except (ValueError, TypeError):
                issues.append(
                    f"Invalid flag value in row {row_number}, "
                    f"column {column}."
                )

    return issues
