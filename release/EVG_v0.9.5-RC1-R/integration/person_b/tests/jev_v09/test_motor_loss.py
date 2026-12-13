"""Tests for the v0.9 parameterised motor/inverter loss interface."""

from dataclasses import FrozenInstanceError

import pytest

from scripts.jev_v09.motor_loss import (
    MODEL_VERSION,
    MotorLossModel,
    MotorLossParameters,
)


def make_parameters(**overrides):
    values = {
        "a_w_per_nm2": 0.12,
        "b_w_per_rad_s": 1.5,
        "c_w_per_rad_s2": 0.02,
        "d_w": 8.0,
        "parameter_set_id": "synthetic_motor_demo_v1",
        "provenance": "synthetic test coefficients; not measured or calibrated",
    }
    values.update(overrides)
    return MotorLossParameters(**values)


def test_motoring_power_uses_mechanical_plus_nonnegative_loss():
    model = MotorLossModel(make_parameters())

    result = model.evaluate(torque_nm=50.0, angular_speed_rad_s=100.0)

    assert result.mechanical_power_w == pytest.approx(5000.0)
    # 0.12*50^2 + 1.5*100 + 0.02*100^2 + 8 = 658 W
    assert result.loss_power_w == pytest.approx(658.0)
    assert result.dc_power_w == pytest.approx(5658.0)
    assert result.operation == "motoring"
    assert result.model_version == MODEL_VERSION
    assert result.parameter_set_id == "synthetic_motor_demo_v1"


def test_regeneration_preserves_signed_dc_power():
    model = MotorLossModel(make_parameters())

    result = model.evaluate(torque_nm=-50.0, angular_speed_rad_s=100.0)

    assert result.mechanical_power_w == pytest.approx(-5000.0)
    assert result.loss_power_w == pytest.approx(658.0)
    assert result.dc_power_w == pytest.approx(-4342.0)
    assert result.operation == "regeneration"


def test_negative_torque_and_negative_speed_produce_positive_mechanical_power():
    model = MotorLossModel(make_parameters())

    result = model.evaluate(torque_nm=-50.0, angular_speed_rad_s=-100.0)

    assert result.mechanical_power_w == pytest.approx(5000.0)
    assert result.operation == "motoring"


def test_zero_torque_at_nonzero_speed_still_has_losses():
    model = MotorLossModel(make_parameters())

    result = model.evaluate(torque_nm=0.0, angular_speed_rad_s=100.0)

    # Speed-dependent terms and the constant term remain active at zero torque.
    assert result.mechanical_power_w == pytest.approx(0.0)
    assert result.loss_power_w == pytest.approx(358.0)
    assert result.dc_power_w == pytest.approx(358.0)
    assert result.operation == "zero_mechanical_power"


def test_zero_speed_with_nonzero_torque_keeps_torque_and_constant_losses():
    model = MotorLossModel(make_parameters())

    result = model.evaluate(torque_nm=50.0, angular_speed_rad_s=0.0)

    assert result.mechanical_power_w == pytest.approx(0.0)
    assert result.loss_power_w == pytest.approx(308.0)
    assert result.dc_power_w == pytest.approx(308.0)


def test_low_speed_regeneration_is_not_clipped_to_negative_dc_power():
    model = MotorLossModel(make_parameters())

    # Mechanical recovery is only 10 W, while conversion loss is larger.
    result = model.evaluate(torque_nm=-1.0, angular_speed_rad_s=10.0)

    assert result.mechanical_power_w == pytest.approx(-10.0)
    assert result.loss_power_w > 10.0
    assert result.dc_power_w > 0.0
    assert result.operation == "regeneration"


def test_loss_is_invariant_to_torque_and_speed_signs():
    model = MotorLossModel(make_parameters())

    forward = model.evaluate(torque_nm=25.0, angular_speed_rad_s=80.0)
    reverse = model.evaluate(torque_nm=-25.0, angular_speed_rad_s=-80.0)
    opposite = model.evaluate(torque_nm=-25.0, angular_speed_rad_s=80.0)

    assert forward.loss_power_w == pytest.approx(reverse.loss_power_w)
    assert forward.loss_power_w == pytest.approx(opposite.loss_power_w)


def test_all_zero_coefficients_are_a_valid_explicit_loss_free_baseline():
    params = make_parameters(
        a_w_per_nm2=0.0,
        b_w_per_rad_s=0.0,
        c_w_per_rad_s2=0.0,
        d_w=0.0,
        parameter_set_id="synthetic_loss_free_baseline",
    )
    result = MotorLossModel(params).evaluate(10.0, 20.0)

    assert result.loss_power_w == 0.0
    assert result.dc_power_w == pytest.approx(200.0)


@pytest.mark.parametrize(
    "field,value",
    [
        ("a_w_per_nm2", -0.1),
        ("b_w_per_rad_s", -0.1),
        ("c_w_per_rad_s2", -0.1),
        ("d_w", -0.1),
    ],
)
def test_negative_loss_coefficients_are_rejected(field, value):
    with pytest.raises(ValueError, match="non-negative"):
        make_parameters(**{field: value})


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_loss_coefficients_are_rejected(value):
    with pytest.raises(ValueError, match="finite"):
        make_parameters(a_w_per_nm2=value)


def test_boolean_coefficient_is_rejected():
    with pytest.raises(TypeError, match="real number"):
        make_parameters(a_w_per_nm2=True)


def test_extremely_large_parameter_is_rejected_cleanly():
    with pytest.raises(ValueError, match="representable as a float"):
        make_parameters(a_w_per_nm2=10**10000)


@pytest.mark.parametrize("field", ["parameter_set_id", "provenance"])
def test_parameter_provenance_fields_must_be_nonempty(field):
    with pytest.raises(ValueError, match="non-empty"):
        make_parameters(**{field: "  "})


def test_parameter_object_is_immutable():
    params = make_parameters()

    with pytest.raises(FrozenInstanceError):
        params.d_w = 0.0


@pytest.mark.parametrize("field", ["torque_nm", "angular_speed_rad_s"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_operating_inputs_are_rejected(field, value):
    model = MotorLossModel(make_parameters())
    inputs = {"torque_nm": 10.0, "angular_speed_rad_s": 20.0}
    inputs[field] = value

    with pytest.raises(ValueError, match="finite"):
        model.evaluate(**inputs)


@pytest.mark.parametrize("field", ["torque_nm", "angular_speed_rad_s"])
def test_boolean_operating_inputs_are_rejected(field):
    model = MotorLossModel(make_parameters())
    inputs = {"torque_nm": 10.0, "angular_speed_rad_s": 20.0}
    inputs[field] = True

    with pytest.raises(TypeError, match="real number"):
        model.evaluate(**inputs)


def test_extremely_large_operating_input_is_rejected_cleanly():
    model = MotorLossModel(make_parameters())
    with pytest.raises(ValueError, match="representable as a float"):
        model.evaluate(torque_nm=10**10000, angular_speed_rad_s=1.0)


def test_model_requires_parameter_contract_object():
    with pytest.raises(TypeError, match="MotorLossParameters"):
        MotorLossModel({})