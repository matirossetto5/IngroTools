"""Visor de esquemas de la fundación (planta, cortes, tronco, diagramas).

Incrusta las MISMAS figuras que se imprimen en el PDF (`fundar/reporte/esquemas.py`,
matplotlib), así pantalla e informe no pueden divergir. Zoom, desplazamiento y
guardado vienen de la barra de herramientas de matplotlib. Sin resultado (datos
incompletos o sin calcular) muestra el motivo en vez de un dibujo.

- `VisorFiguras`: visor genérico; recibe la lista de vistas y se le pasa el
  resultado con `mostrar(resultado, mensaje)`. Lo usa también la base combinada.
- `EsquemasWidget`: visor de la zapata aislada, enganchado al estado compartido."""

from __future__ import annotations

import warnings

from collections.abc import Callable
from typing import NamedTuple

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..reporte import esquemas as esq
from .estado import EstadoFundacion


def _siempre(_resultado) -> bool:
    return True


class Vista(NamedTuple):
    clave: str
    etiqueta: str
    figura: Callable[[object], Figure | None]
    # Si la vista tiene sentido para este resultado (p. ej. el tronco solo si está armado).
    disponible: Callable[[object], bool] = _siempre


def _tronco_armado(rz) -> bool:
    tronco = rz.entrada.get("tronco")
    return tronco is not None and tronco.n_barras_long > 0


def _algun_tronco_armado(rc) -> bool:
    return any(t is not None and t.n_barras_long > 0 for t in (rc.entrada.get("troncos") or []))


VISTAS_ZAPATA = (
    Vista("planta", "Planta", esq.fig_planta),
    Vista("corte_x", "Corte X-X", lambda r: esq.fig_corte(r, "x")),
    Vista("corte_y", "Corte Y-Y", lambda r: esq.fig_corte(r, "y")),
    Vista("tronco_seccion", "Tronco: sección", esq.fig_tronco_seccion, _tronco_armado),
    Vista("tronco_x", "Tronco: corte X-X", lambda r: esq.fig_tronco_elevacion(r, "x"), _tronco_armado),
    Vista("tronco_y", "Tronco: corte Y-Y", lambda r: esq.fig_tronco_elevacion(r, "y"), _tronco_armado),
)

VISTAS_COMBINADA = (
    Vista("planta", "Planta", esq.fig_planta_combinada),
    Vista("corte_x", "Corte X-X", lambda r: esq.fig_corte_combinada(r, "x")),
    Vista("corte_y", "Corte Y-Y", lambda r: esq.fig_corte_combinada(r, "y")),
    Vista("diagramas", "Diagramas V / M", esq.fig_diagramas_combinada),
    Vista("tronco_seccion", "Troncos: sección", esq.fig_tronco_seccion_combinada, _algun_tronco_armado),
    Vista("tronco_x", "Troncos: corte X-X",
          lambda r: esq.fig_tronco_elevacion_combinada(r, "x"), _algun_tronco_armado),
    Vista("tronco_y", "Troncos: corte Y-Y",
          lambda r: esq.fig_tronco_elevacion_combinada(r, "y"), _algun_tronco_armado),
)


class VisorFiguras(QWidget):
    """Botonera de vistas + figura matplotlib con su barra de herramientas."""

    def __init__(self, vistas, parent: QWidget | None = None,
                 mensaje_vacio: str = "Se completa al calcular.") -> None:
        super().__init__(parent)
        self._vistas = {v.clave: v for v in vistas}
        self._vista = vistas[0].clave
        self._resultado = None
        self._mensaje = ""
        self._mensaje_vacio = mensaje_vacio
        self.canvas: FigureCanvasQTAgg | None = None

        layout = QVBoxLayout(self)
        fila = QHBoxLayout()
        self._botones: dict[str, QPushButton] = {}
        grupo = QButtonGroup(self)
        grupo.setExclusive(True)
        for v in vistas:
            boton = QPushButton(v.etiqueta)
            boton.setCheckable(True)
            boton.setChecked(v.clave == self._vista)
            boton.clicked.connect(lambda _=False, k=v.clave: self.set_vista(k))
            grupo.addButton(boton)
            self._botones[v.clave] = boton
            fila.addWidget(boton)
        fila.addStretch()
        layout.addLayout(fila)

        self._contenedor = QVBoxLayout()
        layout.addLayout(self._contenedor, 1)

    @property
    def vista(self) -> str:
        return self._vista

    def vistas_disponibles(self) -> list[str]:
        return [k for k, b in self._botones.items() if not b.isHidden()]

    def set_vista(self, clave: str) -> None:
        self._vista = clave
        self._botones[clave].setChecked(True)
        self.redibujar()

    def mostrar(self, resultado, mensaje: str = "") -> None:
        self._resultado, self._mensaje = resultado, mensaje
        self.redibujar()

    def _vaciar(self) -> None:
        while (item := self._contenedor.takeAt(0)) is not None:
            if item.widget() is not None:
                item.widget().deleteLater()
        self.canvas = None

    def _aviso(self, texto: str) -> None:
        etiqueta = QLabel(texto)
        etiqueta.setWordWrap(True)
        etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setStyleSheet("color: #6b7280; font-style: italic;")
        self._contenedor.addWidget(etiqueta)

    def _actualizar_botones(self) -> None:
        r = self._resultado
        for clave, boton in self._botones.items():
            disponible = self._vistas[clave].disponible
            # Sin resultado no se sabe si hay tronco armado: solo se muestran las fijas.
            boton.setHidden(not disponible(r) if r is not None else disponible is not _siempre)
        if self._botones[self._vista].isHidden():       # la vista elegida dejó de existir
            self._vista = next(iter(self._vistas))
            self._botones[self._vista].setChecked(True)

    def redibujar(self) -> None:
        self._vaciar()
        self._actualizar_botones()
        r = self._resultado
        if r is None:
            self._aviso(self._mensaje or self._mensaje_vacio)
            return
        try:
            figura = self._vistas[self._vista].figura(r)
        except Exception as exc:  # noqa: BLE001 -- un dibujo que falla no tumba la ventana
            self._aviso(f"No se pudo dibujar esta vista: {exc}")
            return
        if figura is None:
            self._aviso("No hay nada que dibujar en esta vista.")
            return
        with warnings.catch_warnings():    # las figuras 3D/gridspec avisan; ya vienen ajustadas
            warnings.simplefilter("ignore", UserWarning)
            try:
                figura.tight_layout()
            except ValueError:      # figura sin espacio útil (ventana mínima)
                pass
        self.canvas = FigureCanvasQTAgg(figura)
        self._contenedor.addWidget(self.canvas, 1)
        self._contenedor.addWidget(NavigationToolbar2QT(self.canvas, self))


class EsquemasWidget(VisorFiguras):
    """Esquemas de la zapata aislada, redibujados con cada resultado del estado compartido."""

    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(VISTAS_ZAPATA, parent)
        self._estado = estado
        estado.resultado_cambiado.connect(self._sincronizar)
        self._sincronizar()

    def _sincronizar(self) -> None:
        self.mostrar(self._estado.resultado, self._estado.mensaje)
