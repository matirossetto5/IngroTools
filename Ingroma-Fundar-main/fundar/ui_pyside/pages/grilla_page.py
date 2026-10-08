"""Plano de fundaciones (grilla de ejes de replanteo) del proyecto, PySide6.

Migración de `fundar/ui/proyectos.py::PanelGrilla`. Se ingresan las separaciones entre
ejes (X: A, B, C…; Y: 1, 2, 3…) y, con un clic en cada intersección, se le asigna una de
las fundaciones del proyecto. Dibuja con `reporte.grilla.dibujar_grilla` (el mismo del
informe) sobre un canvas matplotlib, con zoom (rueda / botones) y paneo (arrastrar). La
`Grilla` se modifica in situ (es la misma instancia de `proyecto.grilla`)."""

from __future__ import annotations

from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.proyecto import Grilla, etiqueta_eje_x, etiqueta_eje_y
from ...reporte.grilla import dibujar_grilla

MUTED = "#6b7280"


def parsear_separaciones(texto: str) -> list[float]:
    """Convierte «4, 5, 4» (coma, punto y coma o espacios) en [4.0, 5.0, 4.0].
    Ignora tokens no numéricos y valores <= 0."""
    seps: list[float] = []
    for token in texto.replace(";", " ").replace(",", " ").split():
        try:
            valor = float(token)
        except ValueError:
            continue
        if valor > 0:
            seps.append(valor)
    return seps


def fmt_separaciones(seps: list[float]) -> str:
    return ", ".join(f"{s:g}" for s in seps)


