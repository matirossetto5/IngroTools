"""Página «Cubierta aislada» (PySide6): edificio abierto de vertiente única, dos aguas o dos aguas
con diedro negativo. Formulario a la izquierda; a la derecha, SPRFV (Art. 2.4.3), C&R (Art. 5.5),
esquema y memoria. Se recalcula sola al editar; los errores de datos se muestran en el panel.
El cálculo vive en ``gui/ejecutar_cubierta_aislada.py`` (sin Qt)."""

from __future__ import annotations

from datetime import date

from matplotlib.figure import Figure
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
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

from gui.ejecutar_cubierta_aislada import (
    FORMAS,
    calcular_cubierta_aislada,
    generar_reporte_cubierta_aislada,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from reportes import visual_cubierta_aislada as visual

from ..modelo_cubierta_aislada import VALORES_POR_DEFECTO, armar_args_cubierta_aislada
from ..modelo_edificio import mensaje_de_error
from ..widgets.formulario import Formulario
from ..widgets.mpl_canvas import CanvasNavegable
from ..widgets.reporte_view import ReporteView
from .cr_edificio_page import ACENTO_TENUE, MAL, MUTED, RETARDO_MS, escribir_pdf

COLS_SPRFV = ("Dirección", "Caso", "Componente", "Zona", "CN", "p [N/m²]")
COLS_CR = ("Zona", "Banda de área", "A [m²]", "CN (+)", "CN (−)", "p (+) [N/m²]", "p (−) [N/m²]")


def _tabla(columnas) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    return t


class CubiertaAisladaPage(QWidget):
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
        self.check_bloqueo.toggled.connect(self._programar)
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(360)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Datos de la cubierta</b>"))
        form = QFormLayout()
        fm = self._fm
        self._forma = fm.combo(form, "forma", "Forma de cubierta", FORMAS)
        self._forma.clear()
        for clave, texto in FORMAS.items():
            self._forma.addItem(texto, clave)
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        fm.campo(form, "L", "Dimensión normal a la cumbrera L [m]")
        fm.campo(form, "B", "Dimensión paralela a la cumbrera B [m]")
        fm.campo(form, "h", "Altura media de cubierta h [m]")
        fm.campo(form, "theta", "Ángulo de cubierta θ [grados] (≤ 45)")
        nota = QLabel("Aplica con 0,25 ≤ h/L ≤ 1,0 (Art. 5.5.1).")
        nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(nota)
        self.check_bloqueo = QCheckBox("Con bloqueo (obstrucción bajo la cubierta)")
        form.addRow(self.check_bloqueo)
        fm.campo(form, "areas", "Áreas efectivas C&R [m²]")
        fm.campo(form, "g", "Forzar factor de ráfaga G (vacío = 0,85)")
        fm.agregar_viento(form)                 # sin cerramiento: no aplica a edificios abiertos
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
        v["forma"] = self._forma.currentData()
        return v

    # ------------------------------------------------------------------- resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        cabecera = QWidget()
        lc = QVBoxLayout(cabecera)
        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(f"color: {MAL}; font-weight: bold;")
        self.lbl_avisos = QLabel("")
        self.lbl_avisos.setWordWrap(True)
        self.lbl_avisos.setStyleSheet(f"color: {MUTED};")

        self.tabla_sprfv = _tabla(COLS_SPRFV)
        self.tabla_cr = _tabla(COLS_CR)
        pagina = QWidget()
        lp = QVBoxLayout(pagina)
        lp.addWidget(self.lbl_resumen)
        lp.addWidget(QLabel("<b>SPRFV — Art. 2.4.3</b> (verificar todos los casos A y B)"))
        lp.addWidget(self.tabla_sprfv, 3)
        lp.addWidget(QLabel("<b>C&R — Art. 5.5</b>"))
        lp.addWidget(self.tabla_cr, 2)
        lp.addWidget(self.lbl_avisos)
        lp.addWidget(self.lbl_error)
        self.tabs.addTab(pagina, "Presiones")

        esquema = QWidget()
        le = QVBoxLayout(esquema)
        sel = QHBoxLayout()
        sel.addWidget(QLabel("Viento:"))
        self.combo_direccion = QComboBox()
        self.combo_caso = QComboBox()
        self.combo_caso.addItems(["A", "B"])
        sel.addWidget(self.combo_direccion)
        sel.addWidget(QLabel("Caso de carga:"))
        sel.addWidget(self.combo_caso)
        sel.addStretch()
        le.addLayout(sel)
        self.figura = Figure(figsize=(8, 4), dpi=100)
        self.canvas = CanvasNavegable(self.figura)
        le.addWidget(self.canvas, 1)
        nota = QLabel("Esquema ilustrativo: el sentido de γ y la orientación de la vertiente única "
                      "deben leerse en las Figs. 2.4-4 a 2.4-7.")
        nota.setStyleSheet(f"color: {MUTED};")
        le.addWidget(nota)
        self.tabs.addTab(esquema, "Esquema")
        self.combo_direccion.currentTextChanged.connect(self._redibujar)
        self.combo_caso.currentTextChanged.connect(self._redibujar)

        self.reporte = ReporteView()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def _programar(self, *_args) -> None:
        self._timer.start()

    def calcular(self) -> bool:
        """Recalcula con los datos actuales. Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            self._resultado = calcular_cubierta_aislada(armar_args_cubierta_aislada(
                self.valores(), self.check_bloqueo.isChecked()))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            self.lbl_resumen.setText("")
            self.lbl_avisos.setText("")
            self.tabla_sprfv.setRowCount(0)
            self.tabla_cr.setRowCount(0)
            self.reporte.set_resultado("")
        else:
            self.lbl_error.setText("")
            self._mostrar(self._resultado)
        self._actualizar_direcciones()
        self._redibujar()
        return self._resultado is not None

    def _actualizar_direcciones(self) -> None:
        nuevas = visual.direcciones(self._resultado) if self._resultado is not None else []
        actuales = [self.combo_direccion.itemText(i) for i in range(self.combo_direccion.count())]
        if nuevas == actuales:
            return
        previa = self.combo_direccion.currentText()
        self.combo_direccion.blockSignals(True)
        self.combo_direccion.clear()
        self.combo_direccion.addItems(nuevas)
        if previa in nuevas:
            self.combo_direccion.setCurrentText(previa)
        self.combo_direccion.blockSignals(False)

    def _redibujar(self, *_args) -> None:
        visual.dibujar(self.figura, self._resultado, self.combo_direccion.currentText() or None,
                       self.combo_caso.currentText())
        self.canvas.redibujar()

    def _mostrar(self, r) -> None:
        self.lbl_resumen.setText(
            f"<b>qh = {r.qh:.0f} N/m²</b> · G = {r.g:.2f} · h/L = {r.h_l:.2f} · a = {r.a:.2f} m · "
            f"{r.fuente_sprfv} / {r.fuente_cr}")
        self.tabla_sprfv.setRowCount(len(r.sprfv))
        previo = None
        for i, f in enumerate(r.sprfv):
            clave = (f.direccion, f.caso)
            nuevo = clave != previo
            previo = clave
            celdas = [f.direccion if nuevo else "", f.caso if nuevo else "", f.componente,
                      f.detalle, f"{f.cn:+.2f}", f"{f.p_n_m2:+.0f}"]
            for c, texto in enumerate(celdas):
                item = QTableWidgetItem(texto)
                if c >= 4:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c >= 4 and f.cn < 0:
                    item.setForeground(QBrush(QColor(MAL)))
                if nuevo:
                    item.setBackground(QBrush(QColor(ACENTO_TENUE)))
                self.tabla_sprfv.setItem(i, c, item)
        self.tabla_cr.setRowCount(len(r.cr))
        previa = None
        for i, f in enumerate(r.cr):
            nueva = f.zona != previa
            previa = f.zona
            celdas = [f.zona if nueva else "", f.banda, f"{f.area_m2:g}", f"{f.cn_pos:+.2f}",
                      f"{f.cn_neg:+.2f}", f"{f.p_pos_n_m2:+.0f}", f"{f.p_neg_n_m2:+.0f}"]
            for c, texto in enumerate(celdas):
                item = QTableWidgetItem(texto)
                if c >= 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c in (4, 6):
                    item.setForeground(QBrush(QColor(MAL)))
                if nueva:
                    item.setBackground(QBrush(QColor(ACENTO_TENUE)))
                self.tabla_cr.setItem(i, c, item)
        self.lbl_avisos.setText("\n".join("⚠ " + a for a in r.avisos))
        self.reporte.set_resultado(generar_reporte_cubierta_aislada(r))

    def restablecer(self) -> None:
        self._fm.restablecer()
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        self.check_bloqueo.setChecked(False)
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_cubierta_aislada_{date.today().isoformat()}.pdf",
            "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_cubierta_aislada(self._resultado),
                         "Memoria de cálculo — Cubierta aislada")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
