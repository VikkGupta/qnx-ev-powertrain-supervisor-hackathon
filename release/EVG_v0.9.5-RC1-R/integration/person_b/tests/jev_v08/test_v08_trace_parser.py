
import csv
from pathlib import Path

import pytest

from scripts.jev_v08.parse_v08_traces import (
    REQUIRED_RELEASE_FIELDS,
    REQUIRED_STEP_FIELDS,
    V083_REQUIRED_RELEASE_FIELDS,
    V083_REQUIRED_STEP_FIELDS,
    TraceFormatError,
    parse_release_csv,
    parse_steps_csv,
)


# ---------------------------------------------------------
# Helper functions
# ---------------------------------------------------------

def write_csv(path, headers, records):
    """Create a small CSV fixture for a parser test."""

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)


def make_release_row(**overrides):
    """Create a structurally valid legacy release record."""

    row = {name: "0" for name in REQUIRED_RELEASE_FIELDS}

    row.update({
        "slot": "1",
        "request_f": "50",
        "request_r": "75",
        "soc": "0.80",
        "temp": "25.0",
    })

    row.update(overrides)
    return row


def make_step_row(**overrides):
    """Create a structurally valid legacy plant-step record."""

    row = {name: "0" for name in REQUIRED_STEP_FIELDS}

    row.update({
        "slot": "1",
        "sub": "0",
        "mass": "2000.0",
        "pre0": "15.0",
    })

    row.update(overrides)
    return row


# ---------------------------------------------------------
# Legacy schema and general parser tests
# ---------------------------------------------------------

def test_release_parser_accepts_additional_columns(tmp_path):
    """New columns must not break name-based parsing."""

    path = tmp_path / "release.csv"

    headers = REQUIRED_RELEASE_FIELDS + ["new_v083_field"]
    row = make_release_row(new_v083_field="example")

    write_csv(path, headers, [row])

    trace = parse_release_csv(path)

    assert len(trace.rows) == 1
    assert trace.extra_columns == ["new_v083_field"]
    assert trace.rows[0]["new_v083_field"] == "example"
    assert not trace.has_errors


def test_steps_parser_accepts_additional_columns(tmp_path):
    """Plant-step parsing must also allow additional columns."""

    path = tmp_path / "steps.csv"

    headers = REQUIRED_STEP_FIELDS + ["extra_a", "extra_b"]
    row = make_step_row(extra_a="10", extra_b="20")

    write_csv(path, headers, [row])

    trace = parse_steps_csv(path)

    assert len(trace.rows) == 1
    assert trace.extra_columns == ["extra_a", "extra_b"]
    assert not trace.has_errors


def test_legacy_release_schema_is_detected(tmp_path):
    """A legacy release CSV must be detected as schema 0.8."""

    path = tmp_path / "legacy_release.csv"

    write_csv(
        path,
        REQUIRED_RELEASE_FIELDS,
        [make_release_row()],
    )

    trace = parse_release_csv(path)

    assert trace.schema_version == "0.8"
    assert len(trace.headers) == 40
    assert len(trace.rows) == 1
    assert not trace.has_errors


def test_legacy_steps_schema_is_detected(tmp_path):
    """A legacy steps CSV must be detected as schema 0.8."""

    path = tmp_path / "legacy_steps.csv"

    write_csv(
        path,
        REQUIRED_STEP_FIELDS,
        [make_step_row()],
    )

    trace = parse_steps_csv(path)

    assert trace.schema_version == "0.8"
    assert len(trace.headers) == 71
    assert len(trace.rows) == 1
    assert not trace.has_errors


def test_large_timestamp_precision_is_preserved(tmp_path):
    """Large nanosecond timestamps must not be converted to float."""

    path = tmp_path / "release.csv"

    timestamp = "1700000000000000001"
    row = make_release_row(scheduled=timestamp)

    write_csv(path, REQUIRED_RELEASE_FIELDS, [row])

    trace = parse_release_csv(path)

    assert trace.rows[0]["scheduled"] == timestamp


def test_nan_and_inf_values_are_preserved(tmp_path):
    """Intentional NaN/Inf values must not break structural parsing."""

    path = tmp_path / "steps.csv"

    row = make_step_row(
        mass="nan",
        pre0="inf",
        d0="-inf",
    )

    write_csv(path, REQUIRED_STEP_FIELDS, [row])

    trace = parse_steps_csv(path)

    assert trace.rows[0]["mass"] == "nan"
    assert trace.rows[0]["pre0"] == "inf"
    assert trace.rows[0]["d0"] == "-inf"
    assert not trace.has_errors


def test_duplicate_release_slot_is_reported(tmp_path):
    """Two release records must not silently share the same slot."""

    path = tmp_path / "release.csv"

    rows = [
        make_release_row(slot="1"),
        make_release_row(slot="1"),
    ]

    write_csv(path, REQUIRED_RELEASE_FIELDS, rows)

    trace = parse_release_csv(path)

    assert len(trace.rows) == 2
    assert any("duplicate release key" in issue for issue in trace.issues)


def test_duplicate_step_key_is_reported(tmp_path):
    """The same slot/substep combination must be reported."""

    path = tmp_path / "steps.csv"

    rows = [
        make_step_row(slot="1", sub="0"),
        make_step_row(slot="1", sub="0"),
    ]

    write_csv(path, REQUIRED_STEP_FIELDS, rows)

    trace = parse_steps_csv(path)

    assert len(trace.rows) == 2
    assert any("duplicate plant-step key" in issue for issue in trace.issues)


