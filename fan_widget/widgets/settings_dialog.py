"""Menú de configuración de usuario de LH Fan Controller."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..autostart import AutostartError, AutostartManager
from ..config import AppConfig
from ..nbfc_client import NbfcClient
from ..profile_selection import discover_profiles
from ..profile_tools import SystemFingerprint
from .hud_panel import monospace_font
from .profile_setup import ProfileSetupDialog


_SETTINGS_QSS = """
QDialog { background: #1a2429; color: #d8e4e7; }
QLabel { color: #d8e4e7; }
QLabel#heading { color: #75cbd1; letter-spacing: 2px; }
QLabel#muted { color: #8a9da4; }
QListWidget {
    color: #b8c8cd; background: #151e23; border: 1px solid #52676f;
    outline: none; padding: 4px;
}
QListWidget::item { padding: 11px 10px; border-left: 2px solid transparent; }
QListWidget::item:selected {
    color: #edf5f6; background: #34464d; border-left: 2px solid #75cbd1;
}
QGroupBox {
    color: #75cbd1; border: 1px solid #52676f; margin-top: 12px;
    padding: 14px 10px 10px 10px; font-weight: bold;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QCheckBox { color: #cbd9dc; spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; }
QCheckBox::indicator:unchecked { border: 1px solid #61777f; background: #172126; }
QCheckBox::indicator:checked { border: 1px solid #8bd8dc; background: #69cbd1; }
QComboBox, QSpinBox {
    color: #d8e4e7; background: #202d33; border: 1px solid #60757d;
    padding: 6px; min-height: 20px;
}
QPushButton {
    color: #d8e4e7; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
    stop:0 #46575e, stop:1 #202c32); border: 1px solid #667b82;
    padding: 8px 12px; font-weight: bold;
}
QPushButton:hover { background: #3b5057; border-color: #75cbd1; }
QPushButton:disabled { color: #465762; border-color: #26343c; }
"""


class SettingsDialog(QDialog):
    def __init__(
        self,
        config: AppConfig,
        client: NbfcClient,
        parent: QWidget | None = None,
        *,
        autostart: AutostartManager | None = None,
    ):
        super().__init__(parent)
        self._config = config
        self._client = client
        self._autostart = autostart or AutostartManager()
        self.setWindowTitle("Configuración · LH Fan Controller")
        self.setModal(True)
        self.resize(700, 470)
        self.setMinimumSize(660, 440)
        self.setStyleSheet(_SETTINGS_QSS)
        self._build_ui()
        self._load_values(config)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 20)
        root.setSpacing(12)

        header = QHBoxLayout()
        heading = QLabel("CONFIGURACIÓN LHFC")
        heading.setObjectName("heading")
        heading.setFont(monospace_font(12, bold=True))
        version = QLabel(f"v{__version__}")
        version.setObjectName("muted")
        version.setFont(monospace_font(9))
        header.addWidget(heading)
        header.addStretch(1)
        header.addWidget(version)
        root.addLayout(header)

        content = QHBoxLayout()
        content.setSpacing(12)
        self.navigation = QListWidget()
        self.navigation.setFixedWidth(170)
        self.navigation.setFont(monospace_font(9))
        self.navigation.addItems(["General", "Arranque y sistema", "Interfaz", "Hardware"])
        self.navigation.currentRowChanged.connect(self._select_page)
        content.addWidget(self.navigation)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_general_page())
        self.pages.addWidget(self._build_startup_page())
        self.pages.addWidget(self._build_interface_page())
        self.pages.addWidget(self._build_hardware_page())
        content.addWidget(self.pages, 1)
        root.addLayout(content, 1)

        footer = QHBoxLayout()
        reset = QPushButton("RESTAURAR VALORES")
        reset.clicked.connect(self._restore_defaults)
        cancel = QPushButton("CANCELAR")
        cancel.clicked.connect(self.reject)
        save = QPushButton("GUARDAR")
        save.clicked.connect(self._save)
        footer.addWidget(reset)
        footer.addStretch(1)
        footer.addWidget(cancel)
        footer.addWidget(save)
        root.addLayout(footer)

        self.navigation.setCurrentRow(0)

    def _build_general_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 0, 0, 0)

        safety = QGroupBox("PROTECCIÓN TÉRMICA")
        form = QFormLayout(safety)
        form.setSpacing(10)
        self.warning_spin = QSpinBox()
        self.warning_spin.setRange(40, 100)
        self.warning_spin.setSuffix(" °C")
        self.critical_spin = QSpinBox()
        self.critical_spin.setRange(50, 110)
        self.critical_spin.setSuffix(" °C")
        form.addRow("Aviso de temperatura", self.warning_spin)
        form.addRow("Límite crítico", self.critical_spin)
        self.notify_check = QCheckBox("Mostrar notificación al alcanzar temperatura crítica")
        form.addRow(self.notify_check)
        layout.addWidget(safety)

        updates = QGroupBox("ACTUALIZACIÓN")
        updates_form = QFormLayout(updates)
        self.poll_combo = QComboBox()
        for label, interval in (("0,5 segundos", 500), ("1 segundo", 1000), ("2 segundos", 2000), ("5 segundos", 5000)):
            self.poll_combo.addItem(label, interval)
        updates_form.addRow("Frecuencia de lectura", self.poll_combo)
        layout.addWidget(updates)
        layout.addStretch(1)
        return page

    def _build_startup_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 0, 0, 0)

        startup = QGroupBox("ARRANQUE AUTOMÁTICO")
        startup_layout = QVBoxLayout(startup)
        self.autostart_check = QCheckBox("Iniciar LH Fan Controller con el sistema")
        self.start_minimized_check = QCheckBox("Iniciar minimizado en la bandeja del sistema")
        startup_layout.addWidget(self.autostart_check)
        startup_layout.addWidget(self.start_minimized_check)
        layout.addWidget(startup)

        behavior = QGroupBox("COMPORTAMIENTO AL INICIAR")
        behavior_form = QFormLayout(behavior)
        self.startup_profile_combo = QComboBox()
        for label, key in (
            ("Recordar último modo", "last"),
            ("Control automático NBFC", "nbfc"),
            ("Eco", "eco"),
            ("Normal", "normal"),
            ("Rendimiento", "performance"),
        ):
            self.startup_profile_combo.addItem(label, key)
        behavior_form.addRow("Perfil de inicio", self.startup_profile_combo)
        self.minimize_to_tray_check = QCheckBox("Cerrar la ventana minimiza a la bandeja")
        behavior_form.addRow(self.minimize_to_tray_check)
        layout.addWidget(behavior)
        layout.addStretch(1)
        return page

    def _build_interface_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 0, 0, 0)

        window = QGroupBox("VENTANA")
        window_layout = QVBoxLayout(window)
        self.always_on_top_check = QCheckBox("Mantener la ventana siempre visible")
        self.open_monitor_check = QCheckBox("Abrir el monitor CPU, RAM y GPU al iniciar")
        self.show_splash_check = QCheckBox("Mostrar la pantalla de inicio al abrir el programa")
        window_layout.addWidget(self.always_on_top_check)
        window_layout.addWidget(self.open_monitor_check)
        window_layout.addWidget(self.show_splash_check)
        layout.addWidget(window)

        note = QLabel("Los cambios visuales se aplican al guardar. El monitor solo recoge métricas mientras está abierto.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_hardware_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 0, 0, 0)

        hardware = QGroupBox("EQUIPO DETECTADO")
        hardware_layout = QVBoxLayout(hardware)
        self.hardware_model_label = QLabel()
        self.hardware_model_label.setWordWrap(True)
        self.nbfc_status_label = QLabel()
        self.nbfc_status_label.setObjectName("muted")
        self.nbfc_status_label.setWordWrap(True)
        hardware_layout.addWidget(self.hardware_model_label)
        hardware_layout.addWidget(self.nbfc_status_label)
        layout.addWidget(hardware)

        profile = QGroupBox("PERFIL DE HARDWARE NBFC")
        profile_layout = QVBoxLayout(profile)
        self.profile_label = QLabel()
        self.profile_label.setWordWrap(True)
        change_profile = QPushButton("DETECTAR O CAMBIAR PERFIL NBFC")
        change_profile.clicked.connect(self._open_profile_setup)
        profile_layout.addWidget(self.profile_label)
        profile_layout.addWidget(change_profile)
        layout.addWidget(profile)
        layout.addStretch(1)
        self._refresh_hardware()
        return page

    def _load_values(self, config: AppConfig) -> None:
        self.warning_spin.setValue(round(config.temp_warning_c))
        self.critical_spin.setValue(round(config.temp_critical_c))
        self.notify_check.setChecked(config.notify_on_critical)
        index = self.poll_combo.findData(config.poll_interval_ms)
        if index < 0:
            self.poll_combo.addItem(f"{config.poll_interval_ms} ms", config.poll_interval_ms)
            index = self.poll_combo.count() - 1
        self.poll_combo.setCurrentIndex(index)
        self.autostart_check.setChecked(self._autostart.is_enabled)
        self.start_minimized_check.setChecked(config.start_minimized)
        self.minimize_to_tray_check.setChecked(config.minimize_to_tray)
        self.always_on_top_check.setChecked(config.always_on_top)
        self.open_monitor_check.setChecked(config.open_monitor_on_start)
        self.show_splash_check.setChecked(config.show_splash)
        startup_index = self.startup_profile_combo.findData(config.startup_profile)
        self.startup_profile_combo.setCurrentIndex(max(0, startup_index))

    def _select_page(self, row: int) -> None:
        if 0 <= row < self.pages.count():
            self.pages.setCurrentIndex(row)

    def _restore_defaults(self) -> None:
        self._load_values(AppConfig())
        self.autostart_check.setChecked(False)

    def _save(self) -> None:
        warning = self.warning_spin.value()
        critical = self.critical_spin.value()
        if critical <= warning:
            QMessageBox.warning(
                self,
                "Temperaturas inválidas",
                "El límite crítico debe ser mayor que la temperatura de aviso.",
            )
            return
        try:
            self._autostart.set_enabled(self.autostart_check.isChecked())
        except AutostartError as exc:
            QMessageBox.warning(self, "Inicio automático", str(exc))
            return

        self._config.temp_warning_c = float(warning)
        self._config.temp_critical_c = float(critical)
        self._config.notify_on_critical = self.notify_check.isChecked()
        self._config.poll_interval_ms = int(self.poll_combo.currentData())
        self._config.autostart_enabled = self.autostart_check.isChecked()
        self._config.start_minimized = self.start_minimized_check.isChecked()
        self._config.minimize_to_tray = self.minimize_to_tray_check.isChecked()
        self._config.startup_profile = str(self.startup_profile_combo.currentData())
        self._config.always_on_top = self.always_on_top_check.isChecked()
        self._config.open_monitor_on_start = self.open_monitor_check.isChecked()
        self._config.show_splash = self.show_splash_check.isChecked()
        self._config.save()
        self.accept()

    def _refresh_hardware(self) -> None:
        fingerprint = SystemFingerprint.detect()
        self.hardware_model_label.setText(f"{fingerprint.vendor} · {fingerprint.model}")
        self.nbfc_status_label.setText(
            "NBFC-Linux disponible" if self._client.is_available else "NBFC-Linux no detectado"
        )
        discovery = discover_profiles(self._config.nbfc_path_override, fingerprint=fingerprint)
        current = next((item for item in discovery.candidates if item.is_current), None)
        selected = current.name if current else (self._config.selected_profile or "Sin perfil activo detectado")
        self.profile_label.setText(selected)

    def _open_profile_setup(self) -> None:
        dialog = ProfileSetupDialog(self._config, self._client, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_hardware()
