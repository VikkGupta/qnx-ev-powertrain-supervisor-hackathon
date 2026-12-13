
from pathlib import Path

from scripts.jev_v08.parse_v08_traces import TraceTable
from scripts.jev_v08.validate_v08_trace_quality import validate_trace_pair


def make_release(slot=1, skipped=0, tick_before=0, tick_after=2, steps=2):
    return {
        "slot": str(slot),
        "skipped": str(skipped),
        "tick_before": str(tick_before),
        "tick_after": str(tick_after),
        "steps": str(steps),
    }


def make_step(slot, sub, tick_before, tick_after):
    return {
        "slot": str(slot),
        "sub": str(sub),
        "tick_before": str(tick_before),
        "tick_after": str(tick_after),
    }


def make_trace(rows):
    return TraceTable(
        file_path=Path("test.csv"),
        headers=[],
        rows=rows,
        required_fields=(),
    )


def test_valid_two_step_release_passes():
    releases = make_trace([make_release()])
    steps = make_trace([
        make_step(1, 0, 0, 1),
        make_step(1, 1, 1, 2),
    ])

    assert validate_trace_pair(releases, steps).passed


def test_rejected_attempt_does_not_count_as_successful_step():
    releases = make_trace([
        make_release(tick_before=0, tick_after=1, steps=1)
    ])
    steps = make_trace([
        make_step(1, 0, 0, 1),
        make_step(1, 1, 1, 1),
    ])

    assert validate_trace_pair(releases, steps).passed


def test_missing_release_is_detected():
    releases = make_trace([])
    steps = make_trace([make_step(2, 0, 0, 1)])

    report = validate_trace_pair(releases, steps)

    assert not report.passed
    assert any("missing release slot" in issue for issue in report.issues)


def test_wrong_successful_step_count_is_detected():
    releases = make_trace([
        make_release(tick_before=0, tick_after=2, steps=1)
    ])
    steps = make_trace([
        make_step(1, 0, 0, 1),
        make_step(1, 1, 1, 2),
    ])

    report = validate_trace_pair(releases, steps)

    assert not report.passed
    assert any("release.steps" in issue for issue in report.issues)


def test_skipped_slot_counter_is_checked():
    releases = make_trace([
        make_release(slot=1, skipped=0),
        make_release(slot=4, skipped=1, tick_before=2, tick_after=4),
    ])
    steps = make_trace([
        make_step(1, 0, 0, 1),
        make_step(1, 1, 1, 2),
        make_step(4, 0, 2, 3),
        make_step(4, 1, 3, 4),
    ])

    report = validate_trace_pair(releases, steps)

    assert not report.passed
    assert any("skipped counter" in issue for issue in report.issues)


def test_substep_order_is_checked():
    releases = make_trace([make_release()])
    steps = make_trace([
        make_step(1, 0, 0, 1),
        make_step(1, 2, 1, 2),
    ])

    report = validate_trace_pair(releases, steps)

    assert not report.passed
    assert any("substep order" in issue for issue in report.issues)
