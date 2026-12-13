"""Process release traces with a strictly causal v0.9 history context.

The v0.8 parser, validator/classifier and six existing features remain the
reference implementation. This v0.9 wrapper adds a prior-release history
snapshot and an audit report without changing the existing feature columns.
"""

import argparse
import csv
from pathlib import Path

from scripts.jev_v08.decision_point_filter import classify_release
from scripts.jev_v08.feature_extraction import extract_features
from scripts.jev_v08.parse_v08_traces import parse_release_csv
from scripts.jev_v08.process_jev_features import (
    FEATURE_FIELDS,
    INPUT_FIELDS,
    PROJECT_ROOT,
    REPORT_FIELDS,
    resolve_fixture_dir,
)
from scripts.jev_v09.causal_history import (
    CausalHistoryBuffer,
    CausalReleaseObservation,
    DEFAULT_HISTORY_WINDOW_NS,
    DEFAULT_MAX_OBSERVATIONS,
)


DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "v09_reference" / "features"
HISTORY_REPORT_FIELDS = (
    "slot",
    "decision_reached",
    "decision_ns",
    "history_count",
    "history_source_slots",
    "history_source_available_at_ns",
    "appended_to_history",
    "history_exclusion_reason",
)


def _history_exclusion_reason(classification):
    """Explain why the current release was not added to prior-release history."""
    if not classification["decision_reached"]:
        return "decision_not_reached"
    if not classification["guardian_called"]:
        return "guardian_not_called"
    if not classification["observation_usable"]:
        return "observation_not_usable"
    if not classification["batch_complete"]:
        return "batch_incomplete"
    return "not_history_eligible"


def process_release_csv(
    input_path,
    output_path,
    report_path=None,
    history_report_path=None,
    *,
    campaign=None,
    prefix=None,
    history_window_ns=DEFAULT_HISTORY_WINDOW_NS,
    history_max_observations=DEFAULT_MAX_OBSERVATIONS,
):
    """Generate v0.8 features plus v0.9 prior-release history diagnostics.

    The current release's snapshot is taken before the current release is
    considered for insertion. Only completed, usable, Guardian-called releases
    are appended. Partial strict-stop and plant-error releases can still appear
    in the ordinary feature output, preserving the established v0.8 behavior,
    but they do not become history samples.

    The history report records source slots and availability timestamps only;
    it does not invent rolling features or treat these diagnostic columns as
    model inputs. The 1-second window is based on decision cutoffs because the
    EM-01 trace does not provide per-signal acquisition timestamps.
    """
    input_path = Path(input_path)
    table = parse_release_csv(input_path)

    if table.has_errors:
        raise ValueError(
            f"Trace contains parsing issues: {table.issues}; "
            f"malformed rows: {len(table.malformed_rows)}"
        )

    # Each input release file represents one isolated campaign/prefix stream.
    campaign_key = "standalone" if campaign is None else str(campaign)
    prefix_key = input_path.stem if prefix is None else str(prefix)
    if not campaign_key.strip() or not prefix_key.strip():
        raise ValueError("campaign and prefix must be non-empty")

    history = CausalHistoryBuffer(
        window_ns=history_window_ns,
        max_observations=history_max_observations,
    )

    processed_rows = []
    report_rows = []
    history_rows = []

    for row in table.rows:
        classification = classify_release(row)
        validation = classification["validation"]
        validation_errors = "; ".join(validation["errors"])

        # First take a snapshot at this release's decision cutoff. This occurs
        # before the current row can possibly be appended to the buffer.
        if classification["decision_reached"]:
            decision_value = row.get("decision")
            history_snapshot = history.snapshot(decision_value)
            decision_ns = str(decision_value)
        else:
            history_snapshot = ()
            decision_ns = str(row.get("decision", ""))

        # Preserve the existing v0.8 feature eligibility and feature formulas.
        if classification["observation_usable"]:
            input_values = validation["values"]
            features = extract_features(**input_values)
            processed_rows.append({
                "slot": row["slot"],
                "batch": row["batch"],
                "schema_version": table.schema_version,
                **input_values,
                **{field: features[field] for field in FEATURE_FIELDS},
                "batch_outcome": classification["batch_outcome"],
                "batch_complete": classification["batch_complete"],
                "steps": classification["steps"],
            })
            exclusion_reason = ""
        else:
            if not classification["decision_reached"]:
                exclusion_reason = "decision_not_reached"
            elif not classification["guardian_called"]:
                exclusion_reason = "guardian_not_called"
            else:
                exclusion_reason = (
                    validation_errors or "inputs_not_advisory_usable"
                )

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

        # Decide whether this row may become a future history sample. This is
        # deliberately after the current feature calculation and snapshot.
        history_observation = CausalReleaseObservation.from_release(
            row,
            classification,
            campaign=campaign_key,
            prefix=prefix_key,
        )
        appended = history_observation is not None
        if appended:
            try:
                history.append(history_observation)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Cannot append history for slot {row.get('slot')}: {exc}"
                ) from exc
            history_exclusion_reason = ""
        else:
            history_exclusion_reason = _history_exclusion_reason(classification)

        # This is an audit-only record of the exact prior context, not a feature.
        history_rows.append({
            "slot": row.get("slot", ""),
            "decision_reached": classification["decision_reached"],
            "decision_ns": decision_ns,
            "history_count": len(history_snapshot),
            "history_source_slots": ";".join(
                str(item.slot) for item in history_snapshot
            ),
            "history_source_available_at_ns": ";".join(
                str(item.available_at_ns) for item in history_snapshot
            ),
            "appended_to_history": appended,
            "history_exclusion_reason": history_exclusion_reason,
        })

    # Write the same feature and classification schemas used by the v0.8 path.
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

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=feature_fields)
        writer.writeheader()
        writer.writerows(processed_rows)

    if report_path is None:
        report_path = output_path.with_name(
            output_path.stem + "_processing_report.csv"
        )
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(report_rows)

    if history_report_path is None:
        history_report_path = output_path.with_name(
            output_path.stem + "_history_report.csv"
        )
    history_report_path = Path(history_report_path)
    history_report_path.parent.mkdir(parents=True, exist_ok=True)
    with history_report_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=HISTORY_REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(history_rows)

    return len(processed_rows), len(report_rows), table.schema_version