class PanelGrilla(QWidget):
    def __init__(self, grilla: Grilla, get_nombres, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grilla = grilla
        self._get_nombres = get_nombres          # () -> list[str] (fundaciones)
        self._xs: list[float] = []
        self._ys: list[float] = []
        # Vista actual (zoom/paneo) como (x0, x1, y0, y1); None = ajustar al plano completo.
        self._vista: tuple[float, float, float, float] | None = None
        self._pan: dict | None = None
        self._construir()

    # interfaz mínima común a los paneles (no-op acá)
    def set_meta_proyecto(self, meta: dict) -> None:
        pass

    def _construir(self) -> None:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure

        layout = QVBoxLayout(self)
        titulo = QLabel("<b style='font-size:15px'>Plano de fundaciones</b>")
        layout.addWidget(titulo)
        ayuda = QLabel(
            "Ingresá las separaciones entre ejes (en metros, separadas por comas). Los ejes "
            "se rotulan A, B, C… en X y 1, 2, 3… en Y. Hacé clic en una intersección para "
            "asignarle una fundación.")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(ayuda)

        ctr = QGridLayout()
        ctr.addWidget(QLabel("Separaciones X (ejes A, B, C…):"), 0, 0)
        self.edit_x = QLineEdit(fmt_separaciones(self._grilla.sep_x))
        ctr.addWidget(self.edit_x, 0, 1)
        ctr.addWidget(QLabel("Separaciones Y (ejes 1, 2, 3…):"), 1, 0)
        self.edit_y = QLineEdit(fmt_separaciones(self._grilla.sep_y))
        ctr.addWidget(self.edit_y, 1, 1)
        actualizar = QPushButton("Actualizar grilla")
        actualizar.clicked.connect(self._actualizar_ejes)
        ctr.addWidget(actualizar, 0, 2, 2, 1)
        ctr.setColumnStretch(1, 1)
        layout.addLayout(ctr)

        barra = QHBoxLayout()
        barra.addWidget(QLabel("Vista:"))
        for texto, accion in (("Acercar +", lambda: self._zoom(0.8)),
                              ("Alejar −", lambda: self._zoom(1.25)),
                              ("Ajustar", self._ajustar_vista)):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            barra.addWidget(boton)
        nota = QLabel("(rueda del mouse para acercar/alejar, arrastrar para desplazar)")
        nota.setStyleSheet(f"color: {MUTED};")
        barra.addWidget(nota)
        barra.addStretch()
        layout.addLayout(barra)

        self._fig = Figure(figsize=(7.4, 5.0), dpi=100, facecolor="white")
        self._ax = self._fig.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self._fig)
        layout.addWidget(self.canvas, 1)
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)

        self.lbl_conteo = QLabel("")
        self.lbl_conteo.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(self.lbl_conteo)
        self._redibujar()

    # --------------------------------------------------------- edición de ejes
    def _actualizar_ejes(self) -> None:
        self._grilla.sep_x = parsear_separaciones(self.edit_x.text())
        self._grilla.sep_y = parsear_separaciones(self.edit_y.text())
        self.edit_x.setText(fmt_separaciones(self._grilla.sep_x))
        self.edit_y.setText(fmt_separaciones(self._grilla.sep_y))
        self._grilla.podar()     # descarta nudos de ejes que ya no existen
        self._vista = None       # cambió la geometría: reajustar la vista
        self._redibujar()

    def refrescar(self) -> None:
        """Re-lee separaciones y fundaciones y redibuja (al mostrar el panel, p. ej. tras
        agregar/renombrar/eliminar fundaciones)."""
        self.edit_x.setText(fmt_separaciones(self._grilla.sep_x))
        self.edit_y.setText(fmt_separaciones(self._grilla.sep_y))
        self._redibujar()

    # -------------------------------------------------------- dibujo e interacción
    def _redibujar(self, ajustar_layout: bool = True) -> None:
        nombres = self._get_nombres()
        self._xs = self._grilla.posiciones_x()
        self._ys = self._grilla.posiciones_y()
        # Se pasa la vista (zoom/paneo) para que rótulos, cotas y marcadores se anclen a los
        # bordes visibles y no crezcan con el zoom; None encuadra el plano completo.
        dibujar_grilla(self._ax, self._grilla, nombres, con_leyenda=True, vista=self._vista)
        if ajustar_layout:           # costoso: en zoom/paneo no hace falta
            self._fig.tight_layout()
        self.canvas.draw_idle()
        self._actualizar_conteo(nombres)

    def _ajustar_vista(self) -> None:
        self._vista = None
        self._redibujar()

    def _zoom(self, factor: float, cx: float | None = None, cy: float | None = None) -> None:
        """Escala la vista por `factor` (<1 acerca, >1 aleja) alrededor de (cx, cy) en
        coordenadas de datos; sin ellas, usa el centro."""
        x0, x1 = self._ax.get_xlim()
        y0, y1 = self._ax.get_ylim()
        cx = (x0 + x1) / 2 if cx is None else cx
        cy = (y0 + y1) / 2 if cy is None else cy
        self._vista = (cx - (cx - x0) * factor, cx + (x1 - cx) * factor,
                       cy - (cy - y0) * factor, cy + (y1 - cy) * factor)
        self._redibujar(ajustar_layout=False)

    def _on_scroll(self, event) -> None:
        if event.inaxes is not self._ax or event.xdata is None:
            return
        self._zoom(0.83 if event.button == "up" else 1.2, event.xdata, event.ydata)

    def _actualizar_conteo(self, nombres) -> None:
        conteo = self._grilla.conteo(set(nombres))
        if not conteo:
            self.lbl_conteo.setText("Cómputo: (todavía no hay fundaciones asignadas)")
            return
        partes = [f"{n} ×{c}" for n, c in conteo.items()]
        self.lbl_conteo.setText(
            "Cómputo:  " + "    ".join(partes) + f"    —    Total: {sum(conteo.values())}")

    def _nudo_mas_cercano(self, xd: float, yd: float):
        """Índice (i, j) del nudo más cercano a (xd, yd), o None si el clic quedó lejos."""
        if not self._xs or not self._ys:
            return None
        i = min(range(len(self._xs)), key=lambda k: abs(self._xs[k] - xd))
        j = min(range(len(self._ys)), key=lambda k: abs(self._ys[k] - yd))
        seps = [s for s in (self._grilla.sep_x + self._grilla.sep_y) if s > 0]
        tol = (min(seps) / 2) if seps else 1.0
        if abs(self._xs[i] - xd) <= tol and abs(self._ys[j] - yd) <= tol:
            return i, j
        return None

    def _on_press(self, event) -> None:
        if event.inaxes is not self._ax or event.xdata is None:
            self._pan = None
            return
        self._pan = {
            "x_px": event.x, "y_px": event.y,
            "xlim": self._ax.get_xlim(), "ylim": self._ax.get_ylim(),
            "movido": False, "boton": event.button,
            "nudo": self._nudo_mas_cercano(event.xdata, event.ydata),
        }

    def _on_motion(self, event) -> None:
        """Arrastre: desplaza la vista una vez superado un umbral mínimo (para no
        confundirlo con un clic)."""
        if self._pan is None or event.x is None or event.y is None:
            return
        dx_px = event.x - self._pan["x_px"]
        dy_px = event.y - self._pan["y_px"]
        if not self._pan["movido"]:
            if abs(dx_px) < 3 and abs(dy_px) < 3:
                return
            self._pan["movido"] = True
        bbox = self._ax.get_window_extent()
        if not bbox.width or not bbox.height:
            return
        x0, x1 = self._pan["xlim"]
        y0, y1 = self._pan["ylim"]
        x_por_px = (x1 - x0) / bbox.width
        y_por_px = (y1 - y0) / bbox.height
        self._vista = (x0 - dx_px * x_por_px, x1 - dx_px * x_por_px,
                       y0 - dy_px * y_por_px, y1 - dy_px * y_por_px)
        self._redibujar(ajustar_layout=False)

    def _on_release(self, event) -> None:
        """Sin arrastre es un clic: abre el menú para asignar fundación al nudo."""
        pan, self._pan = self._pan, None
        if pan is None or pan["movido"] or pan["boton"] != 1 or pan["nudo"] is None:
            return
        self.construir_menu(pan["nudo"]).exec(QCursor.pos())

    def construir_menu(self, nudo) -> QMenu:
        i, j = nudo
        nombres = self._get_nombres()
        actual = self._grilla.asignada(i, j)
        menu = QMenu(self)
        menu.addAction(f"Eje {etiqueta_eje_x(i)}-{etiqueta_eje_y(j)}").setEnabled(False)
        menu.addSeparator()
        if not nombres:
            menu.addAction("(el proyecto no tiene fundaciones)").setEnabled(False)
        for nombre in nombres:
            accion = menu.addAction(("✓ " if nombre == actual else "    ") + nombre)
            accion.triggered.connect(lambda _=False, n=nombre: self._asignar(i, j, n))
        menu.addSeparator()
        menu.addAction("Quitar asignación").triggered.connect(
            lambda _=False: self._asignar(i, j, None))
        return menu

    def _asignar(self, i, j, nombre) -> None:
        self._grilla.asignar(i, j, nombre)
        self._redibujar()
