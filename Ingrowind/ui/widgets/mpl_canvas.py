"""Canvas de matplotlib para Qt con barra de herramientas (pan / zoom / home / guardar) y zoom
con la rueda del mouse.

Navegación 3D: botón izquierdo rota, derecho desplaza (pan), central y rueda hacen zoom,
doble clic restablece la vista; la botonera ofrece vistas predefinidas (isométrica, planta,
frontal, lateral)."""

from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

# (texto, elevación, azimut) de las vistas predefinidas del 3D.
VISTAS_3D = (
    ("Isométrica", 22.0, -60.0),
    ("Planta", 90.0, -90.0),
    ("Frontal", 0.0, -90.0),
    ("Lateral", 0.0, 0.0),
)


def zoom_con_rueda(event) -> None:
    eje = event.inaxes
    if eje is None:
        return
    factor = 0.9 if event.button == "up" else 1.1
    try:
        for get, set_ in ((eje.get_xlim, eje.set_xlim), (eje.get_ylim, eje.set_ylim),
                          *(((eje.get_zlim, eje.set_zlim),) if hasattr(eje, "get_zlim") else ())):
            lo, hi = get()
            c = (lo + hi) / 2
            set_(c - (hi - lo) / 2 * factor, c + (hi - lo) / 2 * factor)
    except (ValueError, AttributeError):
        return
    eje.figure.canvas.draw_idle()


def ejes_3d(figura) -> list:
    return [e for e in figura.axes if hasattr(e, "get_zlim")]


def _guardar_vista_inicial(eje) -> None:
    # El encuadre inicial siempre usa la vista isométrica, aunque el usuario ya haya rotado.
    eje._ingro_home = (eje.get_xlim(), eje.get_ylim(), eje.get_zlim(), VISTAS_3D[0][1], VISTAS_3D[0][2])


def restablecer_vista_3d(eje) -> None:
    home = getattr(eje, "_ingro_home", None)
    if home is None:
        return
    xlim, ylim, zlim, elev, azim = home
    eje.set_xlim(*xlim)
    eje.set_ylim(*ylim)
    eje.set_zlim(*zlim)
    eje.view_init(elev=elev, azim=azim)


class MplCanvas(QWidget):
    def __init__(self, figsize: tuple[float, float] = (8, 4), parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.figura = Figure(figsize=figsize, dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figura)
        self.canvas.mpl_connect("scroll_event", zoom_con_rueda)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas, 1)
        barra = QHBoxLayout()
        barra.setContentsMargins(0, 0, 0, 0)
        barra.addWidget(NavigationToolbar2QT(self.canvas, self), 1)
        self._botones_3d: list[QPushButton] = []
        for texto, elev, azim in VISTAS_3D:
            boton = QPushButton(texto)
            boton.setToolTip(f"Vista 3D: {texto.lower()}")
            boton.clicked.connect(lambda _=False, e=elev, a=azim: self.vista_3d(e, a))
            barra.addWidget(boton)
            self._botones_3d.append(boton)
        boton = QPushButton("Restablecer")
        boton.setToolTip("Vuelve al encuadre inicial del 3D (también: doble clic sobre el 3D)")
        boton.clicked.connect(self.restablecer_3d)
        barra.addWidget(boton)
        self._botones_3d.append(boton)
        layout.addLayout(barra)
        self.canvas.mpl_connect("button_press_event", self._doble_clic)

    def vista_3d(self, elev: float, azim: float) -> None:
        for eje in ejes_3d(self.figura):
            eje.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()

    def restablecer_3d(self) -> None:
        for eje in ejes_3d(self.figura):
            restablecer_vista_3d(eje)
        self.canvas.draw_idle()

    def _doble_clic(self, event) -> None:
        if event.dblclick and event.inaxes is not None and hasattr(event.inaxes, "get_zlim"):
            restablecer_vista_3d(event.inaxes)
            self.canvas.draw_idle()

    def redibujar(self) -> None:
        ejes = ejes_3d(self.figura)
        for eje in ejes:
            if not hasattr(eje, "_ingro_home"):
                _guardar_vista_inicial(eje)
            # Izquierdo rota, derecho desplaza, central hace zoom (matplotlib >= 3.7).
            try:
                eje.mouse_init(rotate_btn=1, pan_btn=3, zoom_btn=2)
            except TypeError:
                pass
        for boton in self._botones_3d:
            boton.setVisible(bool(ejes))
        self.canvas.draw_idle()
