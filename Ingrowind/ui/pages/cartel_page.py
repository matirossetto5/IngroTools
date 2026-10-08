"""Pestaña «Cartel» (PySide6): carteles libres llenos y paredes libres llenas, SPRFV
(CIRSOC 102-25, Art. 4.4.1, Fig. 4.4-1). Usa `gui.ejecutar_cartel` (núcleo sin UI).

Se recalcula sola al editar: fuerza de los Casos A/B, fuerzas por franja del Caso C y un
esquema del cartel con las franjas."""

from __future__ import annotations

import argparse
import logging

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QHBoxLayout,
)

from gui.ejecutar_cartel import (
    ErrorEntrada,
    ResultadoCartel,
    calcular_resultados_cartel,
    generar_reporte_cartel,
)

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase
from ..widgets.mpl_canvas import MplCanvas

logger = logging.getLogger(__name__)

RETARDO_MS = 200
DEFECTOS = {
    "ancho": "12", "alto": "3", "altura": "8", "solidez": "", "espesor": "", "g": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k != "altura_abertura"},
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


class CartelPage(FormularioBase):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo = None
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        layout = QHBoxLayout(self)
        layout.addWidget(self._build_formulario())
        layout.addWidget(self._build_resultados(), 1)
        self.restablecer(avisar=False)
        self.conectar_cambios(lambda *_: self._timer.start())
        self.actualizar()

    def _build_formulario(self) -> QWidget:
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)    # etiquetas largas sobre el campo, sin scroll horizontal
        form.addRow("Ancho del cartel B [m]", self._texto("ancho"))
        form.addRow("Dimensión vertical s [m]", self._texto("alto"))
        form.addRow("Altura h del borde superior sobre el terreno [m]", self._texto("altura"))
        form.addRow("Solidez ε (vacío = lleno; 0,70 a 1,00) — Nota 1", self._texto("solidez"))
        form.addRow("Espesor t, cartel de 2 caras cerradas (vacío = no) — Nota 2", self._texto("espesor"))
        self.agregar_bloque_viento(form, con_abertura=False)
        form.addRow("Forzar factor de ráfaga G (vacío = 0,85, rígido)", self._texto("g"))

        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        exportar = QPushButton("Exportar reporte (texto)…")
        exportar.clicked.connect(self.exportar_texto)
        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        titulo = QLabel("Datos de entrada")
        titulo.setStyleSheet("font-weight: bold; font-size: 14px;")
        lay.addWidget(titulo)
        lay.addLayout(form)
        lay.addWidget(restablecer)
        lay.addWidget(exportar)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        scroll.setMinimumWidth(430)
        scroll.setMaximumWidth(520)
        return scroll

    def _build_resultados(self) -> QWidget:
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

        self.reporte = QPlainTextEdit()
        self.reporte.setReadOnly(True)
        self.reporte.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.reporte.setFont(fuente)
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def armar_args(self) -> argparse.Namespace:
        return argparse.Namespace(
            ancho=self._leer_float("ancho", "Ancho del cartel B"),
            alto=self._leer_float("alto", "Dimensión vertical s"),
            altura=self._leer_float("altura", "Altura h"),
            solidez=self._leer_float_opcional("solidez", "Solidez ε"),
            espesor=self._leer_float_opcional("espesor", "Espesor t"),
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
        )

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
            self._ultimo = calcular_resultados_cartel(args)
            reporte = generar_reporte_cartel(args)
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
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = (f"<b>F = {r.fuerza_ab_n / 1000:.2f} kN</b> (Casos A y B, Cf = {r.cf_diseno:.2f}, "
                 f"qh = {r.qh:.0f} N/m²) · excentricidad Caso B e = {r.excentricidad_m:.2f} m")
        if r.caso_c:
            mayor = max(r.caso_c, key=lambda f: f.fuerza_n)
            texto += f"<br>Caso C obligatorio (B/s = {r.b_s:.1f}): mayor franja {mayor.region} = {mayor.fuerza_n / 1000:.2f} kN"
        elif r.caso_c_nota:
            texto += "<br><span style='color:#b45309'>Caso C no definido para este B/s (ver reporte).</span>"
        self.resumen.setText(texto)
        dibujar_cartel(self.esquema.figura, r)
        self.esquema.redibujar()
        self.reporte.setPlainText(reporte)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        dibujar_cartel(self.esquema.figura, None)
        self.esquema.redibujar()
        self.reporte.setPlainText(mensaje)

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
