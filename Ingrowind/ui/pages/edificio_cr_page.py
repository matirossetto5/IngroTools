"""Pestaña «Edificio — C&R» (PySide6): componentes y revestimientos de edificios de baja altura
(CIRSOC 102-25, Cap. 5, Parte 1). Usa `gui.ejecutar_edificio_cr` (núcleo sin UI).

Se recalcula sola al editar. Muestra la presión de diseño de cada zona para el área tributaria
indicada, la sensibilidad al área y el reporte de texto."""

from __future__ import annotations

import argparse
import html
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_edificio_cr import (
    AREAS_TABLA_M2,
    FORMAS_CUBIERTA,
    ErrorEntrada,
    FilaCR,
    calcular_resultados_cr,
    generar_reporte_cr,
)

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase

logger = logging.getLogger(__name__)

RETARDO_MS = 200
ETIQUETA_FORMA = {"dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas"}
DEFECTOS = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "forma": "A dos aguas (o plana)",
    "area": "2", "voladizo": "", "zona_1_prima": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k != "altura_abertura"},   # C&R no usa la abertura
}
COLUMNAS = ["Elemento", "Zona", "A [m²]", "GCp (+)", "GCp (−)", "p (+) [N/m²]", "p (−) [N/m²]", "Fuente"]
TEXTO_INICIAL = "Completá los datos: las presiones se calculan solas."


def _llenar_tabla(tabla: QTableWidget, filas: list[FilaCR]) -> None:
    tabla.setRowCount(len(filas))
    for r, f in enumerate(filas):
        valores = [f.elemento, f.zona, f"{f.area_m2:g}", f"{f.gcp_positivo:+.2f}", f"{f.gcp_negativo:+.2f}",
                   f"{f.p_positiva_dis:+.0f}", f"{f.p_negativa_dis:+.0f}", f.articulo_ref]
        for c, v in enumerate(valores):
            item = QTableWidgetItem(v)
            if 2 <= c <= 6:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if f.elemento == "Cubierta":
                item.setBackground(QColor(244, 247, 251))
            if f.p_positiva_dis != f.p_positiva and c == 5:
                item.setToolTip(f"Elevada al mínimo de 800 N/m² (Art. 5.2.2); calculada: {f.p_positiva:+.0f}")
                item.setForeground(QColor("#a15c00"))
            if f.p_negativa_dis != f.p_negativa and c == 6:
                item.setToolTip(f"Elevada al mínimo de 800 N/m² (Art. 5.2.2); calculada: {f.p_negativa:+.0f}")
                item.setForeground(QColor("#a15c00"))
            tabla.setItem(r, c, item)
    tabla.resizeColumnsToContents()


def _tabla() -> QTableWidget:
    t = QTableWidget(0, len(COLUMNAS))
    t.setHorizontalHeaderLabels(COLUMNAS)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(False)
    return t


class EdificioCrPage(FormularioBase):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo_resultado = None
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
        form.addRow("Dimensión paralela a la cumbrera [m]", self._texto("cumbrera"))
        form.addRow("Dimensión normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        form.addRow("Altura media de cubierta h [m] (≤ 20)", self._texto("altura"))
        form.addRow("Ángulo de cubierta θ [grados]", self._texto("theta"))
        form.addRow("Forma de cubierta", self._combo("forma", [ETIQUETA_FORMA[f] for f in FORMAS_CUBIERTA]))
        form.addRow(self._check("voladizo", "Con voladizo (solo θ ≤ 7°, Nota 7 de la Fig. 5.3-2A)"))
        form.addRow(self._check("zona_1_prima", "Incluir zona 1' (franja central, edificios grandes, θ ≤ 7°)"))
        form.addRow("Área tributaria efectiva del elemento [m²]", self._texto("area"))
        self.agregar_bloque_viento(form, con_abertura=False)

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
        self.resumen = QLabel(TEXTO_INICIAL)
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px;")
        self.tabla = _tabla()
        pres = QWidget()
        lp = QVBoxLayout(pres)
        lp.addWidget(self.resumen)
        lp.addWidget(self.tabla, 1)
        nota = QLabel("Naranja = elevada al mínimo de 0,80 kN/m² (Art. 5.2.2). Cada componente se diseña para "
                      "la presión positiva y la negativa. Ubicá el elemento en su zona según las figuras.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: #6b7280;")
        lp.addWidget(nota)
        self.tabs.addTab(pres, "Presiones de diseño")

        self.tabla_areas = _tabla()
        self.tabs.addTab(self.tabla_areas, "Sensibilidad al área")

        self.reporte = QPlainTextEdit()
        self.reporte.setReadOnly(True)
        self.reporte.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.reporte.setFont(fuente)
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        forma = next(k for k, v in ETIQUETA_FORMA.items() if v == self.valor("forma"))
        return argparse.Namespace(
            cumbrera=self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
            altura=self._leer_float("altura", "Altura media de cubierta"),
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            forma=forma,
            area=self._leer_float("area", "Área tributaria efectiva"),
            voladizo=self.marcado("voladizo"),
            zona_1_prima=self.marcado("zona_1_prima"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            clasificacion=self.valor("clasificacion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
        )

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    # ---------------------------------------------------------------- cálculo
    def actualizar(self) -> None:
        """Recalcula con el formulario actual. Datos inválidos o fuera de alcance se muestran como
        aviso (nunca como excepción: se dispara en cada tecla)."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo_resultado = calcular_resultados_cr(args)
            reporte = generar_reporte_cr(args)
        except ErrorEntrada as exc:
            self._ultimo_resultado = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Error inesperado en C&R")
            self._ultimo_resultado = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo_resultado
        self.resumen.setStyleSheet("padding: 4px;")
        self.resumen.setText(
            f"<b>qh = {r.qh:.0f} N/m²</b> · GCpi = ±{r.gcpi.positivo:g} · distancia de borde "
            f"<b>a = {r.a:.2f} m</b> · {html.escape(r.figura_cubierta)}")
        _llenar_tabla(self.tabla, r.filas)
        _llenar_tabla(self.tabla_areas, r.tabla_areas)
        self.reporte.setPlainText(reporte)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        self.tabla.setRowCount(0)
        self.tabla_areas.setRowCount(0)
        self.reporte.setPlainText(mensaje)

    def exportar_texto(self) -> None:
        if self._ultimo_resultado is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar reporte de C&R", "reporte_cr_edificio.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
