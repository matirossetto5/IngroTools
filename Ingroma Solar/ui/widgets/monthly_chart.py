"""Gráfico de barras mensual simple (sin dependencias de gráficos): una o
dos series por mes, p. ej. consumo vs. producción solar."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from engine.diagrams.charts import nice_range
from engine.formatting import num

_MONTH_LABELS = ["E", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
_COLORS = [QColor("#3d5a80"), QColor("#e0a526")]


class MonthlyBarChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: list[tuple[str, list[float]]] = []
        self.setMinimumHeight(230)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def set_series(self, series: list[tuple[str, list[float]]]) -> None:
        for name, values in series:
            if len(values) != 12:
                raise ValueError(f"La serie '{name}' debe tener 12 valores")
        self._series = series
        self.update()

    def series(self) -> list[tuple[str, list[float]]]:
        return list(self._series)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 44, 8, 22, 20
        plot = QRectF(left, top, max(1, w - left - right), max(1, h - top - bottom))

        data_peak = max((max(v) for _, v in self._series if v), default=0.0)
        if data_peak <= 0:
            painter.setPen(QColor("#64738a"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Sin datos para graficar")
            return

        # Escala «redonda» (0, 200, 400, 600) en vez de 0 / mitad / máximo.
        _, peak, step = nice_range(0.0, data_peak, max_divisions=4)
        painter.setFont(QFont(self.font().family(), 9))
        painter.setPen(QPen(QColor("#dde2e8")))
        for k in range(round(peak / step) + 1):
            value = step * k
            y = plot.bottom() - plot.height() * value / peak
            painter.drawLine(int(plot.left()), int(y), int(plot.right()), int(y))
            painter.setPen(QColor("#64738a"))
            painter.drawText(QRectF(0, y - 8, left - 4, 16), Qt.AlignRight | Qt.AlignVCenter, num(value))
            painter.setPen(QPen(QColor("#dde2e8")))

        group_w = plot.width() / 12
        n = len(self._series)
        bar_w = group_w * 0.8 / max(n, 1)
        for month in range(12):
            x0 = plot.left() + month * group_w + group_w * 0.1
            for i, (_, values) in enumerate(self._series):
                bar_h = plot.height() * values[month] / peak
                painter.fillRect(
                    QRectF(x0 + i * bar_w, plot.bottom() - bar_h, bar_w - 1, bar_h), _COLORS[i % len(_COLORS)]
                )
            painter.setPen(QColor("#64738a"))
            painter.drawText(
                QRectF(plot.left() + month * group_w, plot.bottom() + 2, group_w, 16),
                Qt.AlignCenter,
                _MONTH_LABELS[month],
            )

        x = left
        for i, (name, _) in enumerate(self._series):
            painter.fillRect(QRectF(x, 5, 10, 10), _COLORS[i % len(_COLORS)])
            painter.setPen(QColor("#212a35"))
            text_w = painter.fontMetrics().horizontalAdvance(name)
            painter.drawText(QRectF(x + 14, 2, text_w + 4, 16), Qt.AlignLeft | Qt.AlignVCenter, name)
            x += 14 + text_w + 16
