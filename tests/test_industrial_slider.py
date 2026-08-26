import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from fan_widget.widgets.industrial_slider import IndustrialSlider


class IndustrialSliderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pointer_mapping_covers_full_manual_range(self):
        slider = IndustrialSlider()
        slider.setRange(0, 100)
        slider.resize(280, 45)
        self.assertEqual(slider._value_from_x(slider.TRACK_MARGIN), 0)
        self.assertEqual(slider._value_from_x(slider.width() / 2), 50)
        self.assertEqual(slider._value_from_x(slider.width() - slider.TRACK_MARGIN), 100)

    def test_pointer_mapping_is_clamped(self):
        slider = IndustrialSlider()
        slider.setRange(20, 80)
        slider.resize(280, 45)
        self.assertEqual(slider._value_from_x(-100), 20)
        self.assertEqual(slider._value_from_x(1000), 80)


if __name__ == "__main__":
    unittest.main()
