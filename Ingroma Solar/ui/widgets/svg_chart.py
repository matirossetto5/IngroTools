"""Muestra un SVG (gráfico o esquema) escalado al ancho disponible,
conservando la proporción. Se usa con los mismos generadores SVG que arman
la memoria técnica."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget


class SvgChart(QWidget):
    def __init__(self, parent=None, min_height: int = 0):
        super().__init__(parent)
        self._renderer: QSvgRenderer | None = None
        self._svg = ""
        self._min_height = min_height
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setVisible(False)

    def set_svg(self, svg: str | None) -> None:
        """Muestra `svg`; con `None` o vacío oculta el gráfico."""
        self._svg = svg or ""
        renderer = QSvgRenderer(QByteArray(self._svg.encode("utf-8"))) if self._svg else None
        self._renderer = renderer if renderer is not None and renderer.isValid() else None
        self.setVisible(self._renderer is not None)
        self.updateGeometry()
        self.update()

    def svg(self) -> str:
        return self._svg

    def _aspect(self) -> float:
        if self._renderer is None:
            return 0.4
        size = self._renderer.defaultSize()
        return size.height() / size.width() if size.width() else 0.4

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max(self._min_height, int(width * self._aspect()))

    def sizeHint(self) -> QSize:
        return QSize(640, self.heightForWidth(640))

    def paintEvent(self, event) -> None:
        if self._renderer is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        aspect = self._aspect()
        width = min(self.width(), self.height() / aspect if aspect else self.width())
        height = width * aspect
        self._renderer.render(painter, QRectF((self.width() - width) / 2, 0, width, height))
