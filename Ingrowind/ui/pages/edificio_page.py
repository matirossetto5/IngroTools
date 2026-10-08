"""Página «SPRFV de Edificio» (PySide6): formulario de datos a la izquierda y, a la derecha,
vista de la nave, esquema de presiones y memoria de cálculo.

Migración de ``gui/gui_edificio.py`` (Tkinter). No agrega cálculo: arma el mismo
``argparse.Namespace`` que la CLI (``ui.modelo_edificio.armar_args``) y llama al mismo pipeline
(``calcular_resultados`` / ``generar_reporte``). Las vistas se redibujan solas (con retardo de
150 ms) al editar los datos."""

from __future__ import annotations

import logging
import sys
import traceback
from datetime import date

from matplotlib.figure import Figure
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_edificio_sprfv import (
    _NOMBRES_CLASIFICACION,
    ErrorEntrada,
    calcular_resultados,
    generar_reporte,
)
from reportes import memoria_pdf, visual_edificio
from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo, DireccionViento

from .. import reglamento
from ..modelo_edificio import (
    CAMPOS_GEOMETRICOS,
    CLASIFICACIONES_CON_ABERTURA,
    VALORES_POR_DEFECTO,
    a_float_o_none,
    armar_args,
    mensaje_de_error,
)
from ..widgets.mpl_canvas import CanvasNavegable
from ..widgets.reporte_view import ReporteView

logger = logging.getLogger(__name__)

