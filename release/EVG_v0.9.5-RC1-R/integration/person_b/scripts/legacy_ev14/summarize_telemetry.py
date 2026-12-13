
import csv
from pathlib import Path
from statistics import fmean
from collections import Counter

# Locate the reference dataset
project_root = Path(__file__).resolve().parents[2]
csv_path = project_root / "data" / "legacy_ev14" / "reference" / "v044_host_reference.csv"

# Signals we want to analyse
numeric_columns = [
    "time_s",
    "speed_mps",
    "ax_mps2",
    "ay_mps2",
    "battery_soc_pct",
    "battery_voltage_V",
    "battery_current_A",
    "battery_terminal_power_W",
    "battery_temp_true_C",
    "battery_temp_reported_C",
    "observer_temp_C",
    "thermal_residual_C",
]

flag_columns = [
    "powertrain_limit_flags",
    "integrity_flags",
    "persistent_integrity_flags",
    "motion_flags",
]

# Load the CSV data
with open(csv_path, "r", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)
    fieldnames = reader.fieldnames or []
    rows = list(reader)

print("\nTELEMETRY DATA QUALITY REPORT")
print("=" * 50)

print(f"Total records: {len(rows)}")
print(f"Total columns: {len(fieldnames)}")

# Check for missing values in every column
print("\n1. MISSING VALUES")
missing_total = 0

for column in fieldnames:
    missing = sum(
        1 for row in rows
        if row.get(column) is None or row.get(column, "").strip() == ""
    )
    missing_total += missing

    if missing > 0:
        print(f"{column}: {missing} missing")

if missing_total == 0:
    print("No missing values found.")

print(f"Total missing cells: {missing_total}")

# Convert selected signals into numbers and calculate statistics
print("\n2. VEHICLE SIGNAL STATISTICS")

for column in numeric_columns:
    if column not in fieldnames:
        print(f"{column}: column not found")
        continue

    values = []
    invalid_rows = []

    for row_number, row in enumerate(rows, start=2):
        try:
            values.append(float(row[column]))
        except (ValueError, TypeError):
            invalid_rows.append(row_number)

    if values:
        print(f"\n{column}")
        print(f"  Minimum: {min(values):.4f}")
        print(f"  Maximum: {max(values):.4f}")
        print(f"  Average: {fmean(values):.4f}")

    if invalid_rows:
        print(f"  Invalid values in CSV rows: {invalid_rows}")

# Check sampling intervals
print("\n3. SAMPLING INTERVAL")

times = [float(row["time_s"]) for row in rows]
intervals = [
    times[i] - times[i - 1]
    for i in range(1, len(times))
]

if intervals:
    print(f"First timestamp: {times[0]:.4f} s")
    print(f"Last timestamp: {times[-1]:.4f} s")
    print(f"Average interval: {fmean(intervals):.5f} s")
    print(f"Minimum interval: {min(intervals):.5f} s")
    print(f"Maximum interval: {max(intervals):.5f} s")

# Check sequence continuity
print("\n4. SEQUENCE CHECK")

sequences = [int(row["sequence"]) for row in rows]

print(f"Unique sequence numbers: {len(set(sequences))}")
print(f"Duplicate sequence numbers: {len(sequences) - len(set(sequences))}")

continuous = all(
    sequences[i] == sequences[i - 1] + 1
    for i in range(1, len(sequences))
)

print(f"Sequence continuous: {continuous}")

# Count vehicle operating modes
print("\n5. MOTION MODES")

modes = Counter(row["motion_mode"] for row in rows)

for mode, count in modes.items():
    print(f"{mode}: {count} records")

# Count non-zero flag values
print("\n6. SYSTEM FLAGS")

for column in flag_columns:
    flag_counts = Counter(
        int(row[column], 0)
        for row in rows
    )

    nonzero = sum(
        count for flag, count in flag_counts.items()
        if flag != 0
    )

    print(f"{column}:")
    print(f"  Records with zero flags: {flag_counts.get(0, 0)}")
    print(f"  Records with non-zero flags: {nonzero}")


# Investigate individual powertrain limitation events
print("\n7. POWERTRAIN LIMIT EVENT DETAILS")

# Convert hexadecimal flag values into integers and count them
limit_counts = Counter(
    int(row["powertrain_limit_flags"], 0)
    for row in rows
)

print("\nFlag value distribution:")
for flag, count in sorted(limit_counts.items()):
    print(f"  {flag:#010x}: {count} records")

# Find and display every record with a non-zero powertrain flag
events = [
    row for row in rows
    if int(row["powertrain_limit_flags"], 0) != 0
]

print(f"\nTotal limitation events: {len(events)}")

for row in events:
    front_delta = (
        float(row["requested_front_motor_torque_Nm"])
        - float(row["applied_front_motor_torque_Nm"])
    )

    rear_delta = (
        float(row["requested_rear_motor_torque_Nm"])
        - float(row["applied_rear_motor_torque_Nm"])
    )

    print(f"\nSequence: {row['sequence']}")
    print(f"Time: {row['time_s']} s")
    print(f"Flag: {row['powertrain_limit_flags']}")
    print(f"Speed: {float(row['speed_mps']) * 3.6:.2f} km/h")
    print(f"Battery power: {float(row['battery_terminal_power_W']) / 1000:.2f} kW")
    print(f"Front torque reduction: {front_delta:.3f} Nm")
    print(f"Rear torque reduction: {rear_delta:.3f} Nm")


print("\nAnalysis complete.")