def test_malformed_row_is_preserved(tmp_path):
    """A row with too few values must be recorded, not silently lost."""

    path = tmp_path / "release.csv"

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(REQUIRED_RELEASE_FIELDS)
        writer.writerow(["1", "0", "0"])

    trace = parse_release_csv(path)

    assert len(trace.rows) == 0
    assert len(trace.malformed_rows) == 1
    assert trace.malformed_rows[0].actual_fields == 3
    assert trace.has_errors


def test_missing_required_column_is_rejected(tmp_path):
    """A missing mandatory column must cause a clear error."""

    path = tmp_path / "release.csv"

    headers = [
        name for name in REQUIRED_RELEASE_FIELDS
        if name != "request_f"
    ]

    write_csv(path, headers, [])

    with pytest.raises(TraceFormatError, match="missing required columns"):
        parse_release_csv(path)


def test_duplicate_header_is_rejected(tmp_path):
    """Duplicate headers make dictionary-based parsing ambiguous."""

    path = tmp_path / "release.csv"

    headers = REQUIRED_RELEASE_FIELDS + ["slot"]
    row = make_release_row()

    write_csv(path, headers, [row])

    with pytest.raises(TraceFormatError, match="duplicate headers"):
        parse_release_csv(path)


def test_blank_rows_are_counted(tmp_path):
    """Blank physical rows are counted separately."""

    path = tmp_path / "release.csv"

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(REQUIRED_RELEASE_FIELDS)
        writer.writerow(make_release_row().values())
        writer.writerow([])
        writer.writerow(make_release_row(slot="2").values())

    trace = parse_release_csv(path)

    assert len(trace.rows) == 2
    assert trace.blank_rows == 1
    assert not trace.has_errors


def test_invalid_integer_identifier_is_reported(tmp_path):
    """A non-integer slot must be reported."""

    path = tmp_path / "steps.csv"

    row = make_step_row(slot="not-a-number")

    write_csv(path, REQUIRED_STEP_FIELDS, [row])

    trace = parse_steps_csv(path)

    assert any("slot must be an integer" in issue for issue in trace.issues)


# ---------------------------------------------------------
# Portable v0.8.3 schema detection tests
# ---------------------------------------------------------

def test_v083_release_schema_is_detected(tmp_path):
    """A complete v0.8.3 release CSV must be detected correctly."""

    path = tmp_path / "release_v083.csv"

    row = make_release_row()
    row.update({
        "gate_stop_ns": "0",
        "gate_stop_flags": "0",
        "history_f": "0",
        "history_r": "0",
    })

    write_csv(path, V083_REQUIRED_RELEASE_FIELDS, [row])

    trace = parse_release_csv(path)

    assert trace.schema_version == "0.8.3"
    assert len(trace.headers) == 44
    assert len(trace.rows) == 1
    assert not trace.has_errors


def test_v083_steps_schema_is_detected(tmp_path):
    """A complete v0.8.3 steps CSV must be detected correctly."""

    path = tmp_path / "steps_v083.csv"

    row = make_step_row()
    row.update({
        "auth_flags": "0",
        "auth_check_ns": "0",
    })

    write_csv(path, V083_REQUIRED_STEP_FIELDS, [row])

    trace = parse_steps_csv(path)

    assert trace.schema_version == "0.8.3"
    assert len(trace.headers) == 73
    assert len(trace.rows) == 1
    assert not trace.has_errors


# ---------------------------------------------------------
# Real v0.8.3 handover fixture regression tests
# ---------------------------------------------------------

# Locate the repository's local v0.8.3 regression fixtures.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

V083_FIXTURE_ROOT = (
    PROJECT_ROOT
    / "runtime"
    / "handover"
    / "EVG_v083_JEV_Energy_Handover"
    / "EVG_QNX_RT_Application_v0.8.3"
    / "docs"
    / "jev_fixtures_v083"
)


@pytest.mark.parametrize(
    "campaign",
    ["v082_qnx", "v083_host"],
)
def test_v083_nominal_release_fixture(campaign):
    """Both campaigns must use the 44-column v0.8.3 release schema."""

    if not V083_FIXTURE_ROOT.exists():
        pytest.skip("Local v0.8.3 handover fixtures are unavailable")

    campaign_dir = next(
        (V083_FIXTURE_ROOT / campaign).glob("campaign_*")
    )

    release_path = (
        campaign_dir / "results" / "nominal_r01_release.csv"
    )

    trace = parse_release_csv(release_path)

    assert trace.schema_version == "0.8.3"
    assert len(trace.headers) == 44
    assert len(trace.rows) == 100
    assert not trace.has_errors


@pytest.mark.parametrize(
    "campaign",
    ["v082_qnx", "v083_host"],
)
def test_v083_nominal_steps_fixture(campaign):
    """Both campaigns must use the 73-column v0.8.3 step schema."""

    if not V083_FIXTURE_ROOT.exists():
        pytest.skip("Local v0.8.3 handover fixtures are unavailable")

    campaign_dir = next(
        (V083_FIXTURE_ROOT / campaign).glob("campaign_*")
    )

    steps_path = (
        campaign_dir / "results" / "nominal_r01_steps.csv"
    )

    trace = parse_steps_csv(steps_path)

    assert trace.schema_version == "0.8.3"
    assert len(trace.headers) == 73
    assert len(trace.rows) == 1000
    assert not trace.has_errors
