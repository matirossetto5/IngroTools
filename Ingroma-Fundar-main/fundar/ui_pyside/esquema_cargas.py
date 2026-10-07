"""Esquema de las cargas pésimas (servicio y última) aplicadas sobre la fundación, para
la pestaña «Cargas». Es el mismo dibujo del PDF (`esquemas.fig_cargas`), rasterizado una
vez por resultado y escalado al ancho disponible con scroll vertical (todo el contenido,
trazos y texto, escala en la misma proporción, así que se mantiene legible)."""

from __future__ import annotations

from io import BytesIO

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from ..reporte import esquemas as esq
from .estado import EstadoFundacion

DPI_RASTER = 170
PLACEHOLDER = ("Se completa al calcular: la combinación pésima en compresión de servicio y de "
               "última, con N/V/M aplicados sobre la fundación.")


class _Visor(QScrollArea):
    """Scroll vertical con una imagen que se reescala al ancho del visor."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original = QPixmap()
        self._etiqueta = QLabel()
        self._etiqueta.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.setWidgetResizable(True)
        self.setWidget(self._etiqueta)
        self.setFrameShape(QScrollArea.NoFrame)

    def set_imagen(self, png: bytes) -> None:
        self._original = QPixmap()
        self._original.loadFromData(png)
        self._reescalar()

    def _reescalar(self) -> None:
        if self._original.isNull():
            return
        ancho = max(260, self.viewport().width() - 4)
        self._etiqueta.setPixmap(self._original.scaledToWidth(ancho, Qt.SmoothTransformation))

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._reescalar()

    @property
    def pixmap_mostrado(self) -> QPixmap:
        return self._etiqueta.pixmap() or QPixmap()


class EsquemaCargasWidget(QWidget):
    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        self._placeholder = QLabel(PLACEHOLDER)
        self._placeholder.setWordWrap(True)
        self._placeholder.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._placeholder.setStyleSheet("color: #6b7280; padding: 12px;")
        self.visor = _Visor()
        self._pila = QStackedWidget()
        self._pila.addWidget(self._placeholder)
        self._pila.addWidget(self.visor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._pila)
        estado.resultado_cambiado.connect(self.redibujar)
        self.redibujar()

    @property
    def mostrando_esquema(self) -> bool:
        return self._pila.currentWidget() is self.visor

    def redibujar(self) -> None:
        rz = self._estado.resultado
        if rz is None:
            self._pila.setCurrentWidget(self._placeholder)
            return
        figura = esq.fig_cargas(rz)
        buf = BytesIO()
        figura.savefig(buf, format="png", dpi=DPI_RASTER, facecolor="white")
        self.visor.set_imagen(buf.getvalue())
        self._pila.setCurrentWidget(self.visor)
