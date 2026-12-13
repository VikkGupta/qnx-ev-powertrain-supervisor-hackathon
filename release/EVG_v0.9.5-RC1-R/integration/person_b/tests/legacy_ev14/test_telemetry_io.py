
import unittest
from scripts.legacy_ev14.telemetry_io import REQUIRED_COLUMNS, validate_telemetry


# Create one valid sample telemetry record for testing
def make_valid_row():
    row = {column: "0" for column in REQUIRED_COLUMNS}

    row.update({
        "schema_version": "1",
        "time_s": "0.01",
        "sequence": "1",
        "speed_mps": "10.0",
        "ax_mps2": "1.5",
        "ay_mps2": "0.5",
        "battery_soc_pct": "80.0",
        "battery_voltage_V": "766.0",
        "battery_current_A": "70.0",
        "battery_terminal_power_W": "53620.0",
        "battery_temp_reported_C": "25.0",
        "observer_temp_C": "25.0",
        "thermal_residual_C": "0.0",
        "voltage_residual_V": "0.0",
        "terminal_power_residual_W": "0.0",
        "conversion_residual_W": "0.0",
        "soc_current_residual": "0.0",
        "powertrain_limit_flags": "0x00000000",
        "integrity_flags": "0x00000000",
        "persistent_integrity_flags": "0x00000000",
        "motion_flags": "0x00000000",
        "motion_mode": "NORMAL",
    })

    return row


class TestTelemetryValidation(unittest.TestCase):

    # Helper to validate sample data
    def validate(self, rows, columns=None):
        if columns is None:
            columns = REQUIRED_COLUMNS.copy()

        return validate_telemetry(columns, rows)

    # A valid record should pass
    def test_valid_record(self):
        rows = [make_valid_row()]
        self.assertEqual(self.validate(rows), [])

    # Missing required columns should be detected
    def test_missing_column(self):
        columns = REQUIRED_COLUMNS.copy()
        columns.remove("speed_mps")

        issues = self.validate([make_valid_row()], columns)

        self.assertTrue(
            any("Missing required columns" in issue for issue in issues)
        )

    # Empty cells should be detected
    def test_empty_value(self):
        row = make_valid_row()
        row["speed_mps"] = ""

        issues = self.validate([row])

        self.assertTrue(
            any("Empty value" in issue for issue in issues)
        )

    # Invalid numeric values should be detected
    def test_invalid_numeric_value(self):
        row = make_valid_row()
        row["speed_mps"] = "fast"

        issues = self.validate([row])

        self.assertTrue(
            any("Invalid numeric value" in issue for issue in issues)
        )

    # NaN should be rejected
    def test_nan_value(self):
        row = make_valid_row()
        row["speed_mps"] = "nan"

        issues = self.validate([row])

        self.assertTrue(
            any("Invalid numeric value" in issue for issue in issues)
        )

    # Infinity should be rejected
    def test_infinite_value(self):
        row = make_valid_row()
        row["battery_voltage_V"] = "inf"

        issues = self.validate([row])

        self.assertTrue(
            any("Invalid numeric value" in issue for issue in issues)
        )

    # Duplicate timestamps should be detected
    def test_duplicate_timestamp(self):
        row1 = make_valid_row()
        row2 = make_valid_row()

        row2["time_s"] = "0.01"
        row2["sequence"] = "2"

        issues = self.validate([row1, row2])

        self.assertTrue(
            any("Timestamps are not strictly increasing" in issue
                for issue in issues)
        )

    # Broken sequence numbers should be detected
    def test_broken_sequence(self):
        row1 = make_valid_row()
        row2 = make_valid_row()

        row2["time_s"] = "0.02"
        row2["sequence"] = "3"

        issues = self.validate([row1, row2])

        self.assertTrue(
            any("Sequence numbers are not continuous" in issue
                for issue in issues)
        )

    # Invalid hexadecimal flags should be detected
    def test_invalid_flag(self):
        row = make_valid_row()
        row["integrity_flags"] = "NOT_A_FLAG"

        issues = self.validate([row])

        self.assertTrue(
            any("Invalid flag value" in issue for issue in issues)
        )

    # Unsupported schema versions should be detected
    def test_unsupported_schema(self):
        row = make_valid_row()
        row["schema_version"] = "2"

        issues = self.validate([row])

        self.assertTrue(
            any("Unexpected or mixed schema versions" in issue
                for issue in issues)
        )


    def test_invalid_soc(self):
        row = make_valid_row()
        row["battery_soc_pct"] = "105"
        issues = self.validate([row])
        self.assertTrue(any("battery_soc_pct above maximum" in x for x in issues))

    def test_negative_speed(self):
        row = make_valid_row()
        row["speed_mps"] = "-5"
        issues = self.validate([row])
        self.assertTrue(any("speed_mps below minimum" in x for x in issues))

    def test_invalid_accelerator(self):
        row = make_valid_row()
        row["accelerator_0_1"] = "1.5"
        issues = self.validate([row])
        self.assertTrue(any("accelerator_0_1 above maximum" in x for x in issues))

    def test_negative_brake(self):
        row = make_valid_row()
        row["brake_0_1"] = "-0.1"
        issues = self.validate([row])
        self.assertTrue(any("brake_0_1 below minimum" in x for x in issues))

    def test_negative_voltage(self):
        row = make_valid_row()
        row["battery_voltage_V"] = "-10"
        issues = self.validate([row])
        self.assertTrue(any("battery_voltage_V below minimum" in x for x in issues))



if __name__ == "__main__":
    unittest.main(verbosity=2)
