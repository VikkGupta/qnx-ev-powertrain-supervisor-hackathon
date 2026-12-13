
import csv

import pytest

from scripts.jev_v08.parse_v08_traces import REQUIRED_RELEASE_FIELDS
from scripts.jev_v08.process_jev_features import (
    process_release_csv,
    resolve_fixture_dir,
)


# Create a valid release record with all required trace columns.
def make_release(**overrides):
    row = {field: "0" for field in REQUIRED_RELEASE_FIELDS}

    # Supply a normal decision-point observation and completed batch.
    row.update({
        "slot": "1",
        "batch": "0",
        "decision": "24684258850329",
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

    # Allow individual tests to change selected values.
    row.update(overrides)
    return row


# Write complete release records using the supported v0.8 schema.
def write_release_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REQUIRED_RELEASE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


# Read a generated CSV and return its records.
def read_csv(path):
    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_process_release_csv(tmp_path):
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "output" / "features.csv"

    write_release_csv(input_path, [make_release()])

    # The function returns feature count, report count and schema version.
    feature_count, report_count, schema_version = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 1
    assert report_count == 1
    assert schema_version == "0.8"
    assert output_path.exists()

    rows = read_csv(output_path)

    assert len(rows) == 1
    assert rows[0]["slot"] == "1"
    assert float(rows[0]["request_f"]) == 50
    assert float(rows[0]["request_r"]) == 75
    assert float(rows[0]["front_demand_abs"]) == 50
    assert float(rows[0]["rear_demand_abs"]) == 75
    assert float(rows[0]["total_demand_abs"]) == 125
    assert float(rows[0]["front_torque_share"]) == pytest.approx(0.4)


def test_invalid_observation_is_reported_but_not_extracted(tmp_path):
    input_path = tmp_path / "invalid.csv"
    output_path = tmp_path / "features.csv"

    write_release_csv(
        input_path,
        [make_release(soc="1.2")],
    )

    feature_count, report_count, _ = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 0
    assert report_count == 1
    assert read_csv(output_path) == []

    report_path = output_path.with_name(
        "features_processing_report.csv"
    )
    report = read_csv(report_path)

    assert report[0]["observation_usable"] == "False"
    assert report[0]["included_in_features"] == "False"
    assert "soc must be between" in report[0]["validation_errors"]


def test_decision_not_reached_is_reported(tmp_path):
    input_path = tmp_path / "not_reached.csv"
    output_path = tmp_path / "features.csv"

    write_release_csv(
        input_path,
        [make_release(decision="0", called="0")],
    )

    feature_count, report_count, _ = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 0
    assert report_count == 1

    report_path = output_path.with_name(
        "features_processing_report.csv"
    )
    report = read_csv(report_path)

    assert report[0]["decision_reached"] == "False"
    assert report[0]["batch_outcome"] == "not_reached"
    assert report[0]["exclusion_reason"] == "decision_not_reached"


def test_guardian_not_called_is_reported_but_not_extracted(tmp_path):
    input_path = tmp_path / "guardian_not_called.csv"
    output_path = tmp_path / "features.csv"

    write_release_csv(
        input_path,
        [make_release(called="0")],
    )

    feature_count, report_count, _ = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 0
    assert report_count == 1
    assert read_csv(output_path) == []

    report_path = output_path.with_name(
        "features_processing_report.csv"
    )
    report = read_csv(report_path)

    assert report[0]["decision_reached"] == "True"
    assert report[0]["guardian_called"] == "False"
    assert report[0]["observation_usable"] == "False"
    assert report[0]["included_in_features"] == "False"
    assert report[0]["exclusion_reason"] == "guardian_not_called"

def test_strict_stop_observation_still_produces_features(tmp_path):
    input_path = tmp_path / "strict_stop.csv"
    output_path = tmp_path / "features.csv"

    write_release_csv(
        input_path,
        [
            make_release(
                completed="0",
                strict_stop="3",
                steps="5",
            )
        ],
    )

    feature_count, report_count, _ = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 1
    assert report_count == 1

    features = read_csv(output_path)
    assert features[0]["batch_outcome"] == "strict_stop"
    assert features[0]["batch_complete"] == "False"
    assert features[0]["steps"] == "5"


def test_plant_error_observation_still_produces_features(tmp_path):
    input_path = tmp_path / "plant_error.csv"
    output_path = tmp_path / "features.csv"

    write_release_csv(
        input_path,
        [make_release(terminal="1")],
    )

    feature_count, report_count, _ = process_release_csv(
        input_path,
        output_path,
    )

    assert feature_count == 1
    assert report_count == 1

    features = read_csv(output_path)
    assert features[0]["batch_outcome"] == "plant_error"
    assert features[0]["batch_complete"] == "False"


def test_missing_required_trace_column_is_rejected(tmp_path):
    input_path = tmp_path / "missing.csv"
    output_path = tmp_path / "features.csv"

    # Remove one required trace column from the CSV header.
    fields = [
        field for field in REQUIRED_RELEASE_FIELDS
        if field != "temp"
    ]

    row = make_release()
    row.pop("temp")

    with input_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerow(row)

    with pytest.raises(ValueError, match="missing required columns"):
        process_release_csv(input_path, output_path)


def test_resolve_fixture_dir_finds_single_campaign(tmp_path):
    # Create one campaign results directory.
    results_dir = (
        tmp_path
        / "campaign_20261203T082858Z_test"
        / "results"
    )
    results_dir.mkdir(parents=True)

    # The resolver should discover and return that directory.
    resolved = resolve_fixture_dir(
        "v083_host",
        campaign_root=tmp_path,
    )

    assert resolved == results_dir


def test_resolve_fixture_dir_rejects_missing_campaign_folder(tmp_path):
    # An empty campaign directory contains no results folder.
    with pytest.raises(FileNotFoundError, match="found 0"):
        resolve_fixture_dir(
            "v083_host",
            campaign_root=tmp_path,
        )


def test_resolve_fixture_dir_rejects_multiple_campaign_folders(tmp_path):
    # Create two campaign results directories.
    first_results = (
        tmp_path / "campaign_first" / "results"
    )
    second_results = (
        tmp_path / "campaign_second" / "results"
    )

    first_results.mkdir(parents=True)
    second_results.mkdir(parents=True)

    # The resolver must not arbitrarily choose one campaign.
    with pytest.raises(FileNotFoundError, match="found 2"):
        resolve_fixture_dir(
            "v083_host",
            campaign_root=tmp_path,
        )


def test_resolve_fixture_dir_accepts_custom_directory(tmp_path):
    custom_dir = tmp_path / "custom_fixtures"
    custom_dir.mkdir()

    # A custom directory is used directly without campaign discovery.
    assert resolve_fixture_dir(
        "v083_host",
        custom_fixture_dir=custom_dir,
    ) == custom_dir
