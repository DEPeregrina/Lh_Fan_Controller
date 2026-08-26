import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog

from fan_widget.config import AppConfig
from fan_widget.profile_selection import ProfileDiscovery
from fan_widget.profile_tools import SystemFingerprint
from fan_widget.widgets.settings_dialog import SettingsDialog


class FakeAutostart:
    def __init__(self, enabled=False):
        self.is_enabled = enabled
        self.requested = None

    def set_enabled(self, enabled):
        self.requested = enabled
        self.is_enabled = enabled


class UnavailableClient:
    is_available = False


class SettingsDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _dialog(self, config=None, autostart=None):
        fingerprint = SystemFingerprint("HP", "Test Laptop", "1", "test")
        discovery = ProfileDiscovery("HP", "Test Laptop", ())
        with (
            patch("fan_widget.widgets.settings_dialog.SystemFingerprint.detect", return_value=fingerprint),
            patch("fan_widget.widgets.settings_dialog.discover_profiles", return_value=discovery),
        ):
            return SettingsDialog(
                config or AppConfig(),
                UnavailableClient(),
                autostart=autostart or FakeAutostart(),
            )

    def test_contains_four_configuration_sections(self):
        dialog = self._dialog()
        self.assertEqual(
            [dialog.navigation.item(i).text() for i in range(dialog.navigation.count())],
            ["General", "Arranque y sistema", "Interfaz", "Hardware"],
        )

    def test_save_updates_config_and_autostart(self):
        config = AppConfig()
        config.save = Mock()
        autostart = FakeAutostart()
        dialog = self._dialog(config, autostart)
        dialog.warning_spin.setValue(72)
        dialog.critical_spin.setValue(91)
        dialog.autostart_check.setChecked(True)
        dialog.startup_profile_combo.setCurrentIndex(
            dialog.startup_profile_combo.findData("eco")
        )
        dialog.open_monitor_check.setChecked(True)
        dialog.show_splash_check.setChecked(False)

        dialog._save()

        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(config.temp_warning_c, 72)
        self.assertEqual(config.temp_critical_c, 91)
        self.assertEqual(config.startup_profile, "eco")
        self.assertTrue(config.open_monitor_on_start)
        self.assertFalse(config.show_splash)
        self.assertTrue(autostart.requested)
        config.save.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
