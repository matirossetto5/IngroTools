"""Página «Silos y tanques» (PySide6): recipientes cilíndricos verticales, SPRFV (Art. 4.5.2) y C&R
(Art. 5.10). Formulario a la izquierda; a la derecha una tabla con una sección por resultado
(pared, techo, fondo, cubierta, empuje) y la memoria. Se recalcula sola al editar; los errores de
datos se muestran en el panel. El cálculo vive en ``gui/ejecutar_silos_tanques.py`` (sin Qt)."""

from __future__ import annotations

import math
from datetime import date

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QFont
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

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_silos_tanques import calcular_silo, generar_reporte_silo

from ..modelo_edificio import mensaje_de_error
from ..modelo_silos import VALORES_POR_DEFECTO, armar_args_silo
from ..widgets.formulario import Formulario
from ..widgets.reporte_view import ReporteView
from .cr_edificio_page import ACENTO_TENUE, MAL, MUTED, RETARDO_MS, escribir_pdf

ETIQUETAS_CASO = {"A": "Caso A (0 < S < 0,25D)", "B": "Caso B (silos intermedios, S ≤ 0)"}


class SilosTanquesPage(QWidget):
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
        self.check_abierto.toggled.connect(self._on_abierto)
        self.check_abierto.toggled.connect(self._programar)
        self._on_abierto()
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(380)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Silo / tanque cilíndrico vertical</b>"))
        self._form = form = QFormLayout()
        fm = self._fm
        fm.campo(form, "D", "Diámetro D [m] (≤ 40)")
        fm.campo(form, "H", "Altura de la pared H [m] (0,25 ≤ H/D ≤ 4)")
        fm.campo(form, "h", "Altura total h sobre el terreno [m] (≤ 40)")
        fm.campo(form, "C", "Separación del fondo al suelo C [m] (0 = apoyado)")
        self.check_abierto = QCheckBox("Abierto en la parte superior")
        form.addRow(self.check_abierto)
        fm.campo(form, "theta", "Ángulo de la cubierta θ [grados] (≤ 30)")
        fm.campo(form, "s", "Espaciamiento entre centros s [m] (vacío = aislado)")
        self._caso = fm.combo(form, "caso_pared", "Paredes agrupadas", ETIQUETAS_CASO)
        self._caso.clear()
        for k, texto in ETIQUETAS_CASO.items():
            self._caso.addItem(texto, k)
        nota = QLabel("s ≥ 2D aislado; s ≤ 1,25D agrupado; entre ambos se informan los dos casos "
                      "(Art. 4.5.2 / 5.10).")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(nota)
        fm.campo(form, "areas", "Áreas efectivas C&R [m²]")
        fm.campo(form, "g", "Forzar factor de ráfaga G (vacío = 0,85)")
        fm.agregar_viento(form)                  # sin cerramiento: no aplica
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

    def valores(self) -> dict:
        v = self._fm.valores()
        v["caso_pared"] = self._caso.currentData()
        return v

    def _on_abierto(self, *_args) -> None:
        self._form.setRowVisible(self._edits["theta"], not self.check_abierto.isChecked())

    # ------------------------------------------------------------------- resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        pagina = QWidget()
        lp = QVBoxLayout(pagina)
        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        lp.addWidget(self.lbl_resumen)
        self.tabla = QTableWidget(0, 1)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        lp.addWidget(self.tabla, 1)
        self.lbl_avisos = QLabel("")
        self.lbl_avisos.setWordWrap(True)
        self.lbl_avisos.setStyleSheet(f"color: {MAL};")
        lp.addWidget(self.lbl_avisos)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(f"color: {MAL}; font-weight: bold;")
        lp.addWidget(self.lbl_error)
        self.tabs.addTab(pagina, "Resultados")
        self.reporte = ReporteView()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def _programar(self, *_args) -> None:
        self._timer.start()

    def calcular(self) -> bool:
        """Recalcula con los datos actuales. Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            self._resultado = calcular_silo(armar_args_silo(
                self.valores(), self.check_abierto.isChecked()))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            self.lbl_resumen.setText("")
            self.lbl_avisos.setText("")
            self.tabla.setRowCount(0)
            self.reporte.set_resultado("")
            return False
        self.lbl_error.setText("")
        self._mostrar(self._resultado)
        return True

    def _item(self, texto: str, negrita: bool = False, derecha: bool = False,
              fondo: str | None = None, color: str | None = None) -> QTableWidgetItem:
        item = QTableWidgetItem(texto)
        if negrita:
            f = QFont(item.font())
            f.setBold(True)
            item.setFont(f)
        if derecha:
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if fondo:
            item.setBackground(QBrush(QColor(fondo)))
        if color:
            item.setForeground(QBrush(QColor(color)))
        return item

    def _mostrar(self, r) -> None:
        self.lbl_resumen.setText(
            f"<b>qh = {r.qh:.0f} N/m²</b> · qz (z = {r.z_pared:g} m) = {r.qz_pared:.0f} N/m² · "
            f"G = {r.g:.2f} · H/D = {r.h_d:.2f} · espaciamiento: <b>{r.regimen}</b> · "
            f"GCpi = {r.gcpi:+.2f}")
        ncols = 1 + max(len(s.columnas) for s in r.secciones)
        self.tabla.setColumnCount(ncols)
        self.tabla.setRowCount(0)
        for sec in r.secciones:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            self.tabla.setItem(fila, 0, self._item(f"{sec.titulo}   [{sec.cita}]", negrita=True,
                                                   fondo=ACENTO_TENUE))
            self.tabla.setSpan(fila, 0, 1, ncols)
            fila += 1
            self.tabla.insertRow(fila)
            self.tabla.setItem(fila, 0, self._item("", negrita=True))
            for c, (_, titulo, _) in enumerate(sec.columnas, start=1):
                self.tabla.setItem(fila, c, self._item(titulo, negrita=True, derecha=True))
            for f in sec.filas:
                fila = self.tabla.rowCount()
                self.tabla.insertRow(fila)
                self.tabla.setItem(fila, 0, self._item(f.etiqueta))
                for c, (clave, _, fmt) in enumerate(sec.columnas, start=1):
                    v = f.valores[clave]
                    texto = "—" if isinstance(v, float) and math.isnan(v) else fmt.format(v)
                    negativo = isinstance(v, (int, float)) and not math.isnan(v) and v < 0 \
                        and clave.startswith(("p", "cp", "gcp", "neg", "tabla", "formula", "a", "b"))
                    self.tabla.setItem(fila, c, self._item(texto, derecha=True,
                                                           color=MAL if negativo else None))
            for nota in sec.notas:
                fila = self.tabla.rowCount()
                self.tabla.insertRow(fila)
                self.tabla.setItem(fila, 0, self._item(nota, color=MUTED))
                self.tabla.setSpan(fila, 0, 1, ncols)
        self.lbl_avisos.setText("\n".join("⚠ " + a for a in r.avisos))
        self.reporte.set_resultado(generar_reporte_silo(r))

    def restablecer(self) -> None:
        self._fm.restablecer()
        self._caso.setCurrentIndex(self._caso.findData("A"))
        self.check_abierto.setChecked(False)
        self._on_abierto()
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_silo_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_silo(self._resultado),
                         "Memoria de cálculo — Silo / tanque")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
