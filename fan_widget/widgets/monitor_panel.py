"""Panel lateral HUD para monitorización de CPU, memoria y GPU."""
from __future__ import annotations

from collections import deque

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from ..system_metrics import SystemMetrics
from .hud_panel import monospace_font


class SparklineWidget(QWidget):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._values: deque[float] = deque(maxlen=60)
        self._color = QColor(color)
        self.setMinimumHeight(42)

    def append(self, value: float | None) -> None:
        self._values.append(max(0.0, min(100.0, value)) if value is not None else 0.0)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(10, 18, 22, 125))
        painter.setPen(QPen(QColor(135, 166, 174, 18), 1))
        painter.drawLine(0, self.height() // 2, self.width(), self.height() // 2)
        if len(self._values) < 2:
            return
        path = QPainterPath()
        step = self.width() / max(1, self._values.maxlen - 1)
        offset = self._values.maxlen - len(self._values)
        for index, value in enumerate(self._values):
            point = QPointF((offset + index) * step, self.height() * (1.0 - value / 100.0))
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        painter.setPen(QPen(QColor(self._color.red(), self._color.green(), self._color.blue(), 34), 4))
        painter.drawPath(path)
        painter.setPen(QPen(self._color, 1.5))
        painter.drawPath(path)


class MetricCard(QFrame):
    def __init__(self, title: str, color: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { background: rgba(18, 28, 33, 205); "
            "border: 1px solid rgba(104, 127, 134, 70); }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 7)
        layout.setSpacing(3)
        self.title = QLabel(title)
        self.title.setFont(monospace_font(8, bold=True))
        self.title.setStyleSheet(f"color: {color}; border: none; letter-spacing: 1px;")
        self.value = QLabel("--")
        self.value.setFont(monospace_font(12, bold=True))
        self.value.setStyleSheet("color: #e0eaec; border: none;")
        self.detail = QLabel("ESPERANDO DATOS")
        self.detail.setFont(monospace_font(7))
        self.detail.setStyleSheet("color: #72858c; border: none;")
        self.graph = SparklineWidget(color)
        layout.addWidget(self.title)
        layout.addWidget(self.value)
        layout.addWidget(self.detail)
        layout.addWidget(self.graph)

    def update_value(self, percent: float | None, detail: str) -> None:
        self.value.setText(_format_percent(percent))
        self.detail.setText(detail)
        self.graph.append(percent)


class MonitorPanel(QWidget):
    PANEL_WIDTH = 260

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            "background: rgba(16, 25, 30, 246); "
            "border-left: 1px solid rgba(103, 126, 133, 100);"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 24, 18, 24)
        layout.setSpacing(9)

        title = QLabel("SYSTEM MONITOR")
        title.setFont(monospace_font(9, bold=True))
        title.setStyleSheet("color: #a9b9be; border: none; letter-spacing: 1px;")
        layout.addWidget(title)

        self.cpu = MetricCard("CPU", "#69b9be")
        self.memory = MetricCard("RAM", "#9189ad")
        self.gpu = MetricCard("GPU", "#709d8d")
        layout.addWidget(self.cpu)
        layout.addWidget(self.memory)
        layout.addWidget(self.gpu)
        layout.addStretch(1)

    def update_metrics(self, metrics: SystemMetrics) -> None:
        cpu_detail = _temperature_detail(metrics.cpu_temperature_c)
        self.cpu.update_value(metrics.cpu_percent, cpu_detail)

        if metrics.memory_used_gib is None or metrics.memory_total_gib is None:
            memory_detail = "MEMORIA NO DISPONIBLE"
        else:
            memory_detail = f"{metrics.memory_used_gib:.1f} / {metrics.memory_total_gib:.1f} GiB"
        self.memory.update_value(metrics.memory_percent, memory_detail)

        gpu_detail = metrics.gpu_name
        if metrics.gpu_temperature_c is not None:
            gpu_detail += f" · {metrics.gpu_temperature_c:.0f}°C"
        elif metrics.gpu_percent is None:
            gpu_detail += " · USO N/D"
        self.gpu.update_value(metrics.gpu_percent, gpu_detail.upper())


def _temperature_detail(value: float | None) -> str:
    return "TEMPERATURA N/D" if value is None else f"TEMPERATURA · {value:.0f}°C"


def _format_percent(value: float | None) -> str:
    if value is None:
        return "--"
    rounded = round(value, 1)
    if rounded == int(rounded):
        return f"{int(rounded)}%"
    return f"{rounded:.1f}%".replace(".", ",")
