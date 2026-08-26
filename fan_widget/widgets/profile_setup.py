"""Asistente visual de primera selección de perfil NBFC."""
from __future__ import annotations

import time

from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import AppConfig
from ..nbfc_client import NbfcClient, NbfcError, NbfcStatus
from ..profile_selection import (
    ProfileActivator,
    ProfileCandidate,
    ProfileDiscovery,
    ProfileSelectionError,
    discover_profiles,
)
from .hud_panel import monospace_font


_DIALOG_QSS = """
QDialog { background: #1a2429; color: #d8e4e7; }
QLabel { color: #d8e4e7; }
QLabel#heading { color: #75cbd1; letter-spacing: 2px; }
QLabel#muted { color: #8a9da4; }
QComboBox {
    color: #d8e4e7; background: #202d33; border: 1px solid #60757d;
    padding: 8px; min-height: 22px;
}
QPushButton {
    color: #d8e4e7; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
    stop:0 #46575e, stop:1 #202c32); border: 1px solid #667b82;
    padding: 8px 12px; font-weight: bold;
}
QPushButton:hover { background: #3b5057; border-color: #75cbd1; }
QPushButton:disabled { color: #465762; border-color: #26343c; }
"""


class ProfileSetupDialog(QDialog):
    def __init__(
        self,
        config: AppConfig,
        client: NbfcClient,
        parent: QWidget | None = None,
        *,
        discovery: ProfileDiscovery | None = None,
        activator: ProfileActivator | None = None,
    ):
        super().__init__(parent)
        self._config = config
        self._client = client
        self._activator = activator or ProfileActivator(config.nbfc_path_override)
        self._discovery = discovery or discover_profiles(config.nbfc_path_override)
        self.setWindowTitle("Perfiles NBFC · LH Fan Controller")
        self.setModal(True)
        self.setMinimumWidth(540)
        self.setStyleSheet(_DIALOG_QSS)
        self._build_ui()
        self._populate()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        heading = QLabel("CONFIGURACIÓN DEL PORTÁTIL")
        heading.setObjectName("heading")
        heading.setFont(monospace_font(12, bold=True))
        layout.addWidget(heading)

        intro = QLabel(
            "LH Fan Controller utiliza perfiles de hardware de NBFC-Linux. "
            "Selecciona el recomendado para tu modelo; nunca se aplicará un perfil genérico."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.system_label = QLabel()
        self.system_label.setObjectName("muted")
        self.system_label.setWordWrap(True)
        layout.addWidget(self.system_label)

        self.profile_combo = QComboBox()
        self.profile_combo.setFont(monospace_font(9))
        self.profile_combo.currentIndexChanged.connect(self._on_selection_changed)
        layout.addWidget(self.profile_combo)

        self.detail_label = QLabel()
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)

        self.warning_label = QLabel()
        self.warning_label.setObjectName("muted")
        self.warning_label.setWordWrap(True)
        layout.addWidget(self.warning_label)

        buttons = QHBoxLayout()
        self.cancel_button = QPushButton("AHORA NO")
        self.cancel_button.clicked.connect(self.reject)
        self.refresh_button = QPushButton("DETECTAR DE NUEVO")
        self.refresh_button.clicked.connect(self._refresh)
        self.action_button = QPushButton("CONTINUAR")
        self.action_button.clicked.connect(self._use_selected_profile)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.action_button)
        layout.addLayout(buttons)

    def _populate(self) -> None:
        self.system_label.setText(
            f"EQUIPO DETECTADO · {self._discovery.vendor} {self._discovery.model}"
        )
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for candidate in self._discovery.candidates:
            prefix = "ACTUAL · " if candidate.is_current else ""
            self.profile_combo.addItem(f"{prefix}{candidate.name}", candidate)
        self.profile_combo.blockSignals(False)
        self.warning_label.setText(self._discovery.warning or "")
        self.action_button.setEnabled(bool(self._discovery.candidates))
        self._on_selection_changed()

    def _refresh(self) -> None:
        self._discovery = discover_profiles(self._config.nbfc_path_override)
        self._populate()

    def _selected_candidate(self) -> ProfileCandidate | None:
        candidate = self.profile_combo.currentData()
        return candidate if isinstance(candidate, ProfileCandidate) else None

    def _on_selection_changed(self) -> None:
        candidate = self._selected_candidate()
        if candidate is None:
            self.detail_label.setText("No hay perfiles seguros disponibles para seleccionar.")
            self.action_button.setText("CONTINUAR")
            return
        if candidate.is_current:
            detail = f"{candidate.reason} · no realizará cambios"
        else:
            match = "ALTA" if candidate.confidence >= 90 else "MEDIA"
            detail = f"{candidate.reason} · coincidencia {match}"
        self.detail_label.setText(detail)
        self.action_button.setText(
            "CONTINUAR CON EL ACTUAL" if candidate.is_current else "PROBAR Y ACTIVAR"
        )

    def _use_selected_profile(self) -> None:
        candidate = self._selected_candidate()
        if candidate is None:
            return
        if candidate.is_current:
            self._complete(candidate)
            return

        answer = QMessageBox.question(
            self,
            "Probar perfil NBFC",
            "El sistema solicitará autorización para configurar NBFC y reiniciarlo "
            "temporalmente en modo de solo lectura. LH Fan Controller no recibe ni guarda "
            "tu contraseña.\n\n¿Quieres continuar?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._set_busy(True, "SOLICITANDO AUTORIZACIÓN…")
        try:
            self._activator.configure_read_only(
                candidate.identifier, self._current_profile_identifier()
            )
            status = self._wait_for_status()
        except (ProfileSelectionError, NbfcError) as exc:
            self._set_busy(False)
            QMessageBox.warning(self, "No se pudo probar el perfil", str(exc))
            return

        self._set_busy(False)
        if not self._confirm_readings(status):
            QMessageBox.information(
                self,
                "Modo seguro activo",
                "NBFC permanecerá en modo de solo lectura. Puedes elegir otro perfil sin riesgo de escritura.",
            )
            return

        self._set_busy(True, "ACTIVANDO PERFIL…")
        try:
            self._activator.enable_write_mode()
        except ProfileSelectionError as exc:
            self._set_busy(False)
            QMessageBox.warning(self, "No se pudo activar el perfil", str(exc))
            return
        self._set_busy(False)
        self._complete(candidate)

    def _wait_for_status(self) -> NbfcStatus:
        last_error: NbfcError | None = None
        for _ in range(8):
            try:
                status = self._client.get_status()
                if status.is_valid:
                    return status
            except NbfcError as exc:
                last_error = exc
            time.sleep(0.25)
        if last_error is not None:
            raise last_error
        raise ProfileSelectionError("NBFC no devolvió sensores válidos para este perfil")

    def _current_profile_identifier(self) -> str | None:
        current = next(
            (candidate for candidate in self._discovery.candidates if candidate.is_current), None
        )
        return current.identifier if current is not None else None

    def _confirm_readings(self, status: NbfcStatus) -> bool:
        temperatures = [fan.temperature_c for fan in status.fans if fan.temperature_c is not None]
        temperature = f"{max(temperatures):.0f} °C" if temperatures else "no disponible"
        answer = QMessageBox.question(
            self,
            "Comprobación en solo lectura",
            f"Ventiladores detectados: {len(status.fans)}\n"
            f"Temperatura detectada: {temperature}\n\n"
            "¿Estos datos parecen coherentes con tu equipo? Solo entonces se habilitará la escritura.",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _set_busy(self, busy: bool, message: str | None = None) -> None:
        self.profile_combo.setEnabled(not busy)
        self.refresh_button.setEnabled(not busy)
        self.cancel_button.setEnabled(not busy)
        self.action_button.setEnabled(not busy)
        if message:
            self.detail_label.setText(message)
        QApplication.processEvents()

    def _complete(self, candidate: ProfileCandidate) -> None:
        self._config.first_run_completed = True
        self._config.selected_profile = candidate.identifier
        self._config.save_profile_setup()
        self.accept()
