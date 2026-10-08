"""Página «Paneles solares» (PySide6): tres modalidades del Cap. 4 del CIRSOC 102-25 — sobre techo
inclinados (Art. 4.5.3 / 5.11), paralelos al techo (Art. 4.5.4) y sobre el terreno (Art. 4.5.5).
La modalidad elegida decide qué campos se muestran. Se recalcula sola al editar; los errores de
datos se muestran en el panel. El cálculo vive en ``gui/ejecutar_paneles_solares.py`` (sin Qt)."""

from __future__ import annotations

from datetime import date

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

from gui.ejecutar_edificio_cr import FORMAS_CUBIERTA
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_paneles_solares import MODOS, calcular_paneles, generar_reporte_paneles

from ..modelo_edificio import mensaje_de_error
from ..modelo_paneles import (
    CAMPOS_DE_MODO,
    POR_DEFECTO_DE_MODO,
    VALORES_POR_DEFECTO,
    armar_args_paneles,
)
from ..widgets.formulario import Formulario
from ..widgets.reporte_view import ReporteView
from .cr_edificio_page import ACENTO_TENUE, MAL, MUTED, RETARDO_MS, escribir_pdf

ETIQUETAS = {
    "theta_techo": "Ángulo del techo θ [grados]",
    "omega": "Ángulo ω del panel [grados]",
    "WL": "Largo del edificio WL [m]", "WS": "Ancho del edificio WS [m]",
    "Lp": "Cuerda del panel Lp [m] (≤ 2,10)", "hpt": "Altura del parapeto hpt [m]",
    "h2": "Altura h2 del borde alto del panel [m]",
    "d0": "Distancia d0 del panel al borde del techo [m]",
    "d1": "Distancia d1 a la fila contigua [m] (vacío = fila simple)",
    "d2": "Distancia d2 [m] (vacío = no definida)",
    "Lc": "Cuerda del panel Lc [m] (1,8 – 4,4)", "Wg": "Ancho del conjunto Wg [m]",
    "S": "Separación entre filas S [m]", "Sp": "Huelgo entre paneles Sp [m]",
    "SL": "SL [m]", "ST": "ST [m]", "filas": "Número de filas",
}
NOTAS = {
    "techo_inclinado": "Techos planos o con θ ≤ 7°. Las áreas son las del elemento estructural "
                       "del panel; se muestran las tres zonas del techo (Fig. 4.5-7).",
    "techo_paralelo": "Paneles paralelos (ω ≤ 2°) con h2 ≤ 0,25 m: el GCp sale de las figuras de "
                      "C&R del Cap. 5 (h ≤ 20 m) según la forma de cubierta.",
    "terreno": "Solo incluye el término ESTÁTICO: la parte dinámica (Fig. 4.5-11) no está "
               "implementada, así que Fn y Mc quedan subestimados.",
}