def main():
    parser = argparse.ArgumentParser(
        description="Generate v0.9 JEV features with causal release history."
    )
    parser.add_argument(
        "--scenario",
        default="nominal_r01",
        help="Scenario name, without the _release.csv suffix.",
    )
    parser.add_argument(
        "--campaign",
        choices=["legacy", "v082_qnx", "v083_host"],
        default="v083_host",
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
        help="Directory for generated v0.9 feature and history files.",
    )
    args = parser.parse_args()

    fixture_dir = resolve_fixture_dir(args.campaign, args.fixture_dir)
    input_path = fixture_dir / f"{args.scenario}_release.csv"
    output_path = (
        args.output_dir / args.campaign / f"{args.scenario}_features.csv"
    )
    if not input_path.exists():
        raise FileNotFoundError(f"Input release CSV not found: {input_path}")

    feature_count, report_count, schema_version = process_release_csv(
        input_path,
        output_path,
        campaign=args.campaign,
        prefix=args.scenario,
    )
    report_path = output_path.with_name(
        output_path.stem + "_processing_report.csv"
    )
    history_report_path = output_path.with_name(
        output_path.stem + "_history_report.csv"
    )

    print("=" * 60)
    print("JEV v0.9 CAUSAL HISTORY PIPELINE")
    print("=" * 60)
    print(f"Campaign:                 {args.campaign}")
    print(f"Scenario:                 {args.scenario}")
    print(f"Detected schema:          {schema_version}")
    print(f"Usable observations:      {feature_count}")
    print(f"Reported release records: {report_count}")
    print(f"Feature file:             {output_path}")
    print(f"Processing report:        {report_path}")
    print(f"History report:           {history_report_path}")
    print("Processing complete.")


if __name__ == "__main__":
    main()