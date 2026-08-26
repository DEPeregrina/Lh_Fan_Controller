import unittest

from fan_widget.profile_tools import build_calibrated_profile, validate_profile


BASE_PROFILE = {
    "NotebookModel": "Base",
    "CriticalTemperature": 85,
    "CriticalTemperatureOffset": 10,
    "FanConfigurations": [
        {
            "ReadAcpiMethod": "\\_SB.EC.FANG",
            "WriteAcpiMethod": "\\_SB.EC.FANW $",
            "ResetAcpiMethod": "\\_SB.EC.FANW 0xFF",
            "ResetRequired": True,
            "MinSpeedValue": 0,
            "MaxSpeedValue": 255,
        }
    ],
}


class ProfileToolsTests(unittest.TestCase):
    def test_valid_profile(self):
        self.assertEqual(validate_profile(BASE_PROFILE), [])

    def test_rejects_profile_without_write_method(self):
        profile = {**BASE_PROFILE, "FanConfigurations": [{"ReadRegister": 1}]}
        errors = validate_profile(profile)
        self.assertTrue(any("escritura" in error for error in errors))

    def test_build_changes_only_safe_calibration_fields(self):
        result = build_calibrated_profile(
            BASE_PROFILE,
            notebook_model="HP Test",
            author="Tester",
            critical_temperature=90,
            critical_offset=10,
            max_speed_values=[100],
        )
        self.assertEqual(result["NotebookModel"], "HP Test")
        self.assertEqual(result["FanConfigurations"][0]["MaxSpeedValue"], 100)
        self.assertEqual(
            result["FanConfigurations"][0]["WriteAcpiMethod"],
            BASE_PROFILE["FanConfigurations"][0]["WriteAcpiMethod"],
        )


if __name__ == "__main__":
    unittest.main()
