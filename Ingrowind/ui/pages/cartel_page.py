"""Pestaña «Cartel» (PySide6): carteles libres llenos y paredes libres llenas, SPRFV
(CIRSOC 102-25, Art. 4.4.1, Fig. 4.4-1). Usa `gui.ejecutar_cartel` (núcleo sin UI).

Se recalcula sola al editar: fuerza de los Casos A/B, fuerzas por franja del Caso C y un
esquema del cartel con las franjas."""

from __future__ import annotations

import argparse
import logging

from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_cartel import (
    ErrorEntrada,
    ResultadoCartel,
    calcular_resultados_cartel,
    generar_reporte_cartel,
)

from gui.ejecutar_cartel_2005 import (
    TIPOS_2005,
    calcular_resultados_cartel_2005,
    generar_reporte_cartel_2005,
    generar_reporte_comparacion_cartel,
)
from reportes.escenas_tipologias import casos_cartel, escena_cartel

from reportes import unidades as un
from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.pagina import PaginaTipologia
from ..widgets.reporte import ReporteTexto
from ..widgets.seccion import nota

logger = logging.getLogger(__name__)

RETARDO_MS = 200
NORMAS = {"CIRSOC 102-25": "2025", "CIRSOC 102-2005": "2005"}
DEFECTOS = {
    "ancho": "12", "alto": "3", "altura": "8", "solidez": "", "espesor": "", "g": "", "norma": "CIRSOC 102-25", "v_2005": "",
    "tipo": TIPOS_2005["lleno"], "elementos": "Caras planas", "diametro": "", "diagonal": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k not in ("altura_abertura", "clasificacion")},
}
COLORES_FRANJA = ["#f4b6b6", "#f7cfa6", "#f6e3a1", "#cfe5b0", "#b4dcd0", "#b9d0ea", "#cdc3e6"]


def dibujar_cartel(fig, r: ResultadoCartel | None) -> None:
    """Esquema: elevación (B × s a la altura h) y planta con las franjas del Caso C."""
    fig.clear()
    if r is None:
        fig.text(0.5, 0.5, "Datos incompletos o inválidos", ha="center", va="center", color="#6b7280")
        return
    B, s, h = r.args.ancho, r.args.alto, r.args.altura
    ax = fig.add_subplot(2, 1, 1)
    ax.set_title("Elevación", fontsize=10, loc="left")
    ax.fill_between([-0.05 * B, 1.05 * B], [-0.04 * h] * 2, 0, color="#d9d9d9")
    ax.plot([-0.05 * B, 1.05 * B], [0, 0], color="#555", lw=1)
    ax.plot([B / 2, B / 2], [0, h - s], color="#555", lw=3)                 # poste simbólico
    ax.fill([0, B, B, 0], [h - s, h - s, h, h], color="#9bb7d4", ec="#33475b")
    ax.annotate("", (-0.03 * B, h), (-0.03 * B, 0), arrowprops=dict(arrowstyle="<->", color="#a15c00"))
    ax.text(-0.04 * B, h / 2, f"h = {h:g} m", rotation=90, va="center", ha="right", color="#a15c00", fontsize=9)
    ax.text(B / 2, h + 0.02 * h, f"B = {B:g} m   ·   s = {s:g} m", ha="center", va="bottom", fontsize=9)
    ax.set_xlim(-0.12 * B, 1.08 * B)
    ax.set_ylim(-0.06 * h, h * 1.15)
    ax.set_aspect("equal", adjustable="datalim")
    ax.axis("off")

    ax2 = fig.add_subplot(2, 1, 2)
    ax2.set_title("Caso C — franjas desde el borde de barlovento (viento →)", fontsize=10, loc="left")
    if r.caso_c:
        for i, f in enumerate(r.caso_c):
            ax2.barh(0, f.x_hasta_m - f.x_desde_m, left=f.x_desde_m, height=0.6,
                     color=COLORES_FRANJA[i % len(COLORES_FRANJA)], ec="#33475b")
            ax2.text((f.x_desde_m + f.x_hasta_m) / 2, 0, f"{f.region}\nCf {f.cf:.2f}", ha="center",
                     va="center", fontsize=7)
        ax2.annotate("viento", (0, -0.55), (-0.1 * B, -0.55), arrowprops=dict(arrowstyle="->"),
                     va="center", fontsize=8)
        ax2.set_xlim(-0.12 * B, B * 1.02)
        ax2.set_ylim(-0.9, 0.9)
    else:
        ax2.text(0.5, 0.5, r.caso_c_nota or "No aplica (B/s < 2)", ha="center", va="center", wrap=True,
                 transform=ax2.transAxes, color="#6b7280", fontsize=9)
    ax2.axis("off")
    fig.tight_layout()


