"""Canvas de matplotlib para Qt con barra de herramientas (pan / zoom / home / guardar) y zoom
con la rueda del mouse. Los ejes 3D se rotan arrastrando (lo maneja matplotlib)."""

from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QVBoxLayout, QWidget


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


class MplCanvas(QWidget):
    def __init__(self, figsize: tuple[float, float] = (8, 4), parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.figura = Figure(figsize=figsize, dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figura)
        self.canvas.mpl_connect("scroll_event", zoom_con_rueda)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(NavigationToolbar2QT(self.canvas, self))

    def redibujar(self) -> None:
        self.canvas.draw_idle()
