import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest

from fan_widget.config import AppConfig
from fan_widget.nbfc_client import FanStatus, NbfcStatus
from fan_widget.widgets.main_window import FanWidget
from fan_widget.widgets.monitor_panel import _format_percent


class UnavailableClient:
    is_available = False


def fan(index, name, temperature, speed, auto=False):
    return FanStatus(
        index=index,
        name=name,
        temperature_c=temperature,
        current_speed_percent=speed,
        target_speed_percent=speed,
        requested_speed_percent=speed,
        auto_control_enabled=auto,
        critical_mode_enabled=False,
        speed_steps=100,
    )


class MainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_multifan_selector_switches_active_fan(self):
        window = FanWidget(
            AppConfig(minimize_to_tray=False, control_mode="manual"), UnavailableClient()
        )
        try:
            status = NbfcStatus(fans=(fan(0, "CPU", 60, 40), fan(1, "GPU", 70, 65)))
            window._on_status_ready(status)
            self.assertEqual(window.fanSelector.count(), 2)
            self.assertEqual(window.fanSelector.currentIndex(), 0)
            window.fanSelector.setCurrentIndex(1)
            self.assertEqual(window._selected_fan().name, "GPU")
            self.assertEqual(window.slider.value(), 65)
        finally:
            window.shutdown()

    def test_monitor_drawer_expands_and_collapses(self):
        window = FanWidget(
            AppConfig(minimize_to_tray=False, control_mode="manual"), UnavailableClient()
        )
        try:
            window.show()
            start_width = window.width()
            window._toggle_monitor()
            QTest.qWait(450)
            self.assertTrue(window._monitor_expanded)
            self.assertEqual(window.monitorPanel.maximumWidth(), window.monitorPanel.PANEL_WIDTH)
            self.assertGreaterEqual(window.width(), start_width + window.monitorPanel.PANEL_WIDTH)
            window._toggle_monitor()
            QTest.qWait(450)
            self.assertFalse(window._monitor_expanded)
            self.assertEqual(window.monitorPanel.maximumWidth(), 0)
        finally:
            window.shutdown()

    def test_monitor_percentages_use_compact_spanish_format(self):
        self.assertEqual(_format_percent(None), "--")
        self.assertEqual(_format_percent(15.0), "15%")
        self.assertEqual(_format_percent(20.34), "20,3%")

    def test_profile_setup_button_is_available(self):
        window = FanWidget(
            AppConfig(minimize_to_tray=False, control_mode="manual"), UnavailableClient()
        )
        try:
            self.assertEqual(window._profiles_btn.toolTip(), "Abrir configuración")
        finally:
            window.shutdown()


if __name__ == "__main__":
    unittest.main()
