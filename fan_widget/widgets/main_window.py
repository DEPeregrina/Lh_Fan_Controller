"""Ventana principal de la aplicación: panel HUD octogonal."""
from __future__ import annotations

import logging

from PyQt6.QtCore import (
    QEasingCurve,
    QMetaObject,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QSize,
    QThread,
    QThreadPool,
    QTimer,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QIcon, QPainter, QPixmap, QPolygon
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..config import AppConfig
from ..nbfc_client import FanStatus, NbfcClient, NbfcError, NbfcStatus
from ..presets import PRESETS, get_preset
from ..workers import CommandRunnable, MetricsPoller, StatusPoller
from .gauge import GaugeWidget
from .hud_panel import ACCENT_CYAN, HudButton, HudFrame, monospace_font
from .industrial_slider import IndustrialSlider
from .monitor_panel import MonitorPanel
from .settings_dialog import SettingsDialog

logger = logging.getLogger("fan_widget")

_BUTTON_QSS = """
QPushButton {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                      stop:0 #46575e, stop:0.45 #2e3c42, stop:1 #182228);
    color: #d7e5e8;
    border: 1px solid #52656d;
    border-bottom-color: #10181c;
    padding: 7px 4px;
    font-weight: bold;
    letter-spacing: 1px;
}
QPushButton:hover {
    border-color: #69b9be;
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                      stop:0 #52666d, stop:1 #213037);
}
QPushButton:pressed {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                      stop:0 #172126, stop:1 #34464d);
}
QPushButton:disabled {
    color: #64747a;
    border-color: #35434a;
    background-color: #202b30;
}
QPushButton:checked, QPushButton[active="true"] {
    background-color: #344d53;
    border-color: #69cbd1;
    color: #eff8f9;
}
"""

_MAIN_QSS = """
QComboBox {
    color: #d7e5e8;
    background: #202c32;
    border: 1px solid #4f6269;
    border-bottom-color: #10181c;
    padding: 6px 8px;
    selection-background-color: #416168;
}
QComboBox:hover { border-color: #69b9be; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    color: #d7e5e8;
    background: #1b262c;
    border: 1px solid #4f6269;
    selection-background-color: #416168;
}
"""


class FanWidget(HudFrame):
    metrics_enabled_changed = pyqtSignal(bool)
    poll_interval_changed = pyqtSignal(int)

    def __init__(self, config: AppConfig, client: NbfcClient):
        super().__init__()
        self._config = config
        self._client = client
        # Las órdenes al hardware deben conservar estrictamente el orden de envío.
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._last_notified_critical = False
        self._command_pending = False
        self._shutting_down = False
        self._last_status: NbfcStatus | None = None
        self._preset_key = config.control_mode if get_preset(config.control_mode) else None
        self._last_applied_targets: dict[int, int] = {}
        self._tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        self._monitor_expanded = False
        self._monitor_animation: QParallelAnimationGroup | None = None

        self.setWindowTitle("LH Fan Controller")
        self.resize(320, 320)
        if config.always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        self._build_ui()
        self._build_tray()
        self._start_status_poller()
        self._start_metrics_poller()
        if config.open_monitor_on_start:
            QTimer.singleShot(0, self._toggle_monitor)

        if not client.is_available:
            self._on_status_error("nbfc no disponible")
            self._set_controls_enabled(False)

    # ---------- construcción UI ----------

    def _build_ui(self) -> None:
        outer = QVBoxLayout()
        outer.setContentsMargins(34, 26, 34, 30)
        outer.setSpacing(10)

        outer.addLayout(self._build_title_bar())

        self.fanSelector = QComboBox()
        self.fanSelector.setFont(monospace_font(8))
        self.fanSelector.currentIndexChanged.connect(self._on_fan_selected)
        self.fanSelector.hide()
        outer.addWidget(self.fanSelector)

        self.presetSelector = QComboBox()
        self.presetSelector.setFont(monospace_font(8))
        self.presetSelector.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.presetSelector.setMinimumContentsLength(18)
        self.presetSelector.addItem("SELECCIONAR PERFIL", None)
        for preset in PRESETS.values():
            self.presetSelector.addItem(f"{preset.label} · {preset.description}", preset.key)
        if self._preset_key:
            index = self.presetSelector.findData(self._preset_key)
            self.presetSelector.setCurrentIndex(max(0, index))
        self.presetSelector.currentIndexChanged.connect(self._on_preset_selected)
        outer.addWidget(self.presetSelector)

        self.temp_gauge = GaugeWidget(
            minimum=20, maximum=100, unit="°C", title="CPU",
            low_color="#22d3ee", mid_color="#fbbf24", high_color="#f87171",
            low_threshold=max(0.0, min(1.0, (self._config.temp_warning_c - 20) / 80)),
            high_threshold=max(0.0, min(1.0, (self._config.temp_critical_c - 20) / 80)),
        )
        self.fan_gauge = GaugeWidget(
            minimum=0, maximum=100, unit="%", title="FAN",
            low_color="#22d3ee", mid_color="#22d3ee", high_color="#22d3ee",
            low_threshold=1.1, high_threshold=1.1,  # un único color, sin alarma
        )
        gauges = QHBoxLayout()
        gauges.setSpacing(6)
        gauges.addWidget(self.temp_gauge)
        gauges.addWidget(self.fan_gauge)
        outer.addLayout(gauges)

        self.statusLabel = QLabel("INICIANDO…")
        self.statusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.statusLabel.setFont(monospace_font(9))
        self.statusLabel.setStyleSheet("color: #84979e; letter-spacing: 1px;")
        self.statusLabel.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        outer.addWidget(self.statusLabel)

        self.slider = IndustrialSlider()
        self.slider.setRange(0, 100)
        self.slider.setEnabled(False)
        self.slider.sliderReleased.connect(self._on_slider_released)
        outer.addWidget(self.slider)

        self.autoButton = QPushButton("AUTO")
        self.manualButton = QPushButton("MANUAL")
        for btn in (self.autoButton, self.manualButton):
            btn.setFont(monospace_font(9, bold=True))
            btn.setStyleSheet(_BUTTON_QSS)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.autoButton.clicked.connect(self._on_auto_clicked)
        self.manualButton.clicked.connect(self._on_manual_clicked)

        botones = QHBoxLayout()
        botones.setSpacing(8)
        botones.addWidget(self.autoButton)
        botones.addWidget(self.manualButton)
        outer.addLayout(botones)

        self._main_panel = QWidget()
        self._main_panel.setStyleSheet(_MAIN_QSS)
        self._main_panel.setMinimumWidth(320)
        self._main_panel.setLayout(outer)

        self.monitorPanel = MonitorPanel()
        self.monitorPanel.setMinimumWidth(0)
        self.monitorPanel.setMaximumWidth(0)

        root = QHBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._main_panel)
        root.addWidget(self.monitorPanel)
        self.setLayout(root)

    def _build_title_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(6)

        title = QLabel("LH FAN CONTROLLER")
        title.setFont(monospace_font(9, bold=True))
        title.setStyleSheet(f"color: {ACCENT_CYAN.name()}; letter-spacing: 1px;")
        # deja pasar el clic al panel para poder arrastrar la ventana desde el título
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        bar.addWidget(title)
        bar.addStretch(1)

        self._monitor_btn = HudButton("▸")
        self._monitor_btn.setToolTip("Abrir monitor del sistema")
        self._monitor_btn.clicked.connect(self._toggle_monitor)
        self._profiles_btn = HudButton("⚙")
        self._profiles_btn.setToolTip("Abrir configuración")
        self._profiles_btn.clicked.connect(self._open_settings)
        self._min_btn = HudButton("–")
        self._min_btn.clicked.connect(self._toggle_visibility)
        self._close_btn = HudButton("×", danger=True)
        self._close_btn.clicked.connect(self.close)
        bar.addWidget(self._monitor_btn)
        bar.addWidget(self._profiles_btn)
        bar.addWidget(self._min_btn)
        bar.addWidget(self._close_btn)
        return bar

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self._make_tray_icon("#22d3ee"))
        self.tray.setToolTip("Fan Widget")
        self.tray.activated.connect(self._on_tray_activated)

        menu = QMenu()
        show_action = QAction("Mostrar / Ocultar", self)
        show_action.triggered.connect(self._toggle_visibility)
        auto_action = QAction("Modo AUTO", self)
        auto_action.triggered.connect(self._on_auto_clicked)
        quit_action = QAction("Salir", self)
        quit_action.triggered.connect(self._quit)

        menu.addAction(show_action)
        menu.addAction(auto_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        if self._tray_available:
            self.tray.show()
        else:
            logger.warning("La bandeja del sistema no está disponible")

    @property
    def tray_available(self) -> bool:
        return self._tray_available

    @staticmethod
    def _make_tray_icon(hex_color: str) -> QIcon:
        """Icono de bandeja en forma de rombo, coherente con la identidad del panel."""
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(hex_color))
        painter.setPen(Qt.PenStyle.NoPen)
        cx, cy, r = 16, 16, 13
        diamond = QPolygon([
            QPoint(cx, cy - r),
            QPoint(cx + r, cy),
            QPoint(cx, cy + r),
            QPoint(cx - r, cy),
        ])
        painter.drawPolygon(diamond)
        painter.end()
        return QIcon(pixmap)

    # ---------- sondeo de estado ----------

    def _start_status_poller(self) -> None:
        self._poll_thread = QThread(self)
        self._poller = StatusPoller(self._client, self._config.poll_interval_ms)
        self._poller.moveToThread(self._poll_thread)

        self._poll_thread.started.connect(self._poller.start)
        self._poller.status_ready.connect(self._on_status_ready)
        self._poller.status_error.connect(self._on_status_error)
        self._poller.confirmation_ready.connect(self._on_command_confirmed)
        self._poller.confirmation_error.connect(self._on_command_confirmation_failed)
        self.poll_interval_changed.connect(self._poller.set_interval)

        self._poll_thread.start()

    def _start_metrics_poller(self) -> None:
        self._metrics_thread = QThread(self)
        self._metrics_poller = MetricsPoller(interval_ms=1000)
        self._metrics_poller.moveToThread(self._metrics_thread)
        self._metrics_thread.started.connect(self._metrics_poller.start)
        self.metrics_enabled_changed.connect(self._metrics_poller.set_enabled)
        self._metrics_poller.metrics_ready.connect(self.monitorPanel.update_metrics)
        self._metrics_thread.start()

    def _on_status_ready(self, status: NbfcStatus) -> None:
        self._last_status = status
        self._sync_fan_selector(status)
        fan = self._selected_fan(status)
        if fan is None:
            self._on_status_error("NBFC no devolvió ventiladores")
            return
        self.temp_gauge.set_value(fan.temperature_c)
        self.fan_gauge.set_value(fan.current_speed_percent)

        if (
            not self._command_pending
            and fan.current_speed_percent is not None
            and not self.slider.isSliderDown()
        ):
            self.slider.blockSignals(True)
            self.slider.setValue(fan.current_speed_percent)
            self.slider.blockSignals(False)

        # Un sondeo que empezó antes que la orden no debe reactivar prematuramente
        # los controles. Tras terminar la orden se solicita un sondeo nuevo.
        if not self._command_pending:
            preset = get_preset(self._preset_key)
            if preset is not None:
                self._apply_preset(status)
                if not self._command_pending:
                    self._apply_preset_ui(fan)
            else:
                self._apply_control_state(fan, status.read_only)

        self._update_tray_state(status)

    def _on_status_error(self, message: str) -> None:
        self._last_applied_targets.clear()
        self.statusLabel.setText(f"⚠ {message.upper()}")
        self.temp_gauge.set_value(None)
        self.fan_gauge.set_value(None)
        self.tray.setIcon(self._make_tray_icon("#5b7280"))
        self._set_controls_enabled(False)

    def _sync_fan_selector(self, status: NbfcStatus) -> None:
        names = [f"{fan.index + 1} · {fan.name}" for fan in status.fans]
        current_names = [self.fanSelector.itemText(i) for i in range(self.fanSelector.count())]
        if names != current_names:
            selected = max(0, min(self.fanSelector.currentIndex(), max(0, len(names) - 1)))
            self.fanSelector.blockSignals(True)
            self.fanSelector.clear()
            self.fanSelector.addItems(names)
            self.fanSelector.setCurrentIndex(selected)
            self.fanSelector.blockSignals(False)
        self.fanSelector.setVisible(len(names) > 1)

    def _selected_fan(self, status: NbfcStatus | None = None) -> FanStatus | None:
        current = status or self._last_status
        if current is None or not current.fans:
            return None
        index = max(0, self.fanSelector.currentIndex())
        return current.fans[min(index, len(current.fans) - 1)]

    def _on_fan_selected(self) -> None:
        if self._last_status is not None and not self._command_pending:
            self._on_status_ready(self._last_status)

    def _on_preset_selected(self, index: int) -> None:
        key = self.presetSelector.itemData(index)
        preset = get_preset(key)
        if preset is None:
            return
        self._preset_key = preset.key
        self._config.control_mode = preset.key
        self._config.save_control_mode()
        self._last_applied_targets.clear()
        if self._last_status is not None and not self._command_pending:
            self._apply_preset(self._last_status)

    def _deactivate_preset(self, mode: str) -> None:
        self._preset_key = None
        self._last_applied_targets.clear()
        self._config.control_mode = mode
        self._config.save_control_mode()
        self.presetSelector.blockSignals(True)
        self.presetSelector.setCurrentIndex(0)
        self.presetSelector.blockSignals(False)

    def _apply_preset(self, status: NbfcStatus) -> None:
        preset = get_preset(self._preset_key)
        if preset is None or status.read_only or self._command_pending:
            return
        targets: dict[int, int] = {}
        for fan in status.fans:
            if fan.temperature_c is None:
                continue
            if fan.critical_mode_enabled or fan.temperature_c >= self._config.temp_critical_c:
                targets[fan.index] = 100
            else:
                targets[fan.index] = preset.speed_for_temperature(fan.temperature_c)
        if not targets:
            return
        fans_by_index = {fan.index: fan for fan in status.fans}
        confirmed = all(
            index in fans_by_index
            and fans_by_index[index].auto_control_enabled is False
            and (
                fans_by_index[index].requested_speed_percent
                if fans_by_index[index].requested_speed_percent is not None
                else fans_by_index[index].target_speed_percent
            ) == speed
            for index, speed in targets.items()
        )
        if targets == self._last_applied_targets and confirmed:
            return
        self._last_applied_targets = targets
        self._run_command(self._client.set_speeds, targets)

    def _apply_preset_ui(self, fan: FanStatus) -> None:
        preset = get_preset(self._preset_key)
        if preset is None:
            return
        if self._last_status is not None and self._last_status.read_only:
            self._set_controls_enabled(False)
            self.statusLabel.setText("SOLO LECTURA")
            return
        if fan.critical_mode_enabled:
            self.slider.setEnabled(False)
            self.autoButton.setEnabled(True)
            self.manualButton.setEnabled(False)
            self.statusLabel.setText("MODO CRÍTICO · 100%")
            return
        target = self._last_applied_targets.get(fan.index)
        self.slider.setEnabled(False)
        self.autoButton.setEnabled(True)
        self.manualButton.setEnabled(True)
        suffix = f" · {target}%" if target is not None else ""
        self.statusLabel.setText(f"PERFIL {preset.label}{suffix}")

    def _apply_control_state(self, fan: FanStatus, read_only: bool | None = None) -> None:
        if read_only:
            self._set_controls_enabled(False)
            self.statusLabel.setText("SOLO LECTURA")
            return
        if fan.critical_mode_enabled:
            self.slider.setEnabled(False)
            self.autoButton.setEnabled(True)
            self.manualButton.setEnabled(False)
            self.statusLabel.setText("MODO CRÍTICO · 100%")
            return
        automatico = fan.auto_control_enabled
        if automatico is None:
            self.slider.setEnabled(False)
            self.autoButton.setEnabled(True)
            self.manualButton.setEnabled(True)
            self.statusLabel.setText("ESTADO PARCIAL")
            return
        self.slider.setEnabled(not automatico)
        self.autoButton.setEnabled(not automatico)
        self.manualButton.setEnabled(automatico)
        self.statusLabel.setText("MODO AUTOMÁTICO" if automatico else "MODO MANUAL")

    def _update_tray_state(self, status: NbfcStatus) -> None:
        temperatures = [fan.temperature_c for fan in status.fans if fan.temperature_c is not None]
        if not temperatures:
            return
        maximum_temp = max(temperatures)
        any_critical = any(fan.critical_mode_enabled is True for fan in status.fans)
        if any_critical or maximum_temp >= self._config.temp_critical_c:
            color = "#f87171"
        elif maximum_temp >= self._config.temp_warning_c:
            color = "#fbbf24"
        else:
            color = "#22d3ee"
        self.tray.setIcon(self._make_tray_icon(color))
        fan_text = " / ".join(
            "--" if fan.current_speed_percent is None else f"{fan.current_speed_percent}%"
            for fan in status.fans
        )
        self.tray.setToolTip(f"MAX {maximum_temp:.0f}°C · FAN {fan_text}")

        is_critical = any_critical or maximum_temp >= self._config.temp_critical_c
        if is_critical and not self._last_notified_critical and self._config.notify_on_critical:
            self.tray.showMessage(
                "Temperatura crítica",
                f"Temperatura máxima: {maximum_temp:.0f}°C",
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )
        self._last_notified_critical = is_critical

    # ---------- comandos ----------

    def _run_command(self, action, *args) -> None:
        if self._shutting_down or self._command_pending or not self._client.is_available:
            return
        runnable = CommandRunnable(action, *args)
        runnable.signals.finished.connect(self._on_command_finished)
        runnable.signals.failed.connect(self._on_command_failed)
        self._command_pending = True
        self._set_controls_enabled(False)
        self.statusLabel.setText("APLICANDO…")
        self._thread_pool.start(runnable)

    def _on_command_finished(self) -> None:
        # Mantiene los controles bloqueados hasta confirmar el estado posterior.
        self.statusLabel.setText("VERIFICANDO…")
        QMetaObject.invokeMethod(
            self._poller,
            "confirm_command",
            Qt.ConnectionType.QueuedConnection,
        )

    def _on_command_confirmed(self, status: NbfcStatus) -> None:
        self._command_pending = False
        self._on_status_ready(status)

    def _on_command_confirmation_failed(self, message: str) -> None:
        self._command_pending = False
        self._on_status_error(f"no se pudo verificar el comando: {message}")

    def _on_command_failed(self, message: str) -> None:
        self._command_pending = False
        self._last_applied_targets.clear()
        fan = self._selected_fan()
        if fan is not None and self._last_status is not None:
            self._apply_control_state(fan, self._last_status.read_only)
        else:
            self._set_controls_enabled(False)
        logger.error("Comando fallido: %s", message)
        QMessageBox.warning(self, "Error nbfc", message)

    def _on_manual_clicked(self) -> None:
        self._deactivate_preset("manual")
        self._set_requested_manual_speed()

    def _on_slider_released(self) -> None:
        self._set_requested_manual_speed()

    def _set_requested_manual_speed(self) -> None:
        fan = self._selected_fan()
        if (
            fan is not None
            and (
                fan.critical_mode_enabled is True
                or (
                    fan.temperature_c is not None
                    and fan.temperature_c >= self._config.temp_critical_c
                )
            )
            and self.slider.value() < 100
        ):
            QMessageBox.warning(
                self,
                "Protección térmica",
                "La CPU está en temperatura crítica. Usa 100% o vuelve al modo AUTO.",
            )
            return
        fan_index = fan.index if fan is not None else None
        self._run_command(self._client.set_speed, self.slider.value(), fan_index)

    def _on_auto_clicked(self) -> None:
        self._deactivate_preset("nbfc")
        fan_count = len(self._last_status.fans) if self._last_status is not None else 1
        self._run_command(self._client.set_auto_all, fan_count)

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.slider.setEnabled(enabled)
        self.autoButton.setEnabled(enabled)
        self.manualButton.setEnabled(enabled)

    # ---------- bandeja / ventana ----------

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._config, self._client, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._apply_runtime_settings()

    def _apply_runtime_settings(self) -> None:
        self.poll_interval_changed.emit(self._config.poll_interval_ms)
        self.temp_gauge.set_thresholds(
            max(0.0, min(1.0, (self._config.temp_warning_c - 20) / 80)),
            max(0.0, min(1.0, (self._config.temp_critical_c - 20) / 80)),
        )
        currently_on_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if currently_on_top != self._config.always_on_top:
            was_visible = self.isVisible()
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._config.always_on_top)
            if was_visible:
                self.show()
        app = QApplication.instance()
        if app is not None:
            keep_in_tray = self._config.minimize_to_tray and self._tray_available
            app.setQuitOnLastWindowClosed(not keep_in_tray)

    def _toggle_monitor(self) -> None:
        if self._monitor_animation is not None and self._monitor_animation.state():
            return
        expanding = not self._monitor_expanded
        start_panel_width = self.monitorPanel.maximumWidth()
        end_panel_width = MonitorPanel.PANEL_WIDTH if expanding else 0
        width_delta = end_panel_width - start_panel_width

        panel_animation = QPropertyAnimation(self.monitorPanel, b"maximumWidth", self)
        panel_animation.setStartValue(start_panel_width)
        panel_animation.setEndValue(end_panel_width)
        panel_animation.setDuration(260)
        panel_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)

        size_animation = QPropertyAnimation(self, b"size", self)
        size_animation.setStartValue(self.size())
        size_animation.setEndValue(QSize(max(320, self.width() + width_delta), self.height()))
        size_animation.setDuration(260)
        size_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(panel_animation)
        group.addAnimation(size_animation)
        group.finished.connect(self._on_monitor_animation_finished)
        self._monitor_animation = group
        self._monitor_expanded = expanding
        self._monitor_btn.set_glyph("◂" if expanding else "▸")
        self._monitor_btn.setToolTip(
            "Cerrar monitor del sistema" if expanding else "Abrir monitor del sistema"
        )
        self.metrics_enabled_changed.emit(expanding)
        group.start()

    def _on_monitor_animation_finished(self) -> None:
        self._monitor_animation = None

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_visibility()

    def _toggle_visibility(self) -> None:
        self.setVisible(not self.isVisible())
        if self.isVisible():
            self.raise_()
            self.activateWindow()

    def _quit(self) -> None:
        self.shutdown()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._config.minimize_to_tray and self._tray_available and self.tray.isVisible():
            event.ignore()
            self.hide()
            return
        self.shutdown()
        event.accept()

    def shutdown(self) -> None:
        """Detiene trabajadores una sola vez, incluso al salir desde la bandeja."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self.tray.hide()
        if self._poll_thread.isRunning():
            QMetaObject.invokeMethod(
                self._poller,
                "stop",
                Qt.ConnectionType.BlockingQueuedConnection,
            )
            self._poller.deleteLater()
        self._poll_thread.quit()
        if not self._poll_thread.wait(4000):
            logger.warning("El hilo de sondeo no terminó dentro del tiempo esperado")
        if self._metrics_thread.isRunning():
            QMetaObject.invokeMethod(
                self._metrics_poller,
                "stop",
                Qt.ConnectionType.BlockingQueuedConnection,
            )
            self._metrics_poller.deleteLater()
        self._metrics_thread.quit()
        if not self._metrics_thread.wait(2000):
            logger.warning("El hilo de monitorización no terminó dentro del tiempo esperado")
        if not self._thread_pool.waitForDone(4000):
            logger.warning("Quedaron comandos nbfc pendientes durante el cierre")
        if get_preset(self._preset_key) is not None and self._last_status is not None:
            try:
                self._client.set_auto_all(len(self._last_status.fans))
            except NbfcError as exc:
                logger.warning("No se pudo devolver NBFC a AUTO durante el cierre: %s", exc)
