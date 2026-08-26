import unittest

from fan_widget.config import AppConfig


class AppConfigTests(unittest.TestCase):
    def test_poll_interval_is_clamped(self):
        low = AppConfig(poll_interval_ms=-1)
        low.validate()
        self.assertEqual(low.poll_interval_ms, AppConfig.MIN_POLL_INTERVAL_MS)

        high = AppConfig(poll_interval_ms=999_999)
        high.validate()
        self.assertEqual(high.poll_interval_ms, AppConfig.MAX_POLL_INTERVAL_MS)

    def test_invalid_temperature_order_uses_safe_defaults(self):
        config = AppConfig(temp_warning_c=95, temp_critical_c=80)
        config.validate()
        self.assertEqual(config.temp_warning_c, 75.0)
        self.assertEqual(config.temp_critical_c, 90.0)

    def test_temperatures_are_clamped(self):
        config = AppConfig(temp_warning_c=-10, temp_critical_c=500)
        config.validate()
        self.assertEqual(config.temp_warning_c, 0.0)
        self.assertEqual(config.temp_critical_c, 120.0)

    def test_unknown_control_mode_uses_normal(self):
        config = AppConfig(control_mode="turbo-inventado")
        config.validate()
        self.assertEqual(config.control_mode, "normal")

    def test_unknown_startup_profile_uses_normal(self):
        config = AppConfig(startup_profile="modo-inventado")
        config.validate()
        self.assertEqual(config.startup_profile, "normal")


if __name__ == "__main__":
    unittest.main()
