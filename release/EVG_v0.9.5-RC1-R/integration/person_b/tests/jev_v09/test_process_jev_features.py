"""Integration tests for the v0.9 causal-history release pipeline."""

import csv

import pytest

from scripts.jev_v08.parse_v08_traces import REQUIRED_RELEASE_FIELDS
from scripts.jev_v09.process_jev_features import process_release_csv


def make_release(
    *,
    slot,
    decision_ns,
    finish_ns=None,
    **overrides,
):
    """Make one valid release row with controllable causal timestamps."""
    if finish_ns is None:
        finish_ns = decision_ns + 100_000

    row = {field: "0" for field in REQUIRED_RELEASE_FIELDS}
    row.update({
        "slot": str(slot),
        "batch": "0",
        "decision": str(decision_ns),
        "finish": str(finish_ns),
        "called": "1",
        "request_f": "50",
        "request_r": "75",
        "soc": "0.8",
        "temp": "25",
        "completed": "1",
        "strict_stop": "0",
        "terminal": "0",
        "steps": "10",
    })
    row.update({key: str(value) for key, value in overrides.items()})
    return row


def write_release_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REQUIRED_RELEASE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def run_pipeline(tmp_path, rows):
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "out" / "features.csv"
    write_release_csv(input_path, rows)
    counts = process_release_csv(
        input_path,
        output_path,
        campaign="test_campaign",
        prefix="test_scenario",
    )
    report_path = output_path.with_name("features_processing_report.csv")
    history_path = output_path.with_name("features_history_report.csv")
    return counts, read_csv(output_path), read_csv(report_path), read_csv(history_path)


def test_snapshot_contains_only_prior_completed_releases(tmp_path):
    _, features, _, history = run_pipeline(tmp_path, [
        make_release(slot=1, decision_ns=1_000_000_000),
        make_release(slot=2, decision_ns=1_010_000_000),
    ])

    assert len(features) == 2
    assert [row["history_count"] for row in history] == ["0", "1"]
    assert history[0]["history_source_slots"] == ""
    assert history[1]["history_source_slots"] == "1"
    assert history[0]["appended_to_history"] == "True"
    assert history[1]["appended_to_history"] == "True"
    # The v0.8 engineered feature schema remains unchanged.
    assert "history_count" not in features[0]


def test_strict_stop_remains_a_feature_but_is_not_history(tmp_path):
    _, features, _, history = run_pipeline(tmp_path, [
        make_release(
            slot=1,
            decision_ns=1_000_000_000,
            completed="0",
            strict_stop="3",
            steps="5",
        ),
        make_release(slot=2, decision_ns=1_010_000_000),
    ])

    assert len(features) == 2
    assert features[0]["batch_outcome"] == "strict_stop"
    assert history[0]["appended_to_history"] == "False"
    assert history[0]["history_exclusion_reason"] == "batch_incomplete"
    assert history[1]["history_count"] == "0"


def test_plant_error_remains_a_feature_but_is_not_history(tmp_path):
    _, features, _, history = run_pipeline(tmp_path, [
        make_release(
            slot=1,
            decision_ns=1_000_000_000,
            terminal="1",
        ),
        make_release(slot=2, decision_ns=1_010_000_000),
    ])

    assert len(features) == 2
    assert features[0]["batch_outcome"] == "plant_error"
    assert history[0]["appended_to_history"] == "False"
    assert history[0]["history_exclusion_reason"] == "batch_incomplete"
    assert history[1]["history_count"] == "0"


def test_guardian_not_called_release_does_not_enter_history(tmp_path):
    _, features, report, history = run_pipeline(tmp_path, [
        make_release(slot=1, decision_ns=1_000_000_000, called="0"),
        make_release(slot=2, decision_ns=1_010_000_000),
    ])

    assert len(features) == 1
    assert report[0]["exclusion_reason"] == "guardian_not_called"
    assert history[0]["history_exclusion_reason"] == "guardian_not_called"
    assert history[1]["history_count"] == "0"


def test_invalid_inputs_do_not_enter_history(tmp_path):
    _, features, _, history = run_pipeline(tmp_path, [
        make_release(slot=1, decision_ns=1_000_000_000, soc="1.2"),
        make_release(slot=2, decision_ns=1_010_000_000),
    ])

    assert len(features) == 1
    assert history[0]["appended_to_history"] == "False"
    assert history[1]["history_count"] == "0"


def test_finish_equal_to_cutoff_is_not_yet_visible(tmp_path):
    _, _, _, history = run_pipeline(tmp_path, [
        make_release(
            slot=1,
            decision_ns=1_000_000_000,
            finish_ns=1_010_000_000,
        ),
        make_release(slot=2, decision_ns=1_010_000_000),
        make_release(slot=3, decision_ns=1_020_000_000),
    ])

    assert history[1]["history_count"] == "0"
    assert history[2]["history_count"] == "2"
    assert history[2]["history_source_slots"] == "1;2"


def test_out_of_order_decision_cutoffs_are_rejected(tmp_path):
    input_path = tmp_path / "out_of_order.csv"
    output_path = tmp_path / "features.csv"
    write_release_csv(input_path, [
        make_release(slot=1, decision_ns=1_000_000_000),
        make_release(slot=2, decision_ns=900_000_000),
    ])

    with pytest.raises(ValueError, match="snapshot cutoffs must be nondecreasing"):
        process_release_csv(
            input_path,
            output_path,
            campaign="test_campaign",
            prefix="test_scenario",
        )