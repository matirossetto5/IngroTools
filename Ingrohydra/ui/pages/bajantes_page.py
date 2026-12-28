"""Pestaña "Bajantes": dimensionado de bajantes pluviales verticales por
tramo (flujo anular, Wyly-Eaton). Cada fila de la tabla de entrada es un
tramo de canaleta = una bajada (ver `core.bajante` / `procedimientos.bajantes`)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ingrohydra.core import bajante as bajante_mod
from ingrohydra.datos import bajantes as datos_bajantes
from ingrohydra.procedimientos import bajantes as proc_bajantes
from ingrohydra.reporte import memoria_bajantes as memoria_baj
from ingrohydra.reporte.memoria import texto_eficiencia
from ingro_brand.ventana import PanelExportar
from ingrohydra.reporte import comun as reporte_comun

from ..widgets.diagrama import DiagramaBajantes
from ..widgets.fields import leer_numero, spin_float
from ..widgets.memoria_view import render_memoria

_COLUMNAS_IN = ["Tramo", "Aporte (l/s)"]
_COLUMNAS_OUT = ["Tramo", "Nominal", "Ø interno (mm)", "Capacidad (l/s)", "Eficiencia", "Verifica"]


class BajantesPage(QWidget):
    def __init__(self, parent=None, identificacion=None, caudal_canales=None):
        super().__init__(parent)
        # Callable que devuelve el dict Obra/Comitente/Profesional (o None).
        self._identificacion = identificacion or (lambda: None)
        # Callable que devuelve (cantidad de bajadas, l/s de cada una) según la pestaña Canales (o None).
        self._caudal_canales = caudal_canales
        self._ultimos_segmentos = None
        self._figuras: list = []  # (leyenda, copia del diagrama) del último cálculo

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_form())
        splitter.addWidget(self._build_resultado())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([460, 640])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(splitter)

    def _build_form(self) -> QWidget:
        contenido = QWidget()
        layout = QVBoxLayout(contenido)
        layout.setSpacing(12)

        parametros = QGroupBox("Método (flujo anular, Wyly-Eaton)")
        form = QFormLayout(parametros)
        self.factor_llenado = spin_float(0.05, 1.0, 2, bajante_mod.FACTOR_LLENADO_DEFECTO, 0.01)
        self.rugosidad = spin_float(0.01, 5.0, 2, bajante_mod.RUGOSIDAD_DEFECTO_MM, 0.05, "mm")
        form.addRow("Factor de llenado f", self.factor_llenado)
        form.addRow("Rugosidad de pared k", self.rugosidad)
        nota = QLabel(
            "f recomendado: 0.33 (bajada recta) · 0.20 (con quiebres/offsets). "
            f"Diámetros comerciales disponibles: {', '.join(n for n, _ in datos_bajantes.diametros_comerciales())} mm."
        )
        nota.setWordWrap(True)
        nota.setObjectName("pageSubheader")
        form.addRow(nota)
        self.aviso_llenado = QLabel("")
        self.aviso_llenado.setWordWrap(True)
        self.aviso_llenado.setStyleSheet("color: #92400e; font-size: 12px;")
        self.aviso_llenado.setVisible(False)
        form.addRow(self.aviso_llenado)
        self.factor_llenado.valueChanged.connect(self._actualizar_aviso_llenado)
        layout.addWidget(parametros)

        tabla_grupo = QGroupBox("Tramos (cada tramo = una bajada)")
        tabla_layout = QVBoxLayout(tabla_grupo)
        self.tabla = QTableWidget(0, len(_COLUMNAS_IN))
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS_IN)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        tabla_layout.addWidget(self.tabla)

        botones_tabla = QHBoxLayout()
        agregar = QPushButton("+ Agregar tramo")
        quitar = QPushButton("Quitar tramo seleccionado")
        agregar.clicked.connect(self._agregar_fila)
        quitar.clicked.connect(self._quitar_fila)
        botones_tabla.addWidget(agregar)
        botones_tabla.addWidget(quitar)
        if self._caudal_canales is not None:
            traer = QPushButton("Traer de Canales")
            traer.setToolTip("Reemplaza la lista por las bajadas y el caudal por tramo de la pestaña Canales.")
            traer.clicked.connect(self._traer_de_canales)
            botones_tabla.addWidget(traer)
        botones_tabla.addStretch()
        tabla_layout.addLayout(botones_tabla)
        layout.addWidget(tabla_grupo)

        self.boton_calcular = QPushButton("Calcular")
        self.boton_calcular.setObjectName("primaryButton")
        self.boton_calcular.clicked.connect(self._calcular)
        layout.addWidget(self.boton_calcular)
        layout.addStretch()

        self._agregar_fila("Bajada 1", 5.0)
        return contenido

    def _build_resultado(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)

        self.tabla_resultado = QTableWidget(0, len(_COLUMNAS_OUT))
        self.tabla_resultado.setHorizontalHeaderLabels(_COLUMNAS_OUT)
        self.tabla_resultado.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla_resultado.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla_resultado.setMaximumHeight(180)

        self.memoria_browser = QTextBrowser()
        self.diagrama = DiagramaBajantes(height=300)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.diagrama, "Esquema")
        self.tabs.addTab(self.memoria_browser, "Memoria de cálculo")

        botones = QHBoxLayout()
        self.panel_exportar = PanelExportar(self.memoria_actual, "memoria_bajantes")
        self.panel_exportar.set_habilitado(False)
        botones.addWidget(self.panel_exportar)
        botones.addStretch()

        layout.addWidget(self.tabla_resultado)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(botones)
        return w

    def _actualizar_aviso_llenado(self, f: float) -> None:
        """EN 12056-3 recomienda f = 0,33 (bajante recta) como máximo; la capacidad crece con
        f^(5/3): con f = 1,0 sería ~6 veces la de f = 0,33."""
        if f > bajante_mod.FACTOR_LLENADO_DEFECTO + 1e-9:
            mult = (f / bajante_mod.FACTOR_LLENADO_DEFECTO) ** (5.0 / 3.0)
            self.aviso_llenado.setText(
                f"⚠ f = {f:.2f} supera el máximo recomendado ({bajante_mod.FACTOR_LLENADO_DEFECTO:g}, EN 12056-3): "
                f"la capacidad calculada es {mult:.1f} veces la de f = {bajante_mod.FACTOR_LLENADO_DEFECTO:g} y la "
                "bajante podría sifonar. Usar solo si lo respalda un ensayo o la norma local.")
            self.aviso_llenado.setVisible(True)
        else:
            self.aviso_llenado.setVisible(False)

    # -------------------------------------------------------------------- tabla
    def _agregar_fila(self, nombre: str = "", aporte_ls: float = 0.0) -> None:
        fila = self.tabla.rowCount()
        self.tabla.insertRow(fila)
        nombre = nombre or f"Bajada {fila + 1}"
        self.tabla.setItem(fila, 0, QTableWidgetItem(nombre))
        self.tabla.setItem(fila, 1, QTableWidgetItem(f"{aporte_ls:.2f}"))

    def _traer_de_canales(self) -> None:
        cantidad, ls = self._caudal_canales()
        self.tabla.setRowCount(0)
        for i in range(cantidad):
            self._agregar_fila(f"Bajada {i + 1}", round(ls, 2))

    def _quitar_fila(self) -> None:
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()}, reverse=True)
        for fila in filas:
            self.tabla.removeRow(fila)

    # --------------------------------------------------------------------- calc
    def memoria_actual(self):
        """Memoria del último cálculo en el formato común (None si todavía no se calculó)."""
        if self._ultimos_segmentos is None:
            return None
        return reporte_comun.memoria_de("Bajantes", self._ultimos_segmentos, self._identificacion(),
                                        self.figuras_memoria())

    def figuras_memoria(self) -> list[tuple[str, object]]:
        """Esquemas del último cálculo como imágenes para la memoria (PDF/Word)."""
        return [(leyenda, diagrama.imagen()) for leyenda, diagrama in self._figuras]

    def _calcular(self) -> None:
        self.diagrama.limpiar()  # si el cálculo falla no queda a la vista el esquema anterior
        aportes = []
        for fila in range(self.tabla.rowCount()):
            nombre_item = self.tabla.item(fila, 0)
            aporte_item = self.tabla.item(fila, 1)
            nombre = (nombre_item.text() if nombre_item else "").strip() or f"Bajada {fila + 1}"
            try:
                aporte_ls = leer_numero(aporte_item.text() if aporte_item else "0")
            except ValueError:
                QMessageBox.warning(self, "Datos inválidos",
                                     f"El aporte de '{nombre}' no es un número válido.")
                return
            if aporte_ls < 0:
                QMessageBox.warning(self, "Datos inválidos",
                                     f"El aporte de '{nombre}' no puede ser negativo.")
                return
            aportes.append((nombre, aporte_ls / 1000.0))

        if not aportes:
            QMessageBox.warning(self, "Sin tramos", "Agregá al menos un tramo.")
            return

        factor = self.factor_llenado.value()
        rugosidad = self.rugosidad.value()
        try:
            resultados = proc_bajantes.dimensionar_tramos(aportes, factor, rugosidad)
        except ValueError as exc:
            QMessageBox.warning(self, "Datos inválidos", str(exc))
            return

        self.tabla_resultado.setRowCount(len(resultados))
        for fila, r in enumerate(resultados):
            valores = [
                r.tramo, r.nominal, f"{r.diametro_mm:.1f}",
                f"{r.detalle['capacidad_ls']:.2f}", texto_eficiencia(r.eficiencia),
                "OK" if r.verifica else "NO",
            ]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                if col == 5:
                    item.setForeground(Qt.darkGreen if r.verifica else Qt.darkRed)
                self.tabla_resultado.setItem(fila, col, item)

        segmentos = memoria_baj.memoria_bajantes_segmentos(
            resultados, factor, rugosidad)
        self._ultimos_segmentos = segmentos
        render_memoria(self.memoria_browser, segmentos)
        self.diagrama.mostrar(resultados, factor)
        self._figuras = [("Bajantes y sección crítica (flujo anular)", self.diagrama.copia())]

        self.panel_exportar.set_habilitado(True)