class CartelPage(PaginaTipologia, FormularioBase):
    TITULO = "Cartel / pared libre — SPRFV (Art. 4.4.1)"
    SUBTITULO = "Carteles y paredes libres llenas: fuerza de los Casos A, B y C (Fig. 4.4-1). Se recalcula al editar."
    ARCHIVO = "memoria_cartel"
    TARJETAS = {
        "f": ("F Casos A y B", "Fuerza resultante F = qh·G·Cf·As (Art. 4.4.1)"),
        "cf": ("Cf de diseño", "Coeficiente de fuerza neta (Fig. 4.4-1)"),
        "qh": ("qh", "Presión dinámica a la altura h"),
        "c": ("Caso C", "Mayor fuerza por franja (obligatorio si B/s ≥ 2)"),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo = None
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        self._build_formulario()
        self.armar_pagina(self._build_resultados(), self.reporte)
        i = self.tabs.indexOf(self.reporte)       # la memoria de cálculo va siempre al final
        if 0 <= i < self.tabs.count() - 1:
            self.tabs.tabBar().moveTab(i, self.tabs.count() - 1)
        self.restablecer(avisar=False)
        self.conectar_cambios(lambda *_: self._timer.start())
        self.actualizar()

    def _build_formulario(self) -> None:
        geo = self.seccion("Cartel")
        geo.form.addRow("Ancho B [m]", self._texto("ancho"))
        geo.form.addRow("Dimensión vertical s [m]", self._texto("alto"))
        geo.form.addRow("Altura h del borde superior [m]", self._texto("altura"))
        geo.form.addRow("Solidez ε (vacío = lleno)", self._texto("solidez"))
        geo.form.addRow("Espesor t, 2 caras (vacío = no)", self._texto("espesor"))
        geo.form.addRow("Tipo de estructura (solo 2005)", self._combo("tipo", list(TIPOS_2005.values())))
        geo.form.addRow("Elementos (abiertos / torres, 2005)", self._combo("elementos", ["Caras planas", "Circulares"]))
        geo.form.addRow("Diámetro D de los elementos [m] (2005)", self._texto("diametro"))
        geo.form.addRow(self._check("diagonal", "Viento en la diagonal (torre cuadrada, 2005)"))
        geo.form.addRow(nota("2005, abiertos y torres: la solidez ε es obligatoria (Tabla 12: 0 a 0,70) y B × s es el área de "
                             "una cara; en carteles llenos (Tabla 11) solo se usa si hay aberturas < 30 %."))
        geo.form.addRow(nota("Solidez entre 0,70 y 1,00 (Nota 1 de la Fig. 4.4-1); el espesor solo para carteles "
                             "de dos caras cerradas (Nota 2)."))
        sitio = self.seccion("Viento y terreno")
        self.agregar_campos_sitio(sitio.form)
        self._campos["exposicion"].addItem("A")  # solo existe en la edición 2005 (Art. 5.6.1)
        sitio.form.insertRow(0, "Norma de cálculo", self._combo("norma", list(NORMAS)))
        sitio.form.insertRow(1, nota("«CIRSOC 102-2005» usa la Tabla 11 y qz al baricentro (Art. 5.13, Ec. 20); la pestaña "
                                     "«Comparación 2005 / 2025» muestra las dos. La categoría de riesgo fija I (2005)."))
        sitio.form.insertRow(2, "V según la edición 2005 [m/s] (vacío = igual a V)", self._texto("v_2005"))
        rafaga = self.seccion("Factor de ráfaga", abierta=False)
        rafaga.form.addRow("Forzar G (vacío = 0,85)", self._texto("g"))
        rafaga.form.addRow(nota("Estructura rígida: G = 0,85 (Art. 2.9.1)."))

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
        self.tabs.addTab(pag, "Esquema y fuerzas")

        self.reporte = ReporteTexto()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        self.comparacion = ReporteTexto()
        self.comparacion.poner_citas_activas(False)
        self.tabs.addTab(self.comparacion, "Comparación 2005 / 2025")
        return self.tabs

    # ------------------------------------------------------------ 3D y tarjetas
    def casos_3d(self, r) -> list[str]:
        return casos_cartel(r)

    def escena_3d(self, r, caso: str):
        return escena_cartel(r, caso)

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        c = ("no aplica", f"B/s = {r.b_s:.1f} < 2")
        if r.caso_c:
            mayor = max(r.caso_c, key=lambda f: f.fuerza_n)
            c = (f"{mayor.fuerza_n / 1000:.2f} kN", f"franja {mayor.region} · B/s = {r.b_s:.1f}")
        elif r.caso_c_nota:
            c = ("ver memoria", "no definido para este B/s")
        return {
            "f": (f"{r.fuerza_ab_n / 1000:.2f} kN", f"Caso B: e = {r.excentricidad_m:.2f} m"),
            "cf": (f"{r.cf_diseno:.2f}", "Fig. 4.4-1"),
            "qh": (f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}", f"{r.qh:.0f} N/m²"),
            "c": c,
        }

    def armar_args(self) -> argparse.Namespace:
        return argparse.Namespace(
            ancho=self._leer_float("ancho", "Ancho del cartel B"),
            alto=self._leer_float("alto", "Dimensión vertical s"),
            altura=self._leer_float("altura", "Altura h"),
            solidez=self._leer_float_opcional("solidez", "Solidez ε"),
            espesor=self._leer_float_opcional("espesor", "Espesor t"),
            tipo=next(k for k, v in TIPOS_2005.items() if v == self.valor("tipo")),
            elementos="circulares" if self.valor("elementos") == "Circulares" else "planos",
            diametro=self._leer_float_opcional("diametro", "Diámetro D"),
            diagonal=self.marcado("diagonal"),
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            categoria_riesgo=self.valor("categoria_riesgo"),
            v_2005=self._leer_float_opcional("v_2005", "V según la edición 2005"),
        )

    def norma(self) -> str:
        return NORMAS.get(self.valor("norma"), "2025")

    def _calcular(self, args: argparse.Namespace):
        """(resultado, reporte) de la edición elegida; la exposición A solo existe en la 2005."""
        if self.norma() == "2005":
            return calcular_resultados_cartel_2005(args), generar_reporte_cartel_2005(args)
        if args.exposicion == "A":
            raise ErrorEntrada("La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D).",
                               "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005.")
        return calcular_resultados_cartel(args), generar_reporte_cartel(args)

    def exportar_pdf(self) -> None:
        if self.norma() == "2005":
            QMessageBox.information(self, "Exportar PDF", "La memoria en PDF todavía está disponible solo para CIRSOC 102-25. "
                                    "Con la edición 2005 usá la pestaña de memoria (texto).")
            return
        super().exportar_pdf()
    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    def actualizar(self) -> None:
        """Recalcula con el formulario actual; datos inválidos se muestran como aviso, no como excepción."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo, reporte = self._calcular(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Cartel")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        self.reporte.poner_citas_activas(r.norma == "2025" if hasattr(r, "norma") else True)
        try:
            self.comparacion.setPlainText(generar_reporte_comparacion_cartel(args))
        except ErrorEntrada as exc:
            self.comparacion.setPlainText(f"No se puede comparar: {self.mensaje_error(exc).replace(chr(10) * 2, ' ')}")
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = (f"<b>F = {r.fuerza_ab_n / 1000:.2f} kN</b> ({"Casos I y II" if getattr(r, "norma", "2025") == "2005" else "Casos A y B"}, Cf = {r.cf_diseno:.2f}, "
                 f"qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}) · excentricidad Caso B e = {r.excentricidad_m:.2f} m")
        if r.caso_c:
            mayor = max(r.caso_c, key=lambda f: f.fuerza_n)
            texto += f"<br>Caso C obligatorio (B/s = {r.b_s:.1f}): mayor franja {mayor.region} = {mayor.fuerza_n / 1000:.2f} kN"
        elif r.caso_c_nota:
            texto += ("<br><span style='color:#b45309'>" + ("La 2005 no tiene Caso C." if getattr(r, "norma", "2025") == "2005"
                                                           else "Caso C no definido para este B/s (ver reporte).") + "</span>")
        self.resumen.setText(texto)
        dibujar_cartel(self.esquema.figura, r)
        self.esquema.redibujar()
        self.reporte.setPlainText(reporte)
        self.al_actualizar(r)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        self.comparacion.setPlainText("No se puede comparar todavía: " + mensaje.replace("\n", " "))
        dibujar_cartel(self.esquema.figura, None)
        self.esquema.redibujar()
        self.reporte.setPlainText(mensaje)
        self.al_actualizar(None)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de cartel", "reporte_cartel.txt",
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
