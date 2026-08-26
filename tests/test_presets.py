import unittest

from fan_widget.presets import PRESETS


class PresetTests(unittest.TestCase):
    def test_curves_are_monotonic_and_bounded(self):
        for preset in PRESETS.values():
            speeds = [preset.speed_for_temperature(temp) for temp in range(20, 111)]
            self.assertEqual(speeds, sorted(speeds))
            self.assertGreaterEqual(min(speeds), 0)
            self.assertLessEqual(max(speeds), 100)

    def test_expected_reference_points(self):
        self.assertEqual(PRESETS["eco"].speed_for_temperature(35), 20)
        self.assertEqual(PRESETS["eco"].speed_for_temperature(65), 50)
        self.assertEqual(PRESETS["normal"].speed_for_temperature(75), 90)
        self.assertEqual(PRESETS["performance"].speed_for_temperature(70), 100)

    def test_performance_is_never_slower_than_normal_or_eco(self):
        for temp in range(30, 83):
            eco = PRESETS["eco"].speed_for_temperature(temp)
            normal = PRESETS["normal"].speed_for_temperature(temp)
            performance = PRESETS["performance"].speed_for_temperature(temp)
            self.assertLessEqual(eco, normal)
            self.assertLessEqual(normal, performance)


if __name__ == "__main__":
    unittest.main()
