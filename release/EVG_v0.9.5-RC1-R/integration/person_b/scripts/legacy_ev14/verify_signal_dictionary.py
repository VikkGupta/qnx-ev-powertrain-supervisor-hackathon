#!/usr/bin/env python3
"""Check that docs/legacy_ev14/signal_dictionary.csv covers the reference CSV header."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "legacy_ev14" / "reference" / "v044_host_reference.csv"
DICTIONARY = ROOT / "docs" / "legacy_ev14" / "signal_dictionary.csv"
REQUIRED_METADATA = {
    "signal_name", "source_file", "source_function", "source_line_or_symbol",
    "unit", "data_type", "sign_convention", "physical_meaning",
    "equation_or_direct_source", "available_in_csv", "available_at_runtime",
    "runtime_origin", "definition_status",
}


def read_header(path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return next(csv.reader(handle), [])


def main():
    if not DATASET.exists():
        raise FileNotFoundError(f"Reference dataset not found: {DATASET}")
    if not DICTIONARY.exists():
        raise FileNotFoundError(f"Signal dictionary not found: {DICTIONARY}")

    expected = read_header(DATASET)
    with DICTIONARY.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        actual_fields = set(reader.fieldnames or [])

    missing_metadata = sorted(REQUIRED_METADATA - actual_fields)
    names = [row.get("signal_name", "") for row in rows]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    missing = [name for name in expected if name not in names]
    extra = [name for name in names if name not in expected]
    order_matches = names == expected

    print("SIGNAL DICTIONARY CHECK")
    print(f"CSV signals: {len(expected)}")
    print(f"Dictionary rows: {len(rows)}")
    print(f"Dictionary column count: {len(actual_fields)}")
    print(f"Missing signals: {missing or 'None'}")
    print(f"Extra signals: {extra or 'None'}")
    print(f"Duplicate entries: {duplicates or 'None'}")
    print(f"Missing required metadata columns: {missing_metadata or 'None'}")
    print(f"Signal order matches CSV: {'YES' if order_matches else 'NO'}")

    if missing or extra or duplicates or missing_metadata or not order_matches:
        raise SystemExit("CHECK FAILED — review docs/legacy_ev14/signal_dictionary.csv")
    print("CHECK PASSED — dictionary matches the reference CSV header.")


if __name__ == "__main__":
    main()
