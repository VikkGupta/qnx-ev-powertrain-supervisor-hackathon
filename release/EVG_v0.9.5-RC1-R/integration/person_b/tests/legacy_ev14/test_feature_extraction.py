
import unittest

# Import the feature extraction function.
try:
    from scripts.legacy_ev14.feature_extraction import extract_features
except ImportError:
    from scripts.legacy_ev14.feature_extraction import extract_features


def make_valid_row():
    """Create one simple telemetry record with known values."""

    return {
        "sequence": "7",
        "time_s": "0.07",
        "speed_mps": "10",
        "thermal_residual_C": "-0.5",
        "voltage_residual_V": "-2.0",
        "terminal_power_residual_W": "-100",
        "conversion_residual_W": "-300",
        "soc_current_residual": "-0.000002",
        "battery_voltage_V": "400",
        "battery_current_A": "50",
    }


class TestFeatureExtraction(unittest.TestCase):

    def get_features(self, row):
        """Extract features from one test record."""
        records = extract_features([row], "test.csv")
        return records[0]["features"]

    def test_speed_conversion(self):
        """Check conversion from m/s to km/h."""
        features = self.get_features(make_valid_row())

        self.assertAlmostEqual(
            features["speed_kph"]["value"], 36.0
        )

    def test_absolute_residuals(self):
        """Check that negative residuals become positive magnitudes."""
        features = self.get_features(make_valid_row())

        self.assertAlmostEqual(
            features["absolute_thermal_residual_C"]["value"], 0.5
        )
        self.assertAlmostEqual(
            features["absolute_voltage_residual_V"]["value"], 2.0
        )
        self.assertAlmostEqual(
            features["absolute_terminal_power_residual_W"]["value"], 100.0
        )
        self.assertAlmostEqual(
            features["absolute_conversion_residual_W"]["value"], 300.0
        )
        self.assertAlmostEqual(
            features["absolute_soc_current_residual"]["value"], 0.000002
        )

    def test_voltage_current_power(self):
        """Check electrical power calculation."""
        features = self.get_features(make_valid_row())

        self.assertAlmostEqual(
            features["voltage_current_power_W"]["value"], 20000.0
        )

    def test_missing_input_is_invalid(self):
        """A missing source signal must not become zero."""
        row = make_valid_row()
        row["thermal_residual_C"] = ""

        features = self.get_features(row)

        thermal = features["absolute_thermal_residual_C"]

        self.assertIsNone(thermal["value"])
        self.assertFalse(thermal["valid"])
        self.assertEqual(thermal["quality"], "INVALID")

    def test_non_finite_input_is_invalid(self):
        """NaN and infinity must not produce valid features."""
        row = make_valid_row()
        row["speed_mps"] = "nan"

        features = self.get_features(row)

        speed = features["speed_kph"]

        self.assertIsNone(speed["value"])
        self.assertFalse(speed["valid"])

    def test_feature_evidence(self):
        """Every feature should retain its source record identity."""
        features = self.get_features(make_valid_row())

        for feature in features.values():
            self.assertEqual(
                feature["evidence_id"],
                "test.csv/sequence-7"
            )

    def test_feature_count(self):
        """Check that all seven expected features are generated."""
        features = self.get_features(make_valid_row())

        self.assertEqual(len(features), 7)


if __name__ == "__main__":
    unittest.main()
