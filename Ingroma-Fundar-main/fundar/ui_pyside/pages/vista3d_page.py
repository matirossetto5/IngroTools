"""Pestaña "Vista 3D" (PySide6): modelo 3D interactivo de la base, la columna/tronco,
el terreno y la malla de armadura. Migración de `fundar/ui/app.py::_build_3d`.

El dibujo es el mismo que usa el PDF (`fundar/reporte/dibujo3d.py`). Se redibuja con
cada resultado del estado compartido, usando los campos actuales (como la Tkinter:
funciona aunque el cálculo todavía no verifique) y la armadura/tronco del último
resultado si lo hay. La orientación de la cámara se conserva entre redibujos."""

from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...reporte.dibujo3d import dibujar_zapata_3d
from ..estado import EstadoFundacion
from ..modelo import excentricidad, valor

PANEL, BORDE, MUTED, TEXTO = "#ffffff", "#d3dae3", "#6b7280", "#1f2937"

# (etiqueta, azim, elev) en grados para `Axes3D.view_init`. "Superior" usa 89.9
# porque 90 exactos degeneran la proyección ortográfica.
VISTAS_3D = [
    ("Axonométrica", -60, 30), ("Superior", -90, 89.9), ("Frontal (x)", -90, 0),
    ("Lateral (y)", 0, 0), ("Posterior (x)", 90, 0),
]


class Visor3D(QWidget):
    """Lienzo 3D interactivo (rotar, zoom con rueda, vistas predefinidas). Lo usan la
    zapata aislada (`Vista3DPage`) y la base combinada; cada una dibuja sobre `ax`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)

        ayuda = QLabel("Arrastrá con el mouse para rotar · rueda para acercar/alejar "
                       "· botón derecho para desplazar")
        ayuda.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(ayuda)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Vistas:"))
        for etiqueta, azim, elev in VISTAS_3D:
            boton = QPushButton(etiqueta)
            boton.clicked.connect(lambda _=False, a=azim, e=elev: self.fijar_vista(a, e))
            fila.addWidget(boton)
        fila.addStretch()
        layout.addLayout(fila)

        self.figura = Figure(figsize=(6, 3.6), dpi=100, facecolor=PANEL)
        self.figura.subplots_adjust(left=0.02, right=0.98, top=0.92, bottom=0.02)
        self.canvas = FigureCanvasQTAgg(self.figura)
        # El eje 3D se crea DESPUÉS del canvas Qt: así la rotación con el mouse queda
        # conectada a este canvas (con otro canvas no rota).
        self.ax = self.figura.add_subplot(111, projection="3d")
        self.estilizar_ejes()
        self.ax.view_init(elev=30, azim=-60)
        self.canvas.mpl_connect("scroll_event", self._zoom)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(NavigationToolbar2QT(self.canvas, self))

    # ------------------------------------------------------------------ vista
    def fijar_vista(self, azim: float, elev: float) -> None:
        self.ax.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()

    def _zoom(self, event) -> None:
        """Rueda del mouse: acerca/aleja los límites de los tres ejes hacia su centro."""
        if event.button == "up":
            factor = 0.9
        elif event.button == "down":
            factor = 1 / 0.9
        else:
            return
        rangos = []
        for get_lim, set_lim in ((self.ax.get_xlim3d, self.ax.set_xlim3d),
                                 (self.ax.get_ylim3d, self.ax.set_ylim3d),
                                 (self.ax.get_zlim3d, self.ax.set_zlim3d)):
            lo, hi = get_lim()
            centro, medio = (lo + hi) / 2, (hi - lo) / 2 * factor
            set_lim(centro - medio, centro + medio)
            rangos.append(2 * medio)
        self.ax.set_box_aspect(rangos)
        self.canvas.draw_idle()

    def estilizar_ejes(self) -> None:
        """Quita el aspecto "caja gris" de mplot3d: paneles transparentes, sin grilla."""
        ax = self.ax
        ax.set_facecolor(PANEL)
        ax.grid(False)
        for eje in (ax.xaxis, ax.yaxis, ax.zaxis):
            eje.pane.set_facecolor((1, 1, 1, 0))
            eje.pane.set_edgecolor((1, 1, 1, 0))
            eje.line.set_color(BORDE)
            eje.label.set_color(MUTED)
        ax.tick_params(colors=MUTED, labelsize=8)

    def limpiar(self) -> tuple[float, float]:
        """Borra el dibujo conservando la cámara; devuelve (azim, elev) para restaurarla."""
        azim, elev = self.ax.azim, self.ax.elev
        self.ax.cla()
        self.estilizar_ejes()
        return azim, elev

    def terminar(self, azim: float, elev: float, titulo: str = "") -> None:
        ax = self.ax
        if titulo:
            ax.set_xlabel("x [m]")
            ax.set_ylabel("y [m]")
            ax.set_zlabel("z [m]")
            ax.set_title(titulo, fontsize=9, color=TEXTO, pad=0)
        ax.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()


class Vista3DPage(Visor3D):
    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        estado.resultado_cambiado.connect(self.redibujar)
        estado.datos_reemplazados.connect(self.redibujar)
        self.redibujar()

    # ---------------------------------------------------------------- dibujo
    def redibujar(self) -> None:
        campos, resultado = self._estado.campos, self._estado.resultado
        azim, elev = self.limpiar()

        L, B = valor(campos, "L", 2.6), valor(campos, "B", 2.6)
        h, Df = valor(campos, "h", 0.55), valor(campos, "Df", 1.2)
        bx, by = valor(campos, "bx", 0.4), valor(campos, "by", 0.4)
        if min(L, B, h, Df, bx, by) <= 0:
            self.terminar(azim, elev)
            return

        pos_x, pos_y = excentricidad(campos, L, B, bx, by)
        tronco = resultado.entrada.get("tronco") if resultado else None
        # `tronco_h` es la altura SOBRE el NTN (puede ser negativa); el dibujo la mide
        # desde el tope de la base, así que se suma el tramo enterrado (Df - h).
        tronco_h = valor(campos, "tronco_h", -0.15) + max(Df - h, 0.0)
        dibujar_zapata_3d(
            self.ax, L, B, h, Df, bx, by, pos_x=pos_x, pos_y=pos_y,
            arm=resultado.armaduras if resultado else None,
            recub=valor(campos, "recub", 0.075), cotas=True,
            tronco_h=tronco_h, tronco=tronco)
        self.terminar(azim, elev,
                      f"$L$={L:g} × $B$={B:g} × $h$={h:g} m  —  $D_f$={Df:g} m")
