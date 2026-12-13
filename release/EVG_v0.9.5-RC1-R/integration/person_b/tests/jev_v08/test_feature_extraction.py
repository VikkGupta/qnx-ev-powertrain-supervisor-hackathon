
import pytest

from scripts.jev_v08.feature_extraction import extract_features


def test_normal_torque_requests():
    features = extract_features(50, 75, 0.8, 25)

    assert features["front_demand_abs"] == 50
    assert features["rear_demand_abs"] == 75
    assert features["total_demand_abs"] == 125
    assert features["front_torque_share"] == pytest.approx(0.4)


def test_negative_torque_requests():
    features = extract_features(-50, -75, 0.8, 25)

    # Original signed requests must be preserved.
    assert features["request_f"] == -50
    assert features["request_r"] == -75

    # Magnitudes must remain positive.
    assert features["total_demand_abs"] == 125


def test_zero_torque_requests():
    features = extract_features(0, 0, 0.8, 25)

    # No division by zero when both requests are zero.
    assert features["total_demand_abs"] == 0
    assert features["front_torque_share"] == 0


def test_battery_margins():
    features = extract_features(50, 75, 0.8, 25)

    assert features["soc_lower_margin"] == pytest.approx(0.7)
    assert features["temperature_margin"] == 35


def test_custom_thresholds():
    features = extract_features(
        50, 75, 0.8, 25,
        soc_lower_limit=0.15,
        temperature_limit_c=55,
    )

    assert features["soc_lower_margin"] == pytest.approx(0.65)
    assert features["temperature_margin"] == 30
