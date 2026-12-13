
import pytest

from scripts.jev_v08.decision_point_filter import classify_release


# A normal release record with valid inputs and a completed batch.
def make_release(**overrides):
    row = {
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
    }

    # Change only the fields specified by each test.
    row.update(overrides)
    return row


def test_normal_release_is_usable_and_complete():
    result = classify_release(make_release())

    assert result["decision_reached"] is True
    assert result["guardian_called"] is True
    assert result["observation_usable"] is True
    assert result["batch_outcome"] == "completed"
    assert result["batch_complete"] is True


def test_strict_stop_can_have_usable_observation():
    result = classify_release(
        make_release(
            completed="0",
            strict_stop="3",
            steps="5",
        )
    )

    assert result["decision_reached"] is True
    assert result["observation_usable"] is True
    assert result["batch_outcome"] == "strict_stop"
    assert result["batch_complete"] is False
    assert result["steps"] == 5


def test_zero_decision_timestamp_means_not_reached():
    result = classify_release(
        make_release(decision="0")
    )

    assert result["decision_reached"] is False
    assert result["observation_usable"] is False
    assert result["batch_outcome"] == "not_reached"
    assert result["batch_complete"] is False


def test_invalid_input_makes_observation_unusable():
    result = classify_release(
        make_release(temp="nan")
    )

    assert result["decision_reached"] is True
    assert result["observation_usable"] is False
    assert result["batch_outcome"] == "completed"


def test_plant_error_prevents_complete_batch_classification():
    result = classify_release(
        make_release(terminal="1")
    )

    assert result["batch_outcome"] == "plant_error"
    assert result["batch_complete"] is False


def test_incomplete_batch_is_not_complete():
    result = classify_release(
        make_release(completed="0")
    )

    assert result["batch_outcome"] == "incomplete"
    assert result["batch_complete"] is False


def test_release_without_guardian_call_is_not_usable():
    result = classify_release(make_release(called="0"))

    assert result["decision_reached"] is True
    assert result["guardian_called"] is False
    assert result["observation_usable"] is False


@pytest.mark.parametrize("called", ["-1", "2", "abc"])
def test_invalid_called_value_is_rejected(called):
    with pytest.raises(ValueError, match="called"):
        classify_release(make_release(called=called))


def test_negative_decision_timestamp_is_rejected():
    with pytest.raises(ValueError, match="must not be negative"):
        classify_release(make_release(decision="-1"))


@pytest.mark.parametrize(
    "field",
    ["called", "completed", "strict_stop", "terminal", "steps"],
)
def test_missing_outcome_field_is_rejected(field):
    row = make_release()
    del row[field]

    with pytest.raises(ValueError):
        classify_release(row)
