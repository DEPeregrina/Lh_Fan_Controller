"""Pantalla de inicio flotante y animada de LH Fan Controller."""
from __future__ import annotations

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QEventLoop,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QTimer,
    Qt,
)
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from .. import __version__
from .hud_panel import ACCENT_CYAN, monospace_font, panel_path


class StartupSplash(QWidget):
    WIDTH = 440
    HEIGHT = 460

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.SplashScreen
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self._status = "INICIALIZANDO INTERFAZ"
        self._progress = 8
        self._rotation = 0.0
        self._elapsed = QElapsedTimer()
        self._rotation_timer = QTimer(self)
        self._rotation_timer.setInterval(30)
        self._rotation_timer.timeout.connect(self._advance_rotation)
        self._fade_in: QPropertyAnimation | None = None

    @property
    def status_text(self) -> str:
        return self._status

    @property
    def progress(self) -> int:
        return self._progress

    def set_status(self, text: str, progress: int) -> None:
        self._status = str(text).strip().upper()
        self._progress = max(0, min(100, int(progress)))
        self.update()
        QApplication.processEvents()

    def showEvent(self, event) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.move(available.center() - self.rect().center())
        self._elapsed.start()
        self._rotation_timer.start()
        self.setWindowOpacity(0.0)
        self._fade_in = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_in.setDuration(220)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_in.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._rotation_timer.stop()
        super().hideEvent(event)

    def finish(self, minimum_ms: int = 1400) -> None:
        remaining = max(0, int(minimum_ms) - (self._elapsed.elapsed() if self._elapsed.isValid() else 0))
        if remaining:
            loop = QEventLoop(self)
            QTimer.singleShot(remaining, loop.quit)
            loop.exec()
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(180)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.InCubic)
        loop = QEventLoop(self)
        fade.finished.connect(loop.quit)
        fade.start()
        loop.exec()
        self.close()

    def _advance_rotation(self) -> None:
        self._rotation = (self._rotation + 1.8) % 360.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        frame = panel_path(self.width() - 12, self.height() - 12, 32)
        frame.translate(6, 6)
        painter.fillPath(frame, QColor(5, 12, 18, 226))
        for width, alpha in ((8, 22), (3, 55), (1, 220)):
            painter.setPen(QPen(QColor(34, 211, 238, alpha), width))
            painter.drawPath(frame)

        painter.setFont(monospace_font(8, bold=True))
        painter.setPen(QColor("#5f7d8a"))
        painter.drawText(QRectF(32, 24, 376, 20), Qt.AlignmentFlag.AlignCenter, "SYSTEM STARTUP // LHFC")

        self._draw_fan(painter, QPointF(self.width() / 2, 160), 92)

        painter.setPen(QColor("#e8f4f8"))
        painter.setFont(monospace_font(18, bold=True))
        painter.drawText(QRectF(20, 270, 400, 34), Qt.AlignmentFlag.AlignCenter, "LH FAN CONTROLLER")
        painter.setPen(QColor("#22d3ee"))
        painter.setFont(monospace_font(9, bold=True))
        painter.drawText(QRectF(20, 304, 400, 20), Qt.AlignmentFlag.AlignCenter, "HARDWARE THERMAL CONTROL")

        painter.setPen(QColor("#718896"))
        painter.setFont(monospace_font(8))
        painter.drawText(QRectF(20, 333, 400, 20), Qt.AlignmentFlag.AlignCenter, f"VERSION {__version__}")

        painter.setPen(QPen(QColor(34, 211, 238, 55), 1))
        painter.drawLine(58, 363, 382, 363)
        painter.setPen(QColor("#a9c5cf"))
        painter.setFont(monospace_font(8, bold=True))
        painter.drawText(QRectF(36, 372, 368, 20), Qt.AlignmentFlag.AlignCenter, self._status)

        track = QRectF(58, 405, 324, 4)
        painter.fillRect(track, QColor("#162530"))
        active = QRectF(track.x(), track.y(), track.width() * self._progress / 100.0, track.height())
        painter.fillRect(active, ACCENT_CYAN)
        painter.fillRect(
            QRectF(active.right() - 5, active.y() - 2, 10, 8), QColor(34, 211, 238, 75)
        )

        painter.setPen(QColor("#49616d"))
        painter.setFont(monospace_font(7))
        painter.drawText(QRectF(58, 418, 324, 16), Qt.AlignmentFlag.AlignLeft, "EC LINK")
        painter.drawText(QRectF(58, 418, 324, 16), Qt.AlignmentFlag.AlignRight, f"{self._progress:03d}%")

    def _draw_fan(self, painter: QPainter, center: QPointF, radius: float) -> None:
        painter.save()
        painter.translate(center)
        painter.setPen(QPen(QColor(34, 211, 238, 95), 1.4))
        painter.drawEllipse(QPointF(0, 0), radius, radius)
        painter.setPen(QPen(QColor(167, 139, 250, 70), 1))
        painter.drawEllipse(QPointF(0, 0), radius - 12, radius - 12)

        for angle in range(0, 360, 45):
            painter.save()
            painter.rotate(angle)
            painter.drawLine(0, int(-radius - 8), 0, int(-radius + 3))
            painter.restore()

        blade = QPainterPath()
        blade.moveTo(4, -20)
        blade.cubicTo(30, -27, 57, -55, 49, -83)
        blade.cubicTo(18, -91, -17, -67, -18, -37)
        blade.cubicTo(-18, -24, -8, -18, 4, -20)
        painter.rotate(self._rotation)
        for index in range(4):
            painter.save()
            painter.rotate(index * 90)
            painter.fillPath(blade, QColor(8, 31, 43, 235))
            painter.setPen(QPen(QColor("#22d3ee"), 1.8))
            painter.drawPath(blade)
            painter.restore()

        painter.setPen(QPen(QColor("#a78bfa"), 2))
        painter.setBrush(QColor("#0a1620"))
        painter.drawEllipse(QPointF(0, 0), 32, 32)
        painter.setPen(QColor("#e8f4f8"))
        painter.setFont(monospace_font(14, bold=True))
        painter.drawText(QRectF(-31, -31, 62, 62), Qt.AlignmentFlag.AlignCenter, "LH")
        painter.restore()
