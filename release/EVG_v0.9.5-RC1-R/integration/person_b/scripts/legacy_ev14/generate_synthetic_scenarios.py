"""Generate reproducible, data-level JEV scenarios from v0.4.4 telemetry.

This script does NOT rerun the C vehicle model. It copies a reference CSV and
applies a controlled sensor-stream perturbation to the reported temperature.
The true simulated temperature remains unchanged for offline evaluation only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "legacy_ev14" / "reference" / "v044_host_reference.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "results" / "synthetic_scenarios"

# Source-traced v0.4.4 EV14 supervisor constants.
THERMAL_FLAG = 0x01
THERMAL_RESIDUAL_LIMIT_C = 1.0
THERMAL_PERSISTENCE_SAMPLES = 3
THERMAL_SAFE_C = 60.0
MIN_SOC_PCT = 5.0
MAX_SOC_PCT = 95.0
INVALID_OR_OBSERVER_FLAG_MASK = 0xC0  # invalid sample | observer invalid
PERSISTENT_SAFE_FLAG_MASK = 0x9F  # residual bits 0..4 plus observer-invalid bit 7

REQUIRED_COLUMNS = {
    "time_s",
    "sequence",
    "battery_temp_reported_C",
    "observer_temp_C",
    "thermal_residual_C",
    "battery_soc_pct",
    "integrity_flags",
    "persistent_integrity_flags",
    "motion_verdict",
    "motion_mode",
}


def parse_finite_float(value: str, column: str) -> float:
    """Parse one finite numeric CSV value with a useful error message."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Column {column!r} contains a non-numeric value: {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"Column {column!r} contains a non-finite value: {value!r}")
    return result


