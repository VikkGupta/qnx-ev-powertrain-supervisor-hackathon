import pytest

from scripts.jev_v09.causal_history import (
    CausalHistoryBuffer,
    CausalReleaseObservation,
    DEFAULT_HISTORY_WINDOW_NS,
    DEFAULT_MAX_OBSERVATIONS,
)


def make_observation(
    slot=1,
    decision_ns=10,
    available_at_ns=20,
    *,
    campaign="host",
    prefix="nominal",
    values=None,
):
    return CausalReleaseObservation(
        campaign=campaign,
        prefix=prefix,
        slot=slot,
        decision_ns=decision_ns,
        available_at_ns=available_at_ns,
        values=values or {
            "request_f": 50.0,
            "request_r": 75.0,
            "soc": 0.8,
            "temp": 25.0,
        },
    )


def make_release_row(**overrides):
    row = {
        "slot": "1",
        "decision": "100",
        "finish": "200",
        "called": "1",
        "completed": "1",
    }
    row.update(overrides)
    return row


def make_classification(**overrides):
    result = {
        "observation_usable": True,
        "guardian_called": True,
        "batch_complete": True,
        "validation": {
            "values": {
                "request_f": 50.0,
                "request_r": 75.0,
                "soc": 0.8,
                "temp": 25.0,
            }
        },
    }
    result.update(overrides)
    return result


def test_empty_buffer_has_no_history():
    buffer = CausalHistoryBuffer()
    assert buffer.snapshot(1_000) == ()
    assert len(buffer) == 0


def test_from_release_accepts_only_guardian_called_complete_observation():
    sample = CausalReleaseObservation.from_release(
        make_release_row(),
        make_classification(),
        campaign="host",
        prefix="nominal",
    )

    assert sample is not None
    assert sample.source_key == ("host", "nominal", 1)
    assert sample.decision_ns == 100
    assert sample.available_at_ns == 200
    assert dict(sample.values) == {
        "request_f": 50.0,
        "request_r": 75.0,
        "soc": 0.8,
        "temp": 25.0,
    }


@pytest.mark.parametrize(
    "row,classification",
    [
        (make_release_row(called="0"), make_classification(guardian_called=False)),
        (make_release_row(completed="0"), make_classification(batch_complete=False)),
        (make_release_row(), make_classification(observation_usable=False)),
    ],
)
def test_from_release_omits_ineligible_observations(row, classification):
    sample = CausalReleaseObservation.from_release(
        row, classification, campaign="host", prefix="nominal"
    )
    assert sample is None


def test_snapshot_requires_sample_and_completion_before_cutoff():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=100, available_at_ns=200))
    buffer.append(make_observation(slot=2, decision_ns=200, available_at_ns=300))

    # The second row's finish equals the cutoff, so it is not yet available.
    snapshot = buffer.snapshot(300)
    assert [item.slot for item in snapshot] == [1]

    # At the next cutoff, the second release has completed and is usable.
    snapshot = buffer.snapshot(301)
    assert [item.slot for item in snapshot] == [1, 2]


def test_snapshot_excludes_current_and_future_decision_cutoffs():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=100, available_at_ns=150))
    buffer.append(make_observation(slot=2, decision_ns=200, available_at_ns=250))

    snapshot = buffer.snapshot(200)
    assert [item.slot for item in snapshot] == [1]


def test_one_second_window_includes_boundary_and_excludes_older_samples():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=100, available_at_ns=150))
    buffer.append(make_observation(slot=2, decision_ns=200, available_at_ns=250))

    # Slot 1 is exactly one second old and remains inside the inclusive window.
    snapshot = buffer.snapshot(100 + DEFAULT_HISTORY_WINDOW_NS)
    assert [item.slot for item in snapshot] == [1, 2]

    # Advance by one nanosecond: slot 1 is now outside the window.
    snapshot = buffer.snapshot(101 + DEFAULT_HISTORY_WINDOW_NS)
    assert [item.slot for item in snapshot] == [2]


def test_buffer_retains_at_most_100_real_observations():
    buffer = CausalHistoryBuffer()
    for slot in range(1, DEFAULT_MAX_OBSERVATIONS + 2):
        decision = slot * 10
        buffer.append(make_observation(
            slot=slot,
            decision_ns=decision,
            available_at_ns=decision + 1,
        ))

    assert len(buffer) == DEFAULT_MAX_OBSERVATIONS
    snapshot = buffer.snapshot(2_000)
    assert len(snapshot) == DEFAULT_MAX_OBSERVATIONS
    assert snapshot[0].slot == 2
    assert snapshot[-1].slot == 101


