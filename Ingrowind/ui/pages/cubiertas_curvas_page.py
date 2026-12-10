"""Pestaña «Cubiertas curvas» (PySide6): bóvedas (Fig. 2.4-3) y cúpulas de planta circular (Fig. 2.4-2), SPRFV
(CIRSOC 102-25, Art. 2.4.1). Usa `gui.ejecutar_cubiertas_curvas` (núcleo sin UI). Se recalcula sola al editar."""

from __future__ import annotations

import argparse
import logging
import math

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from gui.ejecutar_cubiertas_curvas import (
    MODOS,
    ErrorEntrada,
    ResultadoCurvas,
    calcular_resultados_curvas,
    generar_reporte_curvas,
)
from reportes import unidades as un
from reportes.escenas_tipologias import casos_curvas, escena_curvas

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.pagina import PaginaTipologia
from ..widgets.reporte import MemoriaGuiada
from ..widgets.seccion import nota

logger = logging.getLogger(__name__)

RETARDO_MS = 200
DEFECTOS = {
    "modo": "abovedada", "luz": "20", "flecha": "4", "altura_base": "6", "longitud": "", "g": "",
    **DEFECTOS_VIENTO,
}


def dibujar_curvas(fig, r: ResultadoCurvas | None) -> None:
    """Perfil de la cubierta con sus puntos/zonas y el Cp de cada uno (esquemático, no es la figura del reglamento)."""
    fig.clear()
    if r is None:
        fig.text(0.5, 0.5, "Datos incompletos o inválidos", ha="center", va="center", color="#6b7280")
        return
    a = r.args
    ax = fig.add_subplot(1, 1, 1)
    L, f, base = a.luz, a.flecha, a.altura_base
    rad = (L * L / 4 + f * f) / (2 * f)
    zc = base + f - rad
    xs = [i / 80 * L for i in range(81)]
    zs = [zc + math.sqrt(max(rad * rad - (x - L / 2) ** 2, 0.0)) for x in xs]
    ax.fill_between([-0.05 * L, 1.05 * L], [-0.05 * L] * 2, 0, color="#d9d9d9")
    ax.plot([0, 0, L, L], [0, base, base, 0], color="#555", lw=1.5) if base > 0 else None
    ax.plot(xs, zs, color="#33475b", lw=2.5)
    ax.annotate("viento", (-0.02 * L, base + f * 0.6), (-0.22 * L, base + f * 0.6),
                arrowprops=dict(arrowstyle="->", color="#555"), va="center", fontsize=9)
    if r.modo == "abovedada":
        n = [f_ for f_ in r.filas if f_.grupo.startswith("Viento normal")]
        for i, etiqueta in enumerate(("I", "II", "III")):
            u = (i + 0.5) / 3
            x = u * L
            z = zc + math.sqrt(max(rad * rad - (x - L / 2) ** 2, 0.0))
            ax.annotate(f"{etiqueta}\nCp {n[i].cp:+.2f}", (x, z), (x, z + 0.12 * (f + base) + 0.5),
                        ha="center", fontsize=8, arrowprops=dict(arrowstyle="-", color="#999"))
        ax.set_title(f"Corte — bóveda, r = f/B = {r.relacion:.3f} (viento normal a la cumbrera)", fontsize=10, loc="left")
    else:
        for x, z, etiqueta, cp in ((0, base, "A", None), (L / 2, base + f, "B", None), (L, base, "C", None)):
            filas = {"A": ("Caso A — barlovento", "θ = 0°"), "B": ("Caso A — barlovento", "θ = 90°"),
                     "C": ("Caso A — sotavento", "θ = 0°")}[etiqueta]
            fila = next((fl for fl in r.filas if fl.grupo == filas[0] and fl.zona.startswith(filas[1])), None)
            if fila is not None:
                ax.plot([x], [z], "o", color="#a15c00")
                ax.annotate(f"{etiqueta}\nCp {fila.cp:+.2f}", (x, z), (x, z + 0.15 * (f + base) + 0.5), ha="center",
                            fontsize=8, arrowprops=dict(arrowstyle="-", color="#999"))
        ax.set_title(f"Corte — cúpula, f/D = {r.relacion:.3f}, hD/D = {r.hd_d:.3f} (Caso A; Cp de los puntos A, B y C)",
                     fontsize=10, loc="left")
    ax.set_xlim(-0.25 * L, 1.1 * L)
    ax.set_ylim(-0.06 * L, (base + f) * 1.6 + 1)
    ax.set_aspect("equal", adjustable="datalim")
    ax.axis("off")
    fig.tight_layout()


