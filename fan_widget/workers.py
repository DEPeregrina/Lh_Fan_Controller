"""Trabajadores en segundo plano.

Dos estrategias distintas y deliberadas:
- StatusPoller: vive en un único QThread de larga duración y hace polling
  con su propio QTimer interno (evita crear/destruir hilos cada segundo).
- CommandRunnable: usa QThreadPool para operaciones puntuales de escritura
  (set speed / set auto), que son poco frecuentes y no necesitan un hilo
  dedicado.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, QRunnable, QTimer, pyqtSignal, pyqtSlot

from .nbfc_client import NbfcClient, NbfcError, NbfcStatus
from .system_metrics import SystemMetricsReader

logger = logging.getLogger("fan_widget")


class StatusPoller(QObject):
    """Consulta nbfc a intervalos regulares. Debe moverse a un QThread antes de start()."""

    status_ready = pyqtSignal(object)  # NbfcStatus
    status_error = pyqtSignal(str)
    confirmation_ready = pyqtSignal(object)  # NbfcStatus posterior a una orden
    confirmation_error = pyqtSignal(str)

    def __init__(self, client: NbfcClient, interval_ms: int):
        super().__init__()
        self._client = client
        self._interval_ms = interval_ms
        self._timer: QTimer | None = None
        self._busy = False

    @pyqtSlot()
    def start(self) -> None:
        """Conectar a QThread.started para que el QTimer viva en el hilo correcto."""
        self._timer = QTimer()
        self._timer.setInterval(self._interval_ms)
        self._timer.timeout.connect(self._poll_once)
        self._timer.start()
        self._poll_once()

    @pyqtSlot()
    def _poll_once(self) -> None:
        if self._busy or not self._client.is_available:
            return
        self._busy = True
        try:
            status: NbfcStatus = self._client.get_status()
            self.status_ready.emit(status)
        except NbfcError as e:
            logger.warning("Fallo al leer estado de nbfc: %s", e)
            self.status_error.emit(str(e))
        finally:
            self._busy = False

    @pyqtSlot(int)
    def set_interval(self, interval_ms: int) -> None:
        self._interval_ms = interval_ms
        if self._timer is not None:
            self._timer.setInterval(interval_ms)

    @pyqtSlot()
    def confirm_command(self) -> None:
        """Obtiene un estado que, por orden de cola, es posterior al comando."""
        try:
            status = self._client.get_status()
            self.confirmation_ready.emit(status)
        except NbfcError as e:
            logger.warning("No se pudo confirmar el comando nbfc: %s", e)
            self.confirmation_error.emit(str(e))

    @pyqtSlot()
    def stop(self) -> None:
        """Detiene y destruye el temporizador dentro de su hilo propietario."""
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None


class MetricsPoller(QObject):
    """Recoge métricas solo mientras el panel de monitorización está abierto."""

    metrics_ready = pyqtSignal(object)

    def __init__(self, interval_ms: int = 1000):
        super().__init__()
        self._interval_ms = interval_ms
        self._timer: QTimer | None = None
        self._enabled = False
        self._reader = SystemMetricsReader()

    @pyqtSlot()
    def start(self) -> None:
        self._timer = QTimer()
        self._timer.setInterval(self._interval_ms)
        self._timer.timeout.connect(self._poll_once)
        self._timer.start()

    @pyqtSlot(bool)
    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if enabled:
            self._poll_once()

    @pyqtSlot()
    def _poll_once(self) -> None:
        if self._enabled:
            self.metrics_ready.emit(self._reader.read())

    @pyqtSlot()
    def stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None


class _CommandSignals(QObject):
    finished = pyqtSignal()
    failed = pyqtSignal(str)


class CommandRunnable(QRunnable):
    """Ejecuta una única operación de escritura en el pool global de hilos de Qt."""

    def __init__(self, action, *args):
        super().__init__()
        self._action = action
        self._args = args
        self.signals = _CommandSignals()

    @pyqtSlot()
    def run(self) -> None:
        try:
            self._action(*self._args)
            self.signals.finished.emit()
        except NbfcError as e:
            logger.error("Fallo al ejecutar comando nbfc: %s", e)
            self.signals.failed.emit(str(e))
        except Exception as e:  # evita dejar la interfaz bloqueada ante un fallo inesperado
            logger.exception("Fallo inesperado al ejecutar comando nbfc")
            self.signals.failed.emit(f"Error inesperado: {e}")
