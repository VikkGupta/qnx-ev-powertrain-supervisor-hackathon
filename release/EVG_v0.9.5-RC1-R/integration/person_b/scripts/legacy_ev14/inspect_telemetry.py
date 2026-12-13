
import csv
from pathlib import Path

# Locate the project root and reference dataset
project_root = Path(__file__).resolve().parents[2]
csv_path = project_root / "data" / "legacy_ev14" / "reference" / "v044_host_reference.csv"

# Open the CSV file and read its contents
with open(csv_path, "r", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)
    rows = list(reader)

# Display basic information about the dataset
print("TELEMETRY DATASET INSPECTION")
print("-" * 40)
print(f"File: {csv_path.name}")
print(f"Number of records: {len(rows)}")
print(f"Number of columns: {len(reader.fieldnames)}")

print("\nColumn names:")
for column in reader.fieldnames:
    print(f"  - {column}")

# Display the first three records
print("\nFirst 3 records:")
for row in rows[:3]:
    print(row)
