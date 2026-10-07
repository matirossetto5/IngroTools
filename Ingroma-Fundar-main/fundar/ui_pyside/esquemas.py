"""Visor de esquemas de la fundación (planta, corte X-X, corte Y-Y).

Incrusta las MISMAS figuras que se imprimen en el PDF (`fundar/reporte/esquemas.py`,
matplotlib), así pantalla e informe no pueden divergir. Zoom, desplazamiento y
guardado vienen de la barra de herramientas de matplotlib. Se dibuja a partir del
último resultado del estado compartido: sin resultado (datos incompletos) muestra
el motivo en vez de un dibujo."""

from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..reporte import esquemas as esq
from .estado import EstadoFundacion

VISTAS = (("planta", "Planta"), ("corte_x", "Corte X-X"), ("corte_y", "Corte Y-Y"))


class EsquemasWidget(QWidget):
    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        self._vista = "planta"
        self.canvas: FigureCanvasQTAgg | None = None

        layout = QVBoxLayout(self)
        fila = QHBoxLayout()
        self._botones: dict[str, QPushButton] = {}
        grupo = QButtonGroup(self)
        grupo.setExclusive(True)
        for clave, etiqueta in VISTAS:
            boton = QPushButton(etiqueta)
            boton.setCheckable(True)
            boton.setChecked(clave == self._vista)
            boton.clicked.connect(lambda _=False, k=clave: self.set_vista(k))
            grupo.addButton(boton)
            self._botones[clave] = boton
            fila.addWidget(boton)
        fila.addStretch()
        layout.addLayout(fila)

        self._contenedor = QVBoxLayout()
        layout.addLayout(self._contenedor, 1)

        estado.resultado_cambiado.connect(self.redibujar)
        self.redibujar()

    def set_vista(self, clave: str) -> None:
        self._vista = clave
        self._botones[clave].setChecked(True)
        self.redibujar()

    def _vaciar(self) -> None:
        while (item := self._contenedor.takeAt(0)) is not None:
            if item.widget() is not None:
                item.widget().deleteLater()
        self.canvas = None

    def redibujar(self) -> None:
        self._vaciar()
        rz = self._estado.resultado
        if rz is None:
            mensaje = QLabel(self._estado.mensaje or "Se completa al calcular.")
            mensaje.setWordWrap(True)
            mensaje.setAlignment(Qt.AlignCenter)
            mensaje.setStyleSheet("color: #6b7280; font-style: italic;")
            self._contenedor.addWidget(mensaje)
            return
        if self._vista == "corte_x":
            figura = esq.fig_corte(rz, "x")
        elif self._vista == "corte_y":
            figura = esq.fig_corte(rz, "y")
        else:
            figura = esq.fig_planta(rz)
        try:
            figura.tight_layout()
        except ValueError:      # figura sin espacio útil (ventana mínima)
            pass
        self.canvas = FigureCanvasQTAgg(figura)
        self._contenedor.addWidget(self.canvas, 1)
        self._contenedor.addWidget(NavigationToolbar2QT(self.canvas, self))
