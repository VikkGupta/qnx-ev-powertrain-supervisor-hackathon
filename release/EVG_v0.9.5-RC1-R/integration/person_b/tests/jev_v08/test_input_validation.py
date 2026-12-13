
import pytest

from scripts.jev_v08.input_validation import validate_inputs


def test_valid_inputs():
    result = validate_inputs(50, 75, 0.8, 25)

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["values"]["request_f"] == 50
    assert result["values"]["soc"] == 0.8


@pytest.mark.parametrize(
    "soc",
    [-0.1, 1.1, 2.0],
)
def test_rejects_soc_outside_physical_range(soc):
    result = validate_inputs(50, 75, soc, 25)

    assert result["valid"] is False
    assert any("soc must be between" in error for error in result["errors"])


@pytest.mark.parametrize(
    "value",
    [None, "abc"],
)
def test_rejects_missing_or_non_numeric_temperature(value):
    result = validate_inputs(50, 75, 0.8, value)

    assert result["valid"] is False


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf")],
)
def test_rejects_non_finite_values(value):
    result = validate_inputs(50, 75, 0.8, value)

    assert result["valid"] is False
    assert any("temp must be finite" in error for error in result["errors"])


def test_rejects_missing_front_request():
    result = validate_inputs(None, 75, 0.8, 25)

    assert result["valid"] is False
    assert any("request_f is missing" in error for error in result["errors"])


def test_soc_boundaries_are_valid():
    lower = validate_inputs(50, 75, 0.0, 25)
    upper = validate_inputs(50, 75, 1.0, 25)

    assert lower["valid"] is True
    assert upper["valid"] is True

def test_valid_inputs_are_advisory_usable():
    result = validate_inputs(50, 75, 0.80, 25)

    assert result["numerically_valid"] is True
    assert result["plant_domain_valid"] is True
    assert result["advisory_usable"] is True
    assert result["interventions"] == []


def test_low_soc_is_valid_but_requires_intervention():
    result = validate_inputs(50, 75, 0.08, 25)

    assert result["numerically_valid"] is True
    assert result["plant_domain_valid"] is True
    assert result["advisory_usable"] is True
    assert result["fields"]["soc"]["intervention_required"] is True


def test_high_temperature_is_valid_but_requires_intervention():
    result = validate_inputs(50, 75, 0.80, 65)

    assert result["plant_domain_valid"] is True
    assert result["advisory_usable"] is True
    assert result["fields"]["temp"]["intervention_required"] is True


def test_torque_above_guardian_limit_is_not_invalid():
    result = validate_inputs(170, 75, 0.80, 25)

    assert result["numerically_valid"] is True
    assert result["plant_domain_valid"] is True
    assert result["advisory_usable"] is True
    assert result["fields"]["request_f"]["intervention_required"] is True


def test_soc_below_plant_domain_is_not_advisory_usable():
    result = validate_inputs(50, 75, 0.04, 25)

    assert result["numerically_valid"] is True
    assert result["plant_domain_valid"] is False
    assert result["advisory_usable"] is False


def test_soc_upper_boundary_requires_intervention():
    result = validate_inputs(50, 75, 0.95, 25)

    assert result["plant_domain_valid"] is True
    assert result["fields"]["soc"]["intervention_required"] is True


def test_temperature_at_intervention_boundary():
    result = validate_inputs(50, 75, 0.80, 60)

    assert result["plant_domain_valid"] is True
    assert result["fields"]["temp"]["intervention_required"] is True


def test_temperature_at_plant_lower_boundary_is_valid():
    result = validate_inputs(50, 75, 0.80, -40)

    assert result["plant_domain_valid"] is True
    assert result["advisory_usable"] is True