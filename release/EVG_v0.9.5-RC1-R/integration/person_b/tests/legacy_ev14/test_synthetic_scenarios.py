import unittest

try:
    from scripts.legacy_ev14.generate_synthetic_scenarios import apply_temperature_underreporting
except ImportError:
    from scripts.legacy_ev14.generate_synthetic_scenarios import apply_temperature_underreporting


def make_row(sequence, time_s, reported=25.0, observer=25.0, residual=0.0):
    return {
        "time_s": str(time_s),
        "sequence": str(sequence),
        "battery_temp_reported_C": str(reported),
        "observer_temp_C": str(observer),
        "thermal_residual_C": str(residual),
        "battery_soc_pct": "80.0",
        "integrity_flags": "0x00000000",
        "persistent_integrity_flags": "0x00000000",
        "motion_verdict": "0",
        "motion_mode": "NORMAL",
        "battery_temp_true_C": "25.0",
    }


class TestSyntheticScenarios(unittest.TestCase):

    def test_bias_applies_only_inside_configured_interval(self):
        rows = [make_row(i, t, reported=25.0, observer=25.0) for i, t in enumerate([0.0, 1.0, 1.5, 2.0], start=1)]
        changed, count = apply_temperature_underreporting(rows, 1.0, 2.0, 2.0)

        self.assertEqual(count, 2)
        self.assertEqual(float(changed[0]["battery_temp_reported_C"]), 25.0)
        self.assertEqual(float(changed[1]["battery_temp_reported_C"]), 23.0)
        self.assertEqual(float(changed[2]["battery_temp_reported_C"]), 23.0)
        self.assertEqual(float(changed[3]["battery_temp_reported_C"]), 25.0)

    def test_thermal_residual_is_recomputed(self):
        rows = [make_row(1, 1.0, reported=25.0, observer=24.9, residual=0.1)]
        changed, _ = apply_temperature_underreporting(rows, 1.0, 2.0, 2.0)

        self.assertAlmostEqual(float(changed[0]["thermal_residual_C"]), -1.9)

    def test_immediate_thermal_flag_is_set(self):
        rows = [make_row(1, 1.0, reported=25.0, observer=25.0)]
        changed, _ = apply_temperature_underreporting(rows, 1.0, 2.0, 2.0)

        self.assertEqual(int(changed[0]["integrity_flags"], 0) & 0x01, 0x01)

    def test_persistent_flag_appears_after_three_exceedances(self):
        rows = [make_row(i, float(i), reported=25.0, observer=25.0) for i in range(1, 5)]
        changed, _ = apply_temperature_underreporting(rows, 1.0, 4.0, 2.0)

        self.assertEqual(int(changed[0]["persistent_integrity_flags"], 0) & 0x01, 0)
        self.assertEqual(int(changed[1]["persistent_integrity_flags"], 0) & 0x01, 0)
        self.assertEqual(int(changed[2]["persistent_integrity_flags"], 0) & 0x01, 0x01)

    def test_supervisor_mode_degrades_then_becomes_safe_then_recovers(self):
        rows = [make_row(i, float(i), reported=25.0, observer=25.0) for i in range(1, 5)]
        changed, _ = apply_temperature_underreporting(rows, 1.0, 4.0, 2.0)

        self.assertEqual(changed[0]["motion_mode"], "DEGRADED")
        self.assertEqual(changed[1]["motion_mode"], "DEGRADED")
        self.assertEqual(changed[2]["motion_mode"], "SAFE")
        self.assertEqual(changed[3]["motion_mode"], "NORMAL")

    def test_plant_truth_is_unchanged(self):
        rows = [make_row(1, 1.0, reported=25.0, observer=25.0)]
        changed, _ = apply_temperature_underreporting(rows, 1.0, 2.0, 2.0)

        self.assertEqual(changed[0]["battery_temp_true_C"], "25.0")

    def test_source_rows_are_not_mutated(self):
        rows = [make_row(1, 1.0, reported=25.0, observer=25.0)]
        original_reported = rows[0]["battery_temp_reported_C"]
        apply_temperature_underreporting(rows, 1.0, 2.0, 2.0)

        self.assertEqual(rows[0]["battery_temp_reported_C"], original_reported)

    def test_invalid_fault_interval_is_rejected(self):
        rows = [make_row(1, 1.0)]
        with self.assertRaises(ValueError):
            apply_temperature_underreporting(rows, 2.0, 1.0, 2.0)


if __name__ == "__main__":
    unittest.main()
