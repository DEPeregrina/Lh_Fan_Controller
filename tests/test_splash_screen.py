import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from fan_widget.widgets.splash_screen import StartupSplash


class SplashScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_status_and_progress_are_normalized(self):
        splash = StartupSplash()
        splash.set_status("cargando hardware", 150)
        self.assertEqual(splash.status_text, "CARGANDO HARDWARE")
        self.assertEqual(splash.progress, 100)
        splash.set_status("inicio", -5)
        self.assertEqual(splash.progress, 0)

    def test_animation_runs_only_while_visible(self):
        splash = StartupSplash()
        splash.show()
        self.app.processEvents()
        self.assertTrue(splash._rotation_timer.isActive())
        splash.hide()
        self.app.processEvents()
        self.assertFalse(splash._rotation_timer.isActive())


if __name__ == "__main__":
    unittest.main()
