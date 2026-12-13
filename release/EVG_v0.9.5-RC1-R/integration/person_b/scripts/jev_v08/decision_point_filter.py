
"""Classify JEV release records by observation eligibility and batch outcome."""

try:
    from input_validation import validate_inputs
except ModuleNotFoundError:
    from scripts.jev_v08.input_validation import validate_inputs


def _read_integer(row, field_name):
    """Read a required integer field from a release record."""
    try:
        return int(row[field_name])
    except (KeyError, TypeError, ValueError):
        raise ValueError(
            f"{field_name} must contain a valid integer"
        ) from None


def classify_release(row):
    """Classify one release without mixing inputs and later outcomes."""

    # Read the decision timestamp and determine whether the decision point was reached.
    decision_timestamp = _read_integer(row, "decision")

    if decision_timestamp < 0:
        raise ValueError("decision must not be negative")

    decision_reached = decision_timestamp > 0

    # EM-01: only rows where Guardian was actually called are offline candidates.
    guardian_called_value = _read_integer(row, "called")
    if guardian_called_value not in (0, 1):
        raise ValueError("called must be either 0 or 1")
    guardian_called = guardian_called_value == 1

    # Validate the four approved vehicle observations.
    validation = validate_inputs(
        row.get("request_f"),
        row.get("request_r"),
        row.get("soc"),
        row.get("temp"),
    )

    # An observation is usable only if a decision point was reached and inputs pass validation.
    observation_usable = (
        decision_reached
        and guardian_called
        and validation["advisory_usable"]
    )

    # Read plant outcome fields separately from the observation.
    completed = _read_integer(row, "completed")
    strict_stop = _read_integer(row, "strict_stop")
    terminal = _read_integer(row, "terminal")
    steps = _read_integer(row, "steps")

    # Classify why the associated batch did or did not complete.
    if not decision_reached:
        batch_outcome = "not_reached"
    elif strict_stop != 0:
        batch_outcome = "strict_stop"
    elif terminal != 0:
        batch_outcome = "plant_error"
    elif completed == 1:
        batch_outcome = "completed"
    else:
        batch_outcome = "incomplete"

    # A complete batch must have completed without a strict stop or plant error.
    batch_complete = batch_outcome == "completed"

    return {
        "decision_reached": decision_reached,
        "guardian_called": guardian_called,
        "observation_usable": observation_usable,
        "batch_outcome": batch_outcome,
        "batch_complete": batch_complete,
        "steps": steps,
        "validation": validation,
    }