class PanelesSolaresPage(QWidget):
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
        for check in (self.check_lp, self.check_voladizo):
            check.toggled.connect(self._programar)
        self._modo.currentIndexChanged.connect(self._on_modo)
        self._on_modo(aplicar_defectos=False)
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(390)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Paneles solares</b>"))
        self._form = form = QFormLayout()
        fm = self._fm
        self._modo = fm.combo(form, "modo", "Modalidad", MODOS)
        self._modo.clear()
        for clave, texto in MODOS.items():
            self._modo.addItem(texto, clave)
        self.lbl_nota = QLabel("")
        self.lbl_nota.setWordWrap(True)
        self.lbl_nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(self.lbl_nota)
        fm.campo(form, "h", "Altura h [m]")
        for clave in ("theta_techo", "omega", "WL", "WS", "Lp", "hpt", "h2", "d0", "d1", "d2"):
            if clave == "theta_techo":
                self._forma = fm.combo(form, "forma_cubierta", "Forma de cubierta", FORMAS_CUBIERTA)
                self._forma.clear()
                for k, texto in FORMAS_CUBIERTA.items():
                    self._forma.addItem(texto, k)
                self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
            fm.campo(form, clave, ETIQUETAS[clave])
        self.check_voladizo = QCheckBox("Cubierta con voladizo (θ ≤ 7°)")
        form.addRow(self.check_voladizo)
        self.check_lp = QCheckBox("Panel dentro de 1,5·Lp del borde expuesto de la fila")
        form.addRow(self.check_lp)
        self.check_lp.setChecked(True)
        for clave in ("Lc", "Wg", "S", "Sp", "SL", "ST", "filas"):
            fm.campo(form, clave, ETIQUETAS[clave])
        fm.campo(form, "areas", "Áreas de viento [m²]")
        fm.agregar_viento(form)                  # sin cerramiento: no aplica a paneles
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

    def modo(self) -> str:
        return self._modo.currentData()

    def valores(self) -> dict:
        v = self._fm.valores()
        v["modo"] = self.modo()
        v["forma_cubierta"] = self._forma.currentData()
        return v

    def _on_modo(self, *_args, aplicar_defectos: bool = True) -> None:
        modo = self.modo()
        usa = set(CAMPOS_DE_MODO[modo])
        if aplicar_defectos:
            for clave, valor in POR_DEFECTO_DE_MODO[modo].items():
                self._edits[clave].setText(valor)
        todos = {c for campos in CAMPOS_DE_MODO.values() for c in campos}
        for clave in todos:
            visible = clave in usa
            widget = self._forma if clave == "forma_cubierta" else self._edits[clave]
            self._form.setRowVisible(widget, visible)
        self.check_voladizo.setVisible(modo == "techo_paralelo")
        self.check_lp.setVisible(modo == "techo_inclinado")
        self.lbl_nota.setText(NOTAS[modo])
        self._programar()

    # ------------------------------------------------------------------- resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        pagina = QWidget()
        lp = QVBoxLayout(pagina)
        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        lp.addWidget(self.lbl_resumen)
        self.lbl_parametros = QLabel("")
        self.lbl_parametros.setWordWrap(True)
        self.lbl_parametros.setStyleSheet(f"color: {MUTED};")
        lp.addWidget(self.lbl_parametros)
        self.tabla = QTableWidget(0, 0)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        lp.addWidget(self.tabla, 1)
        self.lbl_condiciones = QLabel("")
        self.lbl_condiciones.setWordWrap(True)
        lp.addWidget(self.lbl_condiciones)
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
            self._resultado = calcular_paneles(armar_args_paneles(
                self.valores(), self.check_lp.isChecked(), self.check_voladizo.isChecked()))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            for lbl in (self.lbl_resumen, self.lbl_parametros, self.lbl_condiciones, self.lbl_avisos):
                lbl.setText("")
            self.tabla.setRowCount(0)
            self.reporte.set_resultado("")
            return False
        self.lbl_error.setText("")
        self._mostrar(self._resultado)
        return True

    def _mostrar(self, r) -> None:
        self.lbl_resumen.setText(f"<b>qh = {r.qh:.0f} N/m²</b> (z = h) · {MODOS[r.modo]}")
        self.lbl_parametros.setText("\n".join(f"• {t}  [{c}]" for t, c in r.parametros))
        encabezados = ["Zona / elemento", "A [m²]"] + [t for _, t, _ in r.columnas]
        self.tabla.setColumnCount(len(encabezados))
        self.tabla.setHorizontalHeaderLabels(encabezados)
        self.tabla.setRowCount(len(r.filas))
        previo = None
        for i, f in enumerate(r.filas):
            nuevo = f.grupo != previo
            previo = f.grupo
            celdas = [f.grupo if nuevo else "", f"{f.area_m2:g}"] + [
                fmt.format(f.valores[k]) for k, _, fmt in r.columnas]
            for c, texto in enumerate(celdas):
                item = QTableWidgetItem(texto)
                if c >= 1:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if nuevo:
                    item.setBackground(QBrush(QColor(ACENTO_TENUE)))
                self.tabla.setItem(i, c, item)
        self.lbl_condiciones.setText(
            "<b>Condiciones del Art. 4.5.5.1:</b> " + " · ".join(
                f"{'✔' if ok else '✘'} {t}" for t, ok in r.condiciones) if r.condiciones else "")
        self.lbl_avisos.setText("\n".join("⚠ " + a for a in r.avisos))
        self.reporte.set_resultado(generar_reporte_paneles(r))

    def restablecer(self) -> None:
        self._fm.restablecer()
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        self.check_lp.setChecked(True)
        self.check_voladizo.setChecked(False)
        self._modo.setCurrentIndex(self._modo.findData("techo_inclinado"))
        self._on_modo(aplicar_defectos=True)
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_paneles_solares_{date.today().isoformat()}.pdf",
            "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_paneles(self._resultado),
                         "Memoria de cálculo — Paneles solares")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