def test_missing_slots_are_not_interpolated():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=10, decision_ns=100, available_at_ns=110))
    buffer.append(make_observation(slot=13, decision_ns=130, available_at_ns=140))

    snapshot = buffer.snapshot(150)
    assert [item.slot for item in snapshot] == [10, 13]


def test_duplicate_source_identity_is_rejected():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1))
    with pytest.raises(ValueError, match="duplicate"):
        buffer.append(make_observation(slot=1, decision_ns=11, available_at_ns=21))


def test_out_of_order_observations_are_rejected():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=2, decision_ns=20, available_at_ns=30))
    with pytest.raises(ValueError, match="decision-time order"):
        buffer.append(make_observation(slot=3, decision_ns=19, available_at_ns=31))


def test_snapshot_cutoffs_must_be_nondecreasing():
    buffer = CausalHistoryBuffer()
    buffer.snapshot(100)
    with pytest.raises(ValueError, match="nondecreasing"):
        buffer.snapshot(99)


def test_uint64_timestamp_precision_is_preserved():
    timestamp = 18_446_744_073_709_551_000
    sample = make_observation(
        decision_ns=timestamp,
        available_at_ns=timestamp + 1,
    )
    buffer = CausalHistoryBuffer()
    buffer.append(sample)

    result = buffer.snapshot(timestamp + 2)
    assert result[0].decision_ns == timestamp


def test_non_finite_history_values_are_rejected():
    bad_values = {
        "request_f": float("nan"),
        "request_r": 75.0,
        "soc": 0.8,
        "temp": 25.0,
    }
    buffer = CausalHistoryBuffer()
    with pytest.raises(ValueError, match="finite"):
        buffer.append(make_observation(values=bad_values))




def test_buffer_rejects_mixed_campaign_or_prefix_until_reset():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=10, available_at_ns=20))

    with pytest.raises(ValueError, match="cannot mix campaign/prefix"):
        buffer.append(make_observation(
            slot=2,
            decision_ns=30,
            available_at_ns=40,
            campaign="qnx",
            prefix="nominal",
        ))

    buffer.reset()
    buffer.append(make_observation(
        slot=1,
        decision_ns=10,
        available_at_ns=20,
        campaign="qnx",
        prefix="nominal",
    ))
    snapshot = buffer.snapshot(21)
    assert [item.source_key for item in snapshot] == [("qnx", "nominal", 1)]


def test_late_backfill_is_rejected_after_snapshot():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=100, available_at_ns=150))
    buffer.snapshot(200)

    # This release would have been available at the earlier cutoff, so adding it
    # now would make historical snapshots depend on ingestion order.
    with pytest.raises(ValueError, match="late observation"):
        buffer.append(make_observation(
            slot=2,
            decision_ns=160,
            available_at_ns=190,
        ))


def test_observation_finishing_at_previous_cutoff_is_not_a_late_backfill():
    buffer = CausalHistoryBuffer()
    buffer.snapshot(200)
    buffer.append(make_observation(slot=1, decision_ns=150, available_at_ns=200))

    # Availability is strict: finish == cutoff was not eligible at cutoff 200.
    assert buffer.snapshot(201)[0].slot == 1


def test_equal_decision_timestamps_are_rejected():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(slot=1, decision_ns=100, available_at_ns=120))

    with pytest.raises(ValueError, match="strictly increasing decision-time"):
        buffer.append(make_observation(slot=2, decision_ns=100, available_at_ns=130))


def test_reset_clears_samples_and_cutoff_state():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation())
    buffer.snapshot(100)
    buffer.reset()

    assert len(buffer) == 0
    assert buffer.snapshot(1) == ()


def test_zero_torque_and_negative_torque_values_are_preserved():
    buffer = CausalHistoryBuffer()
    buffer.append(make_observation(values={
        "request_f": -40.0,
        "request_r": 0.0,
        "soc": 0.5,
        "temp": 30.0,
    }))

    result = buffer.snapshot(100)
    assert result[0].values["request_f"] == -40.0
    assert result[0].values["request_r"] == 0.0