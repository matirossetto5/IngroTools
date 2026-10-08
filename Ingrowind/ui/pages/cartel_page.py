"""Página «Cartel» (PySide6): cartel libre lleno / pared libre llena, SPRFV (Art. 4.4.1,
Fig. 4.4-1). Formulario a la izquierda; a la derecha, las fuerzas por caso (A, B y franjas del
C), el esquema en elevación y la memoria. Se recalcula sola al editar; los errores de datos se
muestran en el panel. El cálculo vive en ``gui/ejecutar_cartel.py`` (sin Qt)."""

from __future__ import annotations

from datetime import date

from matplotlib.figure import Figure
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_cartel import calcular_cartel, generar_reporte_cartel
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from reportes import visual_cartel

from ..modelo_cartel import VALORES_POR_DEFECTO, armar_args_cartel
from ..modelo_edificio import mensaje_de_error
from ..widgets.formulario import Formulario
from ..widgets.mpl_canvas import CanvasNavegable
from ..widgets.reporte_view import ReporteView
from .cr_edificio_page import ACENTO_TENUE, MAL, MUTED, RETARDO_MS, escribir_pdf

COLUMNAS = ("Caso", "Franja", "Cf", "Área [m²]", "F [kN]", "Aplicación")


class CartelPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._resultado = None
        self._fm = Formulario(self, VALORES_POR_DEFECTO)
        self._edits = self._fm.edits
        self._combos = self._fm.combos
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.calcular)

        raiz = QHBoxLayout(self)
        raiz.addWidget(self._construir_formulario())
        raiz.addWidget(self._construir_resultado(), 1)
        self._fm.conectar_cambios(self._programar)
        self.check_caras.toggled.connect(self._on_caras)
        self.check_caras.toggled.connect(self._programar)
        self._on_caras()
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(360)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Datos del cartel</b>"))
        form = QFormLayout()
        fm = self._fm
        fm.campo(form, "ancho", "Ancho del cartel B [m]")
        fm.campo(form, "altura_cartel", "Altura del cartel s [m]")
        fm.campo(form, "altura_superior", "Altura del borde superior h [m] (h ≥ s)")
        nota = QLabel("h se mide desde el terreno hasta el borde superior; para una pared libre "
                      "apoyada en el suelo, s = h. qh se evalúa a z = h.")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(nota)
        fm.campo(form, "epsilon", "Solidez ε (1 = lleno; mín. 0,7)")
        self.check_caras = QCheckBox("Dos caras con todos los lados cerrados (Nota 2)")
        form.addRow(self.check_caras)
        fm.campo(form, "espesor", "Espesor t del cartel [m]")
        fm.campo(form, "g", "Forzar factor de ráfaga G (vacío = 0,85)")
        fm.agregar_viento(form)                 # sin clasificación de cerramiento: no aplica
        layout.addLayout(form)

        fila = QHBoxLayout()
        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        fila.addWidget(restablecer)
        fila.addStretch()
        layout.addLayout(fila)
        exportar = QPushButton("Exportar memoria de cálculo (PDF)…")
        exportar.clicked.connect(self.exportar_pdf)
        layout.addWidget(exportar)
        layout.addStretch()
        return panel

    def _on_caras(self, *_args) -> None:
        self._edits["espesor"].setEnabled(self.check_caras.isChecked())
        if not self.check_caras.isChecked():
            self._edits["espesor"].clear()

    def valores(self) -> dict:
        return self._fm.valores()

    # ------------------------------------------------------------------- resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        pagina = QWidget()
        lp = QVBoxLayout(pagina)
        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        lp.addWidget(self.lbl_resumen)
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.verticalHeader().setVisible(False)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(len(COLUMNAS) - 1, QHeaderView.Stretch)
        lp.addWidget(self.tabla, 1)
        self.lbl_avisos = QLabel("")
        self.lbl_avisos.setWordWrap(True)
        self.lbl_avisos.setStyleSheet(f"color: {MUTED};")
        lp.addWidget(self.lbl_avisos)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(f"color: {MAL}; font-weight: bold;")
        lp.addWidget(self.lbl_error)
        self.tabs.addTab(pagina, "Fuerzas")

        self.figura = Figure(figsize=(8, 4), dpi=100)
        self.canvas = CanvasNavegable(self.figura)
        self.tabs.addTab(self.canvas, "Esquema")
        self.reporte = ReporteView()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def _programar(self, *_args) -> None:
        self._timer.start()

    def calcular(self) -> bool:
        """Recalcula con los datos actuales. Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            self._resultado = calcular_cartel(
                armar_args_cartel(self.valores(), self.check_caras.isChecked()))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            self.lbl_resumen.setText("")
            self.lbl_avisos.setText("")
            self.tabla.setRowCount(0)
            self.reporte.set_resultado("")
        else:
            self.lbl_error.setText("")
            self._mostrar(self._resultado)
        visual_cartel.dibujar(self.figura, self._resultado)
        self.canvas.redibujar()
        return self._resultado is not None

    def _mostrar(self, r) -> None:
        self.lbl_resumen.setText(
            f"<b>qh = {r.qh:.0f} N/m²</b> (z = h) · G = {r.g:.2f} · s/h = {r.s_h:.2f} · "
            f"B/s = {r.b_s:.2f} · As = {r.area_m2:.1f} m²" +
            (" · <b>Caso C obligatorio (B/s ≥ 2)</b>" if r.caso_c_requerido else ""))
        self.tabla.setRowCount(len(r.filas))
        for i, f in enumerate(r.filas):
            celdas = [f.caso, f.region, "—" if f.cf is None else f"{f.cf:.3f}", f"{f.area_m2:.2f}",
                      "—" if f.fuerza_kn is None else f"{f.fuerza_kn:.2f}",
                      f.nota if f.cf is None else f.ubicacion]
            for c, texto in enumerate(celdas):
                item = QTableWidgetItem(texto)
                if c in (2, 3, 4):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if f.cf is None:
                    item.setForeground(QBrush(QColor(MAL)))
                elif f.caso == "C" and i % 2:
                    item.setBackground(QBrush(QColor(ACENTO_TENUE)))
                self.tabla.setItem(i, c, item)
        self.lbl_avisos.setText("\n".join("⚠ " + a for a in r.avisos))
        self.reporte.set_resultado(generar_reporte_cartel(r))

    def restablecer(self) -> None:
        self._fm.restablecer()
        self.check_caras.setChecked(False)
        self._on_caras()
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_cartel_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_cartel(self._resultado),
                         "Memoria de cálculo — Cartel libre lleno")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
