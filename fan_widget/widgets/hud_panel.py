"""Panel HUD sin bordes de sistema: forma octogonal (esquinas cortadas),
resplandor de borde y controles de ventana personalizados (arrastrar / cerrar).
"""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRegion,
)
from PyQt6.QtWidgets import QAbstractButton, QWidget

CHAMFER = 26  # tamaño del corte diagonal en cada esquina, en px

BG_TOP = QColor("#2a363c")
BG_BOTTOM = QColor("#10181d")
ACCENT_CYAN = QColor("#69cbd1")
ACCENT_CYAN_DIM = QColor(105, 203, 209, 70)
BORDER_GLOW = QColor(105, 203, 209, 34)


def monospace_font(point_size: int = 10, bold: bool = False) -> QFont:
    """Cascada de tipografías monoespaciadas; usa la primera disponible en el sistema."""
    candidates = ["JetBrains Mono", "Fira Code", "Cascadia Code", "Consolas", "DejaVu Sans Mono"]
    families = set(QFontDatabase.families())
    for name in candidates:
        if name in families:
            font = QFont(name, point_size)
            font.setBold(bold)
            return font
    font = QFont("Monospace", point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setBold(bold)
    return font


def panel_path(width: float, height: float, chamfer: float = CHAMFER) -> QPainterPath:
    """Rectángulo con las cuatro esquinas cortadas en diagonal (octágono)."""
    path = QPainterPath()
    path.moveTo(chamfer, 0)
    path.lineTo(width - chamfer, 0)
    path.lineTo(width, chamfer)
    path.lineTo(width, height - chamfer)
    path.lineTo(width - chamfer, height)
    path.lineTo(chamfer, height)
    path.lineTo(0, height - chamfer)
    path.lineTo(0, chamfer)
    path.closeSubpath()
    return path


class HudFrame(QWidget):
    """QWidget de nivel superior con forma octogonal, arrastrable desde cualquier
    punto vacío del panel, con resplandor de borde y marcadores de esquina."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._drag_offset: QPoint | None = None

    # --- forma de la ventana ---
    def resizeEvent(self, event) -> None:
        path = panel_path(self.width(), self.height())
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer = panel_path(self.width() - 2, self.height() - 2)
        outer.translate(1, 1)

        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor("#34434a"))
        gradient.setColorAt(0.42, BG_TOP)
        gradient.setColorAt(1.0, BG_BOTTOM)
        painter.fillPath(outer, gradient)

        # Textura cepillada muy tenue, recortada dentro del chasis.
        painter.save()
        painter.setClipPath(outer)
        for y in range(6, self.height(), 4):
            alpha = 3 if y % 12 else 6
            painter.setPen(QPen(QColor(210, 228, 232, alpha), 1))
            painter.drawLine(0, y, self.width(), y)
        painter.restore()

        # Bisel exterior e interior: volumen sin convertirlo en un render 3D pesado.
        painter.setPen(QPen(QColor(91, 112, 120, 185), 1.5))
        painter.drawPath(outer)
        inner = panel_path(self.width() - 12, self.height() - 12, max(12, CHAMFER - 5))
        inner.translate(6, 6)
        painter.setPen(QPen(QColor(8, 15, 19, 180), 2.0))
        painter.drawPath(inner)
        painter.setPen(QPen(QColor(137, 157, 163, 28), 1.0))
        inner_highlight = panel_path(self.width() - 16, self.height() - 16, max(10, CHAMFER - 7))
        inner_highlight.translate(8, 8)
        painter.drawPath(inner_highlight)

        self._draw_corner_ticks(painter)

    def _draw_corner_ticks(self, painter: QPainter) -> None:
        """Pequeñas marcas tipo mira/HUD en cada esquina cortada."""
        pen = QPen(QColor(104, 130, 138, 95), 1.0)
        painter.setPen(pen)
        w, h, c = self.width(), self.height(), CHAMFER
        tick = c * 0.55
        corners = [
            ((0, c), (0, c - tick)),                 # arriba-izq, vertical
            ((c, 0), (c - tick, 0)),                 # arriba-izq, horizontal
            ((w - c, 0), (w - c + tick, 0)),         # arriba-der, horizontal
            ((w, c), (w, c - tick)),                 # arriba-der, vertical
            ((w, h - c), (w, h - c + tick)),         # abajo-der, vertical
            ((w - c, h), (w - c + tick, h)),         # abajo-der, horizontal
            ((c, h), (c - tick, h)),                 # abajo-izq, horizontal
            ((0, h - c), (0, h - c + tick)),         # abajo-izq, vertical
        ]
        for (x1, y1), (x2, y2) in corners:
            painter.drawLine(QPoint(int(x1), int(y1)), QPoint(int(x2), int(y2)))

    # --- arrastrar la ventana desde zonas vacías ---
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class HudButton(QAbstractButton):
    """Control superior compacto con acabado de botón mecánico integrado."""

    def __init__(self, glyph: str, danger: bool = False, parent=None):
        super().__init__(parent)
        self._glyph = glyph
        self._danger = danger
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_glyph(self, glyph: str) -> None:
        self._glyph = glyph
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cut = 4
        path = QPainterPath()
        path.moveTo(cut, 1)
        path.lineTo(w - cut, 1)
        path.lineTo(w - 1, cut)
        path.lineTo(w - 1, h - cut)
        path.lineTo(w - cut, h - 1)
        path.lineTo(cut, h - 1)
        path.lineTo(1, h - cut)
        path.lineTo(1, cut)
        path.closeSubpath()

        hovering = self.underMouse()
        if self._danger and hovering:
            border_color = QColor("#c86b72")
        elif hovering:
            border_color = ACCENT_CYAN
        else:
            border_color = QColor("#667c84")
        fill = QLinearGradient(0, 1, 0, h - 1)
        if self.isDown():
            fill.setColorAt(0.0, QColor("#172126"))
            fill.setColorAt(1.0, QColor("#34434a"))
        else:
            fill.setColorAt(0.0, QColor("#46565d") if self.underMouse() else QColor("#39484f"))
            fill.setColorAt(1.0, QColor("#182229"))
        painter.fillPath(path, fill)
        painter.setPen(QPen(QColor(7, 13, 17, 220), 3.0))
        painter.drawPath(path)
        painter.setPen(QPen(border_color, 1.0))
        painter.drawPath(path)

        if self._danger and hovering:
            glyph_color = QColor("#f0a0a5")
        elif hovering:
            glyph_color = QColor("#bdeff1")
        else:
            glyph_color = QColor("#d2dde0")
        painter.setPen(glyph_color)
        font = monospace_font(9, bold=True)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._glyph)
