"""Widget de medidor circular (gauge) estilo instrumento HUD, dibujado con QPainter.

Estética: aro de graduación tipo cabina de instrumentos, arco de valor con
resplandor de neón, tipografía monoespaciada.
"""
from __future__ import annotations

import math
from typing import Optional

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, pyqtProperty
from PyQt6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QWidget

from .hud_panel import monospace_font

_START_ANGLE_DEG = 225   # posición inicial del arco (convención de ángulos de Qt)
_SPAN_ANGLE_DEG = -270   # recorrido total del arco, sentido horario
_TICK_COUNT = 24


class GaugeWidget(QWidget):
    """Medidor circular reutilizable, estilo instrumento de cabina."""

    def __init__(
        self,
        minimum: float = 0.0,
        maximum: float = 100.0,
        unit: str = "%",
        title: str = "",
        low_color: str = "#22d3ee",
        mid_color: str = "#fbbf24",
        high_color: str = "#f87171",
        low_threshold: float = 0.6,
        high_threshold: float = 0.85,
        parent=None,
    ):
        super().__init__(parent)
        self._minimum = minimum
        self._maximum = maximum
        self._unit = unit
        self._title = title
        self._low_color = QColor(low_color)
        self._mid_color = QColor(mid_color)
        self._high_color = QColor(high_color)
        self._low_threshold = low_threshold
        self._high_threshold = high_threshold

        self._displayed_value = minimum
        self._has_data = False

        self.setMinimumSize(120, 120)

        self._animation = QPropertyAnimation(self, b"displayedValue", self)
        self._animation.setDuration(350)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    # --- propiedad animable expuesta a QPropertyAnimation ---
    def _get_displayed_value(self) -> float:
        return self._displayed_value

    def _set_displayed_value(self, value: float) -> None:
        self._displayed_value = value
        self.update()

    displayedValue = pyqtProperty(float, _get_displayed_value, _set_displayed_value)

    # --- API pública ---
    def set_value(self, value: Optional[float]) -> None:
        if value is None:
            self._has_data = False
            self.update()
            return
        self._has_data = True
        value = max(self._minimum, min(self._maximum, value))
        self._animation.stop()
        self._animation.setStartValue(self._displayed_value)
        self._animation.setEndValue(value)
        self._animation.start()

    def set_thresholds(self, low_threshold: float, high_threshold: float) -> None:
        self._low_threshold = max(0.0, min(1.0, float(low_threshold)))
        self._high_threshold = max(self._low_threshold, min(1.0, float(high_threshold)))
        self.update()

    # --- pintado ---
    def paintEvent(self, event) -> None:  # noqa: N802 (nombre impuesto por Qt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        side = min(self.width(), self.height())
        rect = QRectF(
            (self.width() - side) / 2 + 14,
            (self.height() - side) / 2 + 14,
            side - 28,
            side - 28,
        )
        center = rect.center()
        radius = rect.width() / 2

        # Carátula hundida y doble aro metálico.
        face = rect.adjusted(-7, -7, 7, 7)
        face_gradient = QRadialGradient(center, face.width() / 2)
        face_gradient.setColorAt(0.0, QColor("#26343a"))
        face_gradient.setColorAt(0.72, QColor("#1a252b"))
        face_gradient.setColorAt(1.0, QColor("#0b1216"))
        painter.setPen(QPen(QColor("#11191d"), 7))
        painter.setBrush(face_gradient)
        painter.drawEllipse(face)
        painter.setPen(QPen(QColor(115, 142, 150, 150), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(face.adjusted(3, 3, -3, -3))
        painter.setPen(QPen(QColor(190, 215, 219, 30), 1))
        painter.drawArc(face.adjusted(5, 5, -5, -5), 30 * 16, 120 * 16)

        fraction = 0.0
        if self._has_data:
            span = self._maximum - self._minimum
            fraction = (self._displayed_value - self._minimum) / span if span else 0.0
            fraction = max(0.0, min(1.0, fraction))
        color = self._color_for_fraction(fraction) if self._has_data else QColor("#2a3542")

        self._draw_ticks(painter, center, radius, fraction, color)

        track_pen = QPen(QColor("#0e171c"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, _START_ANGLE_DEG * 16, _SPAN_ANGLE_DEG * 16)
        painter.setPen(QPen(QColor(111, 139, 147, 55), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(rect, _START_ANGLE_DEG * 16, _SPAN_ANGLE_DEG * 16)

        if self._has_data:
            # resplandor: pasada ancha translúcida + pasada fina nítida
            glow_pen = QPen(QColor(color.red(), color.green(), color.blue(), 42), 12,
                             Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(glow_pen)
            painter.drawArc(rect, _START_ANGLE_DEG * 16, int(_SPAN_ANGLE_DEG * fraction * 16))

            value_pen = QPen(color, 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(value_pen)
            painter.drawArc(rect, _START_ANGLE_DEG * 16, int(_SPAN_ANGLE_DEG * fraction * 16))

            text = f"{self._displayed_value:.0f}"
        else:
            text = "--"

        painter.setPen(QColor("#e2ecee"))
        painter.setFont(monospace_font(max(11, int(side // 7)), bold=True))
        value_rect = QRectF(rect.x(), rect.y() - 4, rect.width(), rect.height())
        painter.drawText(value_rect, Qt.AlignmentFlag.AlignCenter, text)

        painter.setPen(QColor("#82979f"))
        painter.setFont(monospace_font(max(8, int(side // 16))))
        unit_rect = QRectF(rect.x(), rect.y() + rect.height() * 0.16, rect.width(), rect.height() * 0.2)
        painter.drawText(unit_rect, Qt.AlignmentFlag.AlignCenter, self._unit)

        if self._title:
            painter.setPen(color if self._has_data else QColor("#71858d"))
            painter.setFont(monospace_font(max(8, int(side // 14)), bold=True))
            title_rect = QRectF(rect.x(), rect.bottom() - side * 0.02, rect.width(), side * 0.14)
            painter.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, self._title)

    def _draw_ticks(self, painter: QPainter, center, radius: float, fraction: float, color: QColor) -> None:
        """Marcas de graduación tipo instrumento de cabina alrededor del arco."""
        span_rad = math.radians(_SPAN_ANGLE_DEG)
        start_rad = math.radians(_START_ANGLE_DEG)
        active_ticks = round(fraction * _TICK_COUNT)

        for i in range(_TICK_COUNT + 1):
            t = i / _TICK_COUNT
            angle = start_rad + span_rad * t
            outer = radius + 5
            is_major = i % 4 == 0
            inset = 5 if is_major else 2.5
            x1 = center.x() + math.cos(angle) * outer
            y1 = center.y() - math.sin(angle) * outer
            x2 = center.x() + math.cos(angle) * (outer - inset)
            y2 = center.y() - math.sin(angle) * (outer - inset)

            if i <= active_ticks and self._has_data:
                pen_color = color
                width = 2.0 if is_major else 1.2
            else:
                pen_color = QColor("#405159")
                width = 1.6 if is_major else 1.0
            painter.setPen(QPen(pen_color, width))
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))

    def _color_for_fraction(self, fraction: float) -> QColor:
        if fraction < self._low_threshold:
            return self._low_color
        if fraction < self._high_threshold:
            return self._mid_color
        return self._high_color
