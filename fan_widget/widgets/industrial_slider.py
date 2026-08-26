"""Slider manual con pista graduada y cursor metálico."""
from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSlider

from .hud_panel import ACCENT_CYAN, monospace_font


class IndustrialSlider(QSlider):
    TRACK_MARGIN = 15

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setMinimumHeight(45)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        left = self.TRACK_MARGIN
        right = self.width() - self.TRACK_MARGIN
        track_y = 13.0
        span = max(1.0, right - left)
        fraction = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        handle_x = left + span * fraction

        painter.setPen(QPen(QColor(6, 12, 15, 210), 2))
        painter.setBrush(QColor("#10191e"))
        painter.drawRoundedRect(QRectF(left, track_y - 4, span, 8), 2, 2)
        active = QColor(ACCENT_CYAN if self.isEnabled() else QColor("#46565d"))
        painter.fillRect(QRectF(left + 2, track_y - 2, max(0, handle_x - left - 2), 4), active)

        painter.setPen(QPen(QColor(120, 146, 154, 100), 1))
        for index in range(21):
            x = left + span * index / 20
            height = 6 if index % 5 == 0 else 3
            painter.drawLine(int(x), 25, int(x), 25 + height)

        painter.setFont(monospace_font(6))
        painter.setPen(QColor("#71858d") if self.isEnabled() else QColor("#48555b"))
        painter.drawText(QRectF(left - 4, 31, 32, 12), Qt.AlignmentFlag.AlignLeft, "0%")
        painter.drawText(QRectF(self.width() / 2 - 18, 31, 36, 12), Qt.AlignmentFlag.AlignCenter, "50%")
        painter.drawText(QRectF(right - 34, 31, 38, 12), Qt.AlignmentFlag.AlignRight, "100%")

        handle = QPainterPath()
        hw, hh, cut = 12.0, 10.0, 3.0
        handle.moveTo(handle_x - hw + cut, track_y - hh)
        handle.lineTo(handle_x + hw - cut, track_y - hh)
        handle.lineTo(handle_x + hw, track_y - hh + cut)
        handle.lineTo(handle_x + hw, track_y + hh - cut)
        handle.lineTo(handle_x + hw - cut, track_y + hh)
        handle.lineTo(handle_x - hw + cut, track_y + hh)
        handle.lineTo(handle_x - hw, track_y + hh - cut)
        handle.lineTo(handle_x - hw, track_y - hh + cut)
        handle.closeSubpath()
        metal = QLinearGradient(0, track_y - hh, 0, track_y + hh)
        if self.isEnabled():
            metal.setColorAt(0.0, QColor("#a8b9bd"))
            metal.setColorAt(0.35, QColor("#52656d"))
            metal.setColorAt(1.0, QColor("#202d33"))
        else:
            metal.setColorAt(0.0, QColor("#46545a"))
            metal.setColorAt(1.0, QColor("#1b252a"))
        painter.fillPath(handle, metal)
        handle_border = active if (self.underMouse() or self.isSliderDown()) else QColor("#6b8088")
        painter.setPen(QPen(handle_border, 1.1))
        painter.drawPath(handle)
        painter.setPen(QPen(QColor(220, 235, 237, 80), 1))
        painter.drawLine(int(handle_x - 6), int(track_y - 6), int(handle_x + 6), int(track_y - 6))

    def _value_from_x(self, x: float) -> int:
        span = max(1, self.width() - 2 * self.TRACK_MARGIN)
        fraction = max(0.0, min(1.0, (x - self.TRACK_MARGIN) / span))
        return round(self.minimum() + fraction * (self.maximum() - self.minimum()))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.setSliderDown(True)
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.isSliderDown() and self.isEnabled():
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setValue(self._value_from_x(event.position().x()))
            self.setSliderDown(False)
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)