class CubiertasCurvasPage(PaginaTipologia, FormularioBase):
    TITULO = "Cubiertas curvas — SPRFV (Figs. 2.4-2 y 2.4-3)"
    SUBTITULO = "Bóvedas y cúpulas de planta circular: presiones de diseño por zona. Se recalcula al editar."
    ARCHIVO = "memoria_cubiertas_curvas"
    TARJETAS = {
        "q": ("q de diseño", "Presión dinámica a la altura de referencia de la cubierta"),
        "rel": ("Relación f/L", "r = f/B (bóveda) o f/D (cúpula)"),
        "pmax": ("Presión máx.", "Mayor p neta positiva de todos los casos"),
        "pmin": ("Succión máx.", "Mayor p neta negativa de todos los casos"),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        self._build_formulario()
        self.armar_pagina(self._build_resultados(), self.reporte)
        self.restablecer(avisar=False)
        self.conectar_cambios(lambda *_: self._timer.start())
        self._campos["modo"].currentIndexChanged.connect(self._on_modo)
        self._on_modo()
        self.actualizar()

    def _build_formulario(self) -> None:
        geo = self.seccion("Geometría")
        geo.form.addRow("Tipo de cubierta", self._combo_claves("modo", MODOS))
        self._et_luz = QLabel("Luz B [m]")
        geo.form.addRow(self._et_luz, self._texto("luz"))
        geo.form.addRow("Flecha f [m]", self._texto("flecha"))
        self._et_base = QLabel("Altura de arranque [m]")
        geo.form.addRow(self._et_base, self._texto("altura_base"))
        self._et_long = QLabel("Longitud a lo largo de la cumbrera [m]")
        geo.form.addRow(self._et_long, self._texto("longitud"))
        self._nota_geo = nota("")
        geo.form.addRow(self._nota_geo)
        sitio = self.seccion("Viento y terreno")
        self.agregar_campos_sitio(sitio.form)
        cerr = self.seccion("Cerramiento")
        self.agregar_campos_cerramiento(cerr.form)
        rafaga = self.seccion("Factor de ráfaga", abierta=False)
        rafaga.form.addRow("Forzar G (vacío = 0,85)", self._texto("g"))
        rafaga.form.addRow(nota("Estructura rígida: G = 0,85 (Art. 1.9.1)."))

    def _on_modo(self) -> None:
        abovedada = self.valor("modo") == "abovedada"
        self._et_luz.setText("Luz B [m]" if abovedada else "Diámetro D [m]")
        self._et_base.setText("Altura de arranque [m]" if abovedada else "Altura de la base del domo hD [m]")
        self._et_long.setVisible(abovedada)
        self._campos["longitud"].setVisible(abovedada)
        self._nota_geo.setText(
            "q a la altura media h = arranque + f/2. Relación r = f/B entre 0 y 0,5. La longitud es opcional: recorta "
            "las franjas del viento paralelo." if abovedada else
            "q a la altura de la parte superior del domo hD + f. Vale para f/D entre 0,05 y 0,5 (nota 8, Fig. 2.4-2).")
        self.renumerar()

    def _build_resultados(self) -> QTabWidget:
        self.tabs = QTabWidget()
        self.resumen = QLabel("")
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.esquema = MplCanvas((8, 5.5))
        pag = QWidget()
        lp = QVBoxLayout(pag)
        lp.addWidget(self.resumen)
        lp.addWidget(self.esquema, 1)
        self.tabs.addTab(pag, "Esquema y presiones")
        self.reporte = MemoriaGuiada()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ------------------------------------------------------------ 3D y tarjetas
    def casos_3d(self, r) -> list[str]:
        return casos_curvas(r)

    def escena_3d(self, r, caso: str):
        return escena_curvas(r, caso)

    def paso_de_figura(self, caso: str) -> str:
        return "Presiones de diseño"

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        ps = [p for f in r.filas for p in (f.p_gcpi_pos, f.p_gcpi_neg)]
        return {
            "q": (f"{un.fmt(r.q, 3, signo=False)} {un.actual()}", f"a {r.h_q:.2f} m · G = {r.g:g}"),
            "rel": (f"{r.relacion:.3f}", "f/B" if r.modo == "abovedada" else f"f/D · hD/D = {r.hd_d:.2f}"),
            "pmax": (f"{un.fmt(max(ps), 2)} {un.actual()}", "presión (empuja)"),
            "pmin": (f"{un.fmt(min(ps), 2)} {un.actual()}", "succión (tira)"),
        }

    def armar_args(self) -> argparse.Namespace:
        return argparse.Namespace(
            modo=self.valor("modo"),
            luz=self._leer_float("luz", "Luz / diámetro"),
            flecha=self._leer_float("flecha", "Flecha f"),
            altura_base=self._leer_float("altura_base", "Altura de arranque"),
            longitud=self._leer_float_opcional("longitud", "Longitud") if self.valor("modo") == "abovedada" else None,
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            clasificacion=self.valor("clasificacion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            altura_abertura=self.altura_abertura(),
            categoria_riesgo=self.valor("categoria_riesgo"),
        )

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        self._on_clasificacion()
        if avisar:
            self.actualizar()

    def actualizar(self) -> None:
        """Recalcula con el formulario actual; datos inválidos se muestran como aviso, no como excepción."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo = calcular_resultados_curvas(args)
            reporte = generar_reporte_curvas(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Cubiertas curvas")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        ps = [p for f in r.filas for p in (f.p_gcpi_pos, f.p_gcpi_neg)]
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = (f"<b>{MODOS[r.modo]}</b> · q = {un.fmt(r.q, 3, signo=False)} {un.actual()} a {r.h_q:.2f} m · "
                 f"p máx. {un.fmt(max(ps), 2)} / mín. {un.fmt(min(ps), 2)} {un.actual()}")
        if r.avisos:
            texto += "<br><span style='color:#b45309'>" + " · ".join(r.avisos) + "</span>"
        self.resumen.setText(texto)
        dibujar_curvas(self.esquema.figura, r)
        self.esquema.redibujar()
        self.reporte.setPlainText(reporte)
        self.al_actualizar(r)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        dibujar_curvas(self.esquema.figura, None)
        self.esquema.redibujar()
        self.reporte.setPlainText(mensaje)
        self.al_actualizar(None)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de cubierta curva", "reporte_cubiertas_curvas.txt",
                                              "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
