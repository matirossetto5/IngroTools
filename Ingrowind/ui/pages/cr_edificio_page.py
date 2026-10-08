"""Página «C&R de Edificio» (PySide6): Componentes y Revestimientos, Parte 1 (h ≤ 20 m).

Formulario a la izquierda; a la derecha, la tabla de presiones por zona y área tributaria y la
memoria de cálculo. Se recalcula sola al editar (con retardo); los errores de datos se muestran
en el panel, sin diálogos. El cálculo vive en ``gui/ejecutar_edificio_cr.py`` (sin Qt)."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QMarginsF, QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument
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

from gui.ejecutar_edificio_cr import (
    CLASIFICACIONES,
    FORMAS_CUBIERTA,
    calcular_cr,
    generar_reporte_cr,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada

from ..modelo_cr import VALORES_POR_DEFECTO, armar_args_cr
from ..modelo_edificio import mensaje_de_error
from ..widgets.formulario import Formulario
from ..widgets.reporte_view import ReporteView

RETARDO_MS = 150
MUTED, MAL, ACENTO_TENUE = "#6b7280", "#b91c1c", "#eef2f7"
COLUMNAS = ("Elemento / zona", "Figura", "A [m²]", "GCp (+)", "GCp (−)",
            "p (+) [N/m²]", "p (−) [N/m²]")


def escribir_pdf(ruta: str, texto: str, titulo: str) -> None:
    """Escribe ``texto`` (memoria de cálculo) como PDF A4 en monoespaciado."""
    escritor = QPdfWriter(ruta)
    escritor.setPageSize(QPageSize(QPageSize.A4))
    escritor.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    escritor.setTitle(titulo)
    documento = QTextDocument()
    fuente = QFont("Courier New")
    fuente.setStyleHint(QFont.Monospace)
    fuente.setPointSize(8)
    documento.setDefaultFont(fuente)
    documento.setPlainText(texto)
    documento.print_(escritor)


class CREdificioPage(QWidget):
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
        self.check_voladizo.toggled.connect(self._programar)
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(360)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Datos de entrada</b>"))
        form = QFormLayout()
        fm = self._fm
        fm.campo(form, "cumbrera", "Dimensión paralela a la cumbrera [m]")
        fm.campo(form, "normal_cumbrera", "Dimensión normal a la cumbrera [m]")
        fm.campo(form, "altura", "Altura media de cubierta h [m] (≤ 20)")
        fm.campo(form, "theta", "Ángulo de cubierta θ [grados]")
        self._forma = fm.combo(form, "forma_cubierta", "Forma de cubierta", FORMAS_CUBIERTA)
        self._forma.clear()
        for clave, texto in FORMAS_CUBIERTA.items():
            self._forma.addItem(texto, clave)
        self.check_voladizo = QCheckBox("Cubierta con voladizo (θ ≤ 7°, Nota 7)")
        form.addRow(self.check_voladizo)
        fm.campo(form, "areas", "Áreas tributarias [m²]")
        nota = QLabel("Separadas por comas. El reglamento da el GCp en función del área efectiva "
                      "de cada elemento (Figs. 5.3-1 y 5.3-2): ingresá las que te interesen.")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(nota)
        fm.agregar_viento(form, list(CLASIFICACIONES))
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
        v["forma_cubierta"] = self._forma.currentData()
        return v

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
        cab.setSectionResizeMode(1, QHeaderView.Stretch)
        lp.addWidget(self.tabla, 1)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(f"color: {MAL}; font-weight: bold;")
        lp.addWidget(self.lbl_error)
        self.tabs.addTab(pagina, "Presiones por zona")
        self.reporte = ReporteView()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def _programar(self, *_args) -> None:
        self._timer.start()

    def calcular(self) -> bool:
        """Recalcula con los datos actuales. Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            self._resultado = calcular_cr(
                armar_args_cr(self.valores(), self.check_voladizo.isChecked()))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            self.lbl_resumen.setText("")
            self.tabla.setRowCount(0)
            self.reporte.set_resultado("")
            return False
        self.lbl_error.setText("")
        self._mostrar(self._resultado)
        return True

    def _mostrar(self, r) -> None:
        self.lbl_resumen.setText(
            f"<b>qh = {r.qh:.0f} N/m²</b> · a = {r.a:.2f} m · GCpi = ±{abs(r.gcpi.positivo):.2f} · "
            f"{r.forma_texto} · piso Art. 5.2.2: 800 N/m²")
        self.tabla.setRowCount(len(r.filas))
        previo = None
        for i, f in enumerate(r.filas):
            nuevo = f.elemento != previo
            previo = f.elemento
            celdas = [f.elemento if nuevo else "", f.fuente + (f" — {f.nota}" if f.nota and nuevo else "")
                      if nuevo else "", f"{f.area_m2:g}", f"{f.gcp.positivo:+.2f}",
                      f"{f.gcp.negativo:+.2f}", f"{f.p_positiva_n_m2:.0f}", f"{f.p_negativa_n_m2:.0f}"]
            for c, texto in enumerate(celdas):
                item = QTableWidgetItem(texto)
                if c >= 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 6 or c == 4:
                    item.setForeground(QBrush(QColor(MAL)))
                if nuevo:
                    item.setBackground(QBrush(QColor(ACENTO_TENUE)))
                    if c == 0:
                        fuente = QFont(item.font())
                        fuente.setBold(True)
                        item.setFont(fuente)
                self.tabla.setItem(i, c, item)
        self.reporte.set_resultado(generar_reporte_cr(r))

    def restablecer(self) -> None:
        self._fm.restablecer()
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        self.check_voladizo.setChecked(False)
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_cr_edificio_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_cr(self._resultado),
                         "Memoria de cálculo — C&R de Edificio")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