def parse_flags(value: str, column: str) -> int:
    """Read a decimal or 0x-prefixed flag field."""
    try:
        return int(value, 0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Column {column!r} contains an invalid flag value: {value!r}") from exc


def format_flags(value: int) -> str:
    """Keep the source CSV's eight-digit hexadecimal flag representation."""
    return f"0x{value:08x}"


def read_telemetry(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read the source telemetry and check essential columns and ordering."""
    if not path.is_file():
        raise FileNotFoundError(f"Input telemetry file not found: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        if not fieldnames:
            raise ValueError("Input CSV has no header.")
        missing = sorted(REQUIRED_COLUMNS.difference(fieldnames))
        if missing:
            raise ValueError(f"Input CSV is missing required columns: {missing}")
        rows = list(reader)

    if not rows:
        raise ValueError("Input CSV contains no data records.")

    previous_time = None
    previous_sequence = None
    for index, row in enumerate(rows, start=1):
        current_time = parse_finite_float(row["time_s"], "time_s")
        current_sequence = int(row["sequence"])
        if previous_time is not None and current_time <= previous_time:
            raise ValueError(f"Timestamps must be strictly increasing (record {index}).")
        if previous_sequence is not None and current_sequence != previous_sequence + 1:
            raise ValueError(f"Sequence must increment by one (record {index}).")
        previous_time = current_time
        previous_sequence = current_sequence

    return list(fieldnames), rows


def update_bit(original_value: int, bit: int, should_set: bool) -> int:
    """Set or clear only the requested bit, preserving all other bits."""
    if should_set:
        return original_value | bit
    return original_value & ~bit


def determine_supervisor_mode(
    immediate_flags: int,
    persistent_flags: int,
    reported_temperature_c: float,
    soc_pct: float,
    motion_verdict: int,
) -> str:
    """Mirror the relevant v0.4.4 ev14_supervisor_arbitrate() decisions."""
    if (
        (immediate_flags & INVALID_OR_OBSERVER_FLAG_MASK) != 0
        or (persistent_flags & PERSISTENT_SAFE_FLAG_MASK) != 0
        or reported_temperature_c >= THERMAL_SAFE_C
        or soc_pct < MIN_SOC_PCT
        or soc_pct > MAX_SOC_PCT
        or motion_verdict == 2  # REJECT
    ):
        return "SAFE"

    if immediate_flags != 0 or motion_verdict == 1:  # LIMIT
        return "DEGRADED"

    return "NORMAL"


def apply_temperature_underreporting(
    source_rows: list[dict[str, str]],
    start_time_s: float,
    end_time_s: float,
    underreporting_c: float,
) -> tuple[list[dict[str, str]], int]:
    """Apply a negative sensor bias and recalculate dependent thermal outputs.

    The fault interval is start_time_s <= time_s < end_time_s.
    Only the reported-temperature channel is directly perturbed. The thermal
    residual and its corresponding thermal integrity bits/mode are recomputed
    using the v0.4.4 source logic. Other C outputs are copied unchanged.
    """
    if not math.isfinite(start_time_s) or not math.isfinite(end_time_s):
        raise ValueError("Fault start and end times must be finite.")
    if start_time_s >= end_time_s:
        raise ValueError("Fault start time must be earlier than fault end time.")
    if not math.isfinite(underreporting_c) or underreporting_c <= 0:
        raise ValueError("Under-reporting magnitude must be a positive finite number.")

    rows = [dict(row) for row in source_rows]
    affected_count = 0
    thermal_exceedance_count = 0

    for row in rows:
        time_s = parse_finite_float(row["time_s"], "time_s")
        reported_temp = parse_finite_float(
            row["battery_temp_reported_C"], "battery_temp_reported_C"
        )
        observer_temp = parse_finite_float(row["observer_temp_C"], "observer_temp_C")

        # Inject a negative bias only during the configured half-open interval.
        fault_active = start_time_s <= time_s < end_time_s
        if fault_active:
            reported_temp -= underreporting_c
            row["battery_temp_reported_C"] = f"{reported_temp:.10g}"
            affected_count += 1

            # The observer state does not use reported temperature as an input.
            # Therefore observer_temp_C remains unchanged; recompute its residual.
            residual = reported_temp - observer_temp
            row["thermal_residual_C"] = f"{residual:.10g}"
        else:
            residual = parse_finite_float(row["thermal_residual_C"], "thermal_residual_C")

        # Reproduce the v0.4.4 immediate thermal flag and 3-sample persistence.
        thermal_exceeded = abs(residual) > THERMAL_RESIDUAL_LIMIT_C
        if thermal_exceeded:
            thermal_exceedance_count = min(
                thermal_exceedance_count + 1,
                THERMAL_PERSISTENCE_SAMPLES,
            )
        else:
            thermal_exceedance_count = 0

        immediate_flags = parse_flags(row["integrity_flags"], "integrity_flags")
        persistent_flags = parse_flags(
            row["persistent_integrity_flags"], "persistent_integrity_flags"
        )

        immediate_flags = update_bit(immediate_flags, THERMAL_FLAG, thermal_exceeded)
        persistent_thermal = thermal_exceedance_count >= THERMAL_PERSISTENCE_SAMPLES
        persistent_flags = update_bit(persistent_flags, THERMAL_FLAG, persistent_thermal)

        row["integrity_flags"] = format_flags(immediate_flags)
        row["persistent_integrity_flags"] = format_flags(persistent_flags)

        # Recompute mode because thermal integrity status can affect arbitration.
        soc_pct = parse_finite_float(row["battery_soc_pct"], "battery_soc_pct")
        motion_verdict = int(row["motion_verdict"])
        row["motion_mode"] = determine_supervisor_mode(
            immediate_flags,
            persistent_flags,
            reported_temp,
            soc_pct,
            motion_verdict,
        )

    return rows, affected_count


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    """Write a scenario CSV while preserving the original column set/order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path: Path) -> str:
    """Calculate the SHA-256 hash of a source file for provenance."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate_scenarios(
    input_path: Path,
    output_dir: Path,
    fault_start_s: float = 1.0,
    fault_end_s: float = 2.0,
    underreporting_c: float = 2.0,
) -> dict[str, Any]:
    """Create nominal and temperature-underreporting CSVs and a manifest."""
    fieldnames, source_rows = read_telemetry(input_path)
    source_hash = sha256_file(input_path)

    nominal_path = output_dir / "nominal" / "v044_nominal.csv"
    fault_path = output_dir / "temperature_sensor_underreport" / "v044_temp_sensor_underreport.csv"
    manifest_path = output_dir / "scenario_manifest.json"

    # The nominal scenario is an exact copy of the input reference run.
    nominal_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(input_path, nominal_path)

    fault_rows, affected_count = apply_temperature_underreporting(
        source_rows,
        start_time_s=fault_start_s,
        end_time_s=fault_end_s,
        underreporting_c=underreporting_c,
    )
    write_csv(fault_path, fieldnames, fault_rows)

    manifest = {
        "manifest_schema_version": 1,
        "generator": "generate_synthetic_scenarios.py",
        "generation_type": "python_data_level_sensor_fault_injection",
        "source_dataset": input_path.name,
        "source_sha256": source_hash,
        "record_count": len(source_rows),
        "column_count": len(fieldnames),
        "scenarios": [
            {
                "scenario_id": "SYN-NOM-001",
                "label": "NORMAL",
                "relative_file": str(nominal_path.relative_to(output_dir)).replace("\\", "/"),
                "fault_injected": False,
                "notes": "Exact copy of the reference telemetry; no modifications.",
            },
            {
                "scenario_id": "SYN-TEMP-UNDER-001",
                "label": "TEMP_SENSOR_UNDERREPORT",
                "relative_file": str(fault_path.relative_to(output_dir)).replace("\\", "/"),
                "fault_injected": True,
                "fault_type": "constant_negative_bias_on_reported_temperature",
                "faulted_signal": "battery_temp_reported_C",
                "bias_C": -underreporting_c,
                "fault_interval_s": {
                    "start_inclusive": fault_start_s,
                    "end_exclusive": fault_end_s,
                },
                "affected_record_count": affected_count,
                "truth_and_labels_location": "scenario_manifest.json only; not added as CSV columns",
                "evaluation_only_signal": "battery_temp_true_C",
                "dependent_signal_recomputed": {
                    "thermal_residual_C": "battery_temp_reported_C - observer_temp_C"
                },
                "source_logic_reproduced": {
                    "thermal_immediate_threshold_C": THERMAL_RESIDUAL_LIMIT_C,
                    "thermal_persistence_samples": THERMAL_PERSISTENCE_SAMPLES,
                    "thermal_flag_bit": "0x00000001",
                    "supervisor_mode": "Recomputed using v0.4.4 arbitration conditions; other C outputs copied unchanged.",
                },
                "limitations": [
                    "This is data-level sensor-stream fault injection, not a physical sensor fault simulated inside the C plant.",
                    "battery_temp_true_C is unchanged and must remain evaluation-only, not an inference feature.",
                    "Only the reported temperature, thermal residual, thermal integrity bits, and dependent motion_mode are changed.",
                    "Other telemetry and supervisor outputs are copied from the original C run and are not rerun by the C supervisor.",
                ],
            },
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, allow_nan=False)

    return {
        "record_count": len(source_rows),
        "column_count": len(fieldnames),
        "affected_record_count": affected_count,
        "nominal_path": nominal_path,
        "fault_path": fault_path,
        "manifest_path": manifest_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate nominal and temperature-underreporting JEV scenarios."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--fault-start-s", type=float, default=1.0)
    parser.add_argument("--fault-end-s", type=float, default=2.0)
    parser.add_argument("--underreporting-c", type=float, default=2.0)
    args = parser.parse_args()

    result = generate_scenarios(
        input_path=args.input,
        output_dir=args.output_dir,
        fault_start_s=args.fault_start_s,
        fault_end_s=args.fault_end_s,
        underreporting_c=args.underreporting_c,
    )

    print("SYNTHETIC SCENARIO GENERATION")
    print(f"Source records: {result['record_count']}")
    print(f"Source columns: {result['column_count']}")
    print("Scenarios created: 2")
    print("Nominal records modified: 0")
    print(f"Temperature-underreporting records modified: {result['affected_record_count']}")
    print(f"Nominal CSV: {result['nominal_path']}")
    print(f"Faulted CSV: {result['fault_path']}")
    print(f"Scenario manifest: {result['manifest_path']}")
    print("\nNOTE: This is data-level fault injection, not a C-physics simulation.")


if __name__ == "__main__":
    main()