RETARDO_REDIBUJADO_MS = 150
DIRECCIONES_VISTA = {
    "Normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Paralela a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}
MENSAJE_INICIAL = ("Completá los datos y apretá «Calcular» para ver el reporte "
                   "y la memoria de cálculo acá.")
MUTED = "#6b7280"


class VisorPagina(QDialog):
    """Muestra una página del reglamento (mapa de viento / tabla de ciudades)."""

    def __init__(self, imagen, titulo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        etiqueta = QLabel()
        etiqueta.setPixmap(QPixmap.fromImage(imagen))
        scroll = QScrollArea()
        scroll.setWidget(etiqueta)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll)
        self.resize(900, 800)


class EdificioPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo_resultado = None            # último ResultadoCalculo válido, o None
        self._edits: dict[str, QLineEdit] = {}
        self._combos: dict[str, QComboBox] = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_REDIBUJADO_MS)
        self._timer.timeout.connect(self.actualizar_vistas)

        raiz = QHBoxLayout(self)
        raiz.addWidget(self._construir_formulario())
        raiz.addWidget(self._construir_resultado(), 1)

        self._conectar_vista_en_vivo()
        self._on_clasificacion_cambiada()
        self.actualizar_vistas()

    # ------------------------------------------------------------------ formulario
    def _campo(self, form: QFormLayout, clave: str, etiqueta: str) -> QLineEdit:
        edit = QLineEdit(VALORES_POR_DEFECTO[clave])
        self._edits[clave] = edit
        form.addRow(etiqueta, edit)
        return edit

    def _combo(self, form: QFormLayout, clave: str, etiqueta: str, opciones) -> QComboBox:
        combo = QComboBox()
        combo.addItems(list(opciones))
        combo.setCurrentText(VALORES_POR_DEFECTO[clave])
        self._combos[clave] = combo
        form.addRow(etiqueta, combo)
        return combo

    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(360)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Datos de entrada</b>"))
        form = QFormLayout()
        self._campo(form, "cumbrera", "Dimensión paralela a la cumbrera [m]")
        self._campo(form, "normal_cumbrera", "Dimensión normal a la cumbrera [m]")
        self._campo(form, "altura", "Altura media de cubierta h [m]")
        self._campo(form, "theta", "Ángulo de cubierta θ [grados]")
        self._campo(form, "v", "Velocidad básica del viento V [m/s]")

        # Ciudad + Categoría de Riesgo (Fig. 1.5-1D, Art. 1.5.1): completa V al elegir una
        # ciudad de la tabla del reglamento. Para otras localidades el reglamento no trae V:
        # el botón de mapa muestra el mapa real en vez de inventar un valor.
        self._combo(form, "ciudad", "Ciudad (Fig. 1.5-1D, opcional)",
                    ["(Personalizado)"] + ciudades_disponibles())
        self._combo(form, "categoria_riesgo", "Categoría de Riesgo (Art. 1.14)",
                    ["I", "II", "III", "IV"])
        self._combos["ciudad"].currentTextChanged.connect(self._on_ciudad_o_riesgo)
        self._combos["categoria_riesgo"].currentTextChanged.connect(self._on_ciudad_o_riesgo)
        botones_mapa = QHBoxLayout()
        mapa = QPushButton("Ver mapa de viento")
        mapa.clicked.connect(self._ver_mapa_viento)
        completo = QPushButton("Ver reglamento completo")
        completo.clicked.connect(self._ver_reglamento_completo)
        botones_mapa.addWidget(mapa)
        botones_mapa.addWidget(completo)
        form.addRow(botones_mapa)

        self._combo(form, "exposicion", "Categoría de exposición", ["B", "C", "D"])
        self._combo(form, "clasificacion", "Clasificación de cerramiento",
                    sorted(_NOMBRES_CLASIFICACION))
        self._combos["clasificacion"].currentTextChanged.connect(self._on_clasificacion_cambiada)
        self._campo(form, "kzt", "Factor topográfico Kzt (1,0 = sin efectos)")
        self._campo(form, "altitud", "Altitud del terreno s.n.m. [m]")
        self._campo(form, "altura_abertura", "Altura de la abertura más alta [m]")
        nota = QLabel("Obligatorio para clasificación parcialmente abierta o parcialmente "
                      "cerrada (Art. 2.4.1).")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(nota)
        self._campo(form, "g", "Forzar factor de ráfaga G (vacío = 0,85, rígido)")
        layout.addLayout(form)

        fila = QHBoxLayout()
        calcular = QPushButton("Calcular")
        calcular.clicked.connect(self.calcular)
        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        fila.addWidget(calcular)
        fila.addWidget(restablecer)
        layout.addLayout(fila)
        exportar = QPushButton("Exportar memoria de cálculo (PDF)…")
        exportar.clicked.connect(self.exportar_pdf)
        layout.addWidget(exportar)
        layout.addStretch()
        return panel

    def valores(self) -> dict:
        v = {clave: edit.text() for clave, edit in self._edits.items()}
        v.update({clave: combo.currentText() for clave, combo in self._combos.items()})
        return v

    # ------------------------------------------------------------------ resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        self.figura_vista = Figure(figsize=(8, 3.2), dpi=100)
        self.canvas_vista = CanvasNavegable(self.figura_vista)
        pagina_vista = QWidget()
        lv = QVBoxLayout(pagina_vista)
        ayuda = QLabel("Se actualiza sola a medida que cambiás cumbrera, normal a cumbrera, "
                       "altura o θ. Arrastrá el 3D para rotar, rueda del mouse para zoom.")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet(f"color: {MUTED};")
        lv.addWidget(ayuda)
        lv.addWidget(self.canvas_vista, 1)
        self.tabs.addTab(pagina_vista, "Vista de la nave")

        pagina_pres = QWidget()
        lp = QVBoxLayout(pagina_pres)
        selectores = QHBoxLayout()
        self.combo_direccion = QComboBox()
        self.combo_direccion.addItems(list(DIRECCIONES_VISTA))
        self.combo_gcpi = QComboBox()
        self.combo_gcpi.addItems(["GCpi+", "GCpi-"])
        self.combo_techo = QComboBox()
        self.combo_techo.addItems(["Succión", "Presión"])
        for texto, combo in (("Dirección de viento:", self.combo_direccion),
                             ("Presión interna:", self.combo_gcpi),
                             ("Caso de cubierta:", self.combo_techo)):
            selectores.addWidget(QLabel(texto))
            selectores.addWidget(combo)
        selectores.addStretch()
        lp.addLayout(selectores)
        self.figura_presiones = Figure(figsize=(11, 4.6), dpi=100)
        self.canvas_presiones = CanvasNavegable(self.figura_presiones)
        lp.addWidget(self.canvas_presiones, 1)
        self.tabs.addTab(pagina_pres, "Esquema de presiones")

        self.reporte = ReporteView()
        self.reporte.set_resultado(MENSAJE_INICIAL)
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ------------------------------------------------------------- vistas en vivo
    def _conectar_vista_en_vivo(self) -> None:
        for clave, edit in self._edits.items():
            if clave != "ciudad":
                edit.textChanged.connect(self._programar_redibujado)
        for combo in (*self._combos.values(), self.combo_direccion, self.combo_gcpi,
                      self.combo_techo):
            combo.currentTextChanged.connect(self._programar_redibujado)

    def _programar_redibujado(self, *_args) -> None:
        self._timer.start()

    def actualizar_vistas(self) -> None:
        """Redibuja la vista geométrica y el esquema de presiones sin esperar a «Calcular».
        Ante datos incompletos o inválidos deja un aviso: no propaga excepciones a la
        interfaz (se dispara en cada tecla)."""
        self._timer.stop()
        v = self.valores()
        nums = {c: a_float_o_none(v[c]) for c in CAMPOS_GEOMETRICOS}
        geo = None
        if all(x is not None for x in nums.values()):
            geo = visual_edificio.geometria_valida(
                nums["cumbrera"], nums["normal_cumbrera"], nums["altura"], nums["theta"])
        visual_edificio.dibujar(self.figura_vista, geo)
        self.canvas_vista.redibujar()

        try:
            self._ultimo_resultado = calcular_resultados(armar_args(v))
        except ErrorEntrada:
            self._ultimo_resultado = None
        except Exception:  # noqa: BLE001 -- defensa en profundidad (ver docstring)
            print("Error inesperado en actualizar_vistas:", file=sys.stderr)
            traceback.print_exc()
            logger.exception("Error inesperado en actualizar_vistas")
            self._ultimo_resultado = None

        direccion = DIRECCIONES_VISTA[self.combo_direccion.currentText()]
        zonas = (self._ultimo_resultado.resultados[direccion]
                 if self._ultimo_resultado is not None else None)
        visual_edificio.dibujar_esquema_presiones(
            self.figura_presiones, geo, zonas, direccion,
            self.combo_gcpi.currentText() == "GCpi+", self.combo_techo.currentText() == "Succión")
        self.canvas_presiones.redibujar()

    # -------------------------------------------------------------------- lógica
    def _on_clasificacion_cambiada(self, *_args) -> None:
        requiere = self._combos["clasificacion"].currentText() in CLASIFICACIONES_CON_ABERTURA
        self._edits["altura_abertura"].setEnabled(requiere)
        if not requiere:
            self._edits["altura_abertura"].clear()

    def _on_ciudad_o_riesgo(self, *_args) -> None:
        ciudad = self._combos["ciudad"].currentText()
        if ciudad == "(Personalizado)":
            return
        categoria = CategoriaRiesgo[self._combos["categoria_riesgo"].currentText()]
        self._edits["v"].setText(f"{v_por_ciudad(ciudad, categoria):.1f}")

    def restablecer(self) -> None:
        for clave, valor in VALORES_POR_DEFECTO.items():
            if clave in self._edits:
                self._edits[clave].setText(valor)
            else:
                self._combos[clave].setCurrentText(valor)
        self._on_clasificacion_cambiada()
        self.reporte.set_resultado(MENSAJE_INICIAL)

    def calcular(self) -> bool:
        """Genera el reporte de texto completo. Devuelve True si pudo calcular."""
        try:
            reporte = generar_reporte(armar_args(self.valores()))
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "Error de cálculo", mensaje_de_error(exc))
            return False
        self.reporte.set_resultado(reporte)
        self.tabs.setCurrentWidget(self.reporte)
        return True

    def exportar_pdf(self) -> None:
        try:
            args = armar_args(self.valores())
            resultado = calcular_resultados(args)
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "No se puede exportar", mensaje_de_error(exc))
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_edificio_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf.generar_memoria_pdf(
                ruta, args, resultado, DIRECCIONES_VISTA[self.combo_direccion.currentText()],
                self.combo_gcpi.currentText() == "GCpi+",
                self.combo_techo.currentText() == "Succión")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")

    # ------------------------------------------------------------------ reglamento
    def _ver_mapa_viento(self) -> None:
        pagina = reglamento.pagina_de_mapa(self._combos["ciudad"].currentText(),
                                           self._combos["categoria_riesgo"].currentText())
        try:
            imagen = reglamento.renderizar_pagina(pagina, dpi=150)
        except reglamento.ReglamentoNoDisponible as exc:
            QMessageBox.critical(self, "Reglamento", str(exc))
            return
        self._visor = VisorPagina(imagen, f"CIRSOC 102-25 — página {pagina}", self)
        self._visor.show()

    def _ver_reglamento_completo(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if not reglamento.RUTA_REGLAMENTO.exists():
            QMessageBox.critical(self, "Reglamento",
                                 f"No está el archivo:\n{reglamento.RUTA_REGLAMENTO}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(reglamento.RUTA_REGLAMENTO)))
