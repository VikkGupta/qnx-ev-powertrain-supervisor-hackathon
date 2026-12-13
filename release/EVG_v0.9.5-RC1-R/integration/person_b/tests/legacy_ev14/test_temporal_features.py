
import unittest

try:
    from scripts.legacy_ev14.feature_extraction import extract_temporal_features
except ImportError:
    from scripts.legacy_ev14.feature_extraction import extract_temporal_features


def make_row(sequence, time_s, thermal=-0.5, current=50):
    """Create one telemetry record with controllable values."""

    return {
        "sequence": str(sequence),
        "time_s": str(time_s),
        "thermal_residual_C": str(thermal),
        "battery_current_A": str(current),
    }


class TestTemporalFeatures(unittest.TestCase):

    def test_first_sample_has_no_residual_rate(self):
        rows = [make_row(1, 0.01)]

        result = extract_temporal_features(rows, "test.csv")

        feature = result[0]["thermal_residual_rate_C_per_s"]

        self.assertIsNone(feature["value"])
        self.assertFalse(feature["valid"])

    def test_thermal_residual_rate_uses_actual_time(self):
        rows = [
            make_row(1, 0.01, thermal=0.5),
            make_row(2, 0.03, thermal=0.9),
        ]

        result = extract_temporal_features(rows, "test.csv")

        rate = result[1]["thermal_residual_rate_C_per_s"]

        # (0.9 - 0.5) / (0.03 - 0.01) = 20 °C/s
        self.assertAlmostEqual(rate["value"], 20.0)
        self.assertTrue(rate["valid"])

    def test_rolling_features_wait_for_full_window(self):
        rows = [
            make_row(i, i * 0.01)
            for i in range(1, 100)
        ]

        result = extract_temporal_features(rows, "test.csv")

        final_features = result[-1]

        self.assertFalse(
            final_features[
                "rolling_mean_100_samples_battery_current_A"
            ]["valid"]
        )

    def test_rolling_current_mean(self):
        rows = [
            make_row(i, i * 0.01, current=i)
            for i in range(1, 101)
        ]

        result = extract_temporal_features(rows, "test.csv")

        rolling_mean = result[-1][
            "rolling_mean_100_samples_battery_current_A"
        ]

        # Average of integers 1 through 100 = 50.5
        self.assertAlmostEqual(rolling_mean["value"], 50.5)
        self.assertTrue(rolling_mean["valid"])

    def test_rolling_thermal_mean_and_max(self):
        rows = [
            make_row(
                i,
                i * 0.01,
                thermal=-0.9 if i == 100 else 0.1,
            )
            for i in range(1, 101)
        ]

        result = extract_temporal_features(rows, "test.csv")

        final_features = result[-1]

        rolling_mean = final_features[
            "rolling_mean_100_samples_abs_thermal_residual_C"
        ]

        rolling_max = final_features[
            "rolling_max_100_samples_abs_thermal_residual_C"
        ]

        expected_mean = (99 * 0.1 + 0.9) / 100

        self.assertAlmostEqual(
            rolling_mean["value"], expected_mean
        )
        self.assertAlmostEqual(
            rolling_max["value"], 0.9
        )

    def test_missing_current_resets_rolling_window(self):
        rows = [
            make_row(
                i,
                i * 0.01,
                current="" if i == 50 else 50,
            )
            for i in range(1, 101)
        ]

        result = extract_temporal_features(rows, "test.csv")

        # Only 50 valid consecutive samples follow the missing value.
        rolling_mean = result[-1][
            "rolling_mean_100_samples_battery_current_A"
        ]

        self.assertIsNone(rolling_mean["value"])
        self.assertFalse(rolling_mean["valid"])

    def test_temporal_features_keep_evidence_id(self):
        rows = [make_row(7, 0.07)]

        result = extract_temporal_features(rows, "test.csv")

        for feature in result[0].values():
            self.assertEqual(
                feature["evidence_id"],
                "test.csv/sequence-7",
            )


if __name__ == "__main__":
    unittest.main()
