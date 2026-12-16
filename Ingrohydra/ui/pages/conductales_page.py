"""Pestaña "Conductales": red de cañería pluvial por tramos (método
racional + Manning a sección llena), con superficie acumulada, selección
automática o fija de diámetro, cotas encadenadas, tapada, verificación por
eficiencia y resumen de costos (`procedimientos.conductales`)."""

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

from ingrohydra.reporte.memoria import texto_eficiencia
from ingrohydra.datos import intensidad_lluvia as datos_lluvia
from ingrohydra.procedimientos import conductales as proc_conductales
from ingrohydra.reporte import memoria_conductales as memoria_cond
from ingro_brand.ventana import PanelExportar
from ingrohydra.reporte import comun as reporte_comun

from ..widgets.diagrama import DiagramaConductales
from ..widgets.fields import aviso_lluvia, combo_buscable, spin_float
from ..widgets.memoria_view import render_memoria

PERSONALIZADO = "Personalizado"

_COLUMNAS_IN = [
    "Nombre", "Longitud (m)", "Ancho infl. (m)", "Largo infl. (m)",
    "Ø (mm, vacío=auto)", "Pendiente (m/m)", "n", "Cant.",
    "Cota proyecto (m)", "Cota inicial (m, vacío=encadena)",
]
_COLUMNAS_OUT = [
    "Tramo", "Sta (m²)", "Ø (mm)", "V (m/s)", "Qbi (m³/s)", "Qc (m³/s)",
    "Ef.", "Verifica", "Cf (m)", "Tapada (m)",
]

_DEFECTOS = ["Tramo 1", "10", "5", "4", "", "0.010", "0.009", "1", "0.00", ""]


class ConductalesPage(QWidget):
    def __init__(self, parent=None, identificacion=None):
        super().__init__(parent)
        # Callable que devuelve el dict Obra/Comitente/Profesional (o None).
        self._identificacion = identificacion or (lambda: None)
        self._ultimos_resultados = None
        self._ultimos_segmentos = None
        self._figuras: list = []  # (leyenda, copia del diagrama) del último cálculo

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_form())
        splitter.addWidget(self._build_resultado())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([560, 640])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(splitter)
        self._on_localidad_cambiada()

    def _build_form(self) -> QWidget:
        contenido = QWidget()
        layout = QVBoxLayout(contenido)
        layout.setSpacing(12)

        intensidad_grupo = QGroupBox("Intensidad de diseño")
        form = QFormLayout(intensidad_grupo)
        localidades = datos_lluvia.localidades() + [PERSONALIZADO]
        self.localidad = combo_buscable(localidades)
        self.localidad.currentTextChanged.connect(self._on_localidad_cambiada)
        self.intensidad = spin_float(0, 500, 1, 200.0, 1.0, "mm/h")
        form.addRow("Localidad", self.localidad)
        form.addRow("Intensidad I", self.intensidad)
        self.aviso_localidad = aviso_lluvia()
        form.addRow(self.aviso_localidad)
        layout.addWidget(intensidad_grupo)

        tabla_grupo = QGroupBox("Tramos de la red (aguas arriba → aguas abajo)")
        tabla_layout = QVBoxLayout(tabla_grupo)
        self.tabla = QTableWidget(0, len(_COLUMNAS_IN))
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS_IN)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        tabla_layout.addWidget(self.tabla)

        botones_tabla = QHBoxLayout()
        agregar = QPushButton("+ Agregar tramo")
        quitar = QPushButton("Quitar tramo seleccionado")
        agregar.clicked.connect(lambda: self._agregar_fila())
        quitar.clicked.connect(self._quitar_fila)
        botones_tabla.addWidget(agregar)
        botones_tabla.addWidget(quitar)
        botones_tabla.addStretch()
        tabla_layout.addLayout(botones_tabla)
        layout.addWidget(tabla_grupo)

        self.boton_calcular = QPushButton("Calcular")
        self.boton_calcular.setObjectName("primaryButton")
        self.boton_calcular.clicked.connect(self._calcular)
        layout.addWidget(self.boton_calcular)
        layout.addStretch()

        self._agregar_fila(_DEFECTOS)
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

        self.resumen_costos = QLabel("")
        self.resumen_costos.setObjectName("pageSubheader")
        self.resumen_costos.setWordWrap(True)

        self.avisos_tramos = QLabel("")
        self.avisos_tramos.setWordWrap(True)
        self.avisos_tramos.setStyleSheet("color: #92400e; font-size: 12px;")
        self.avisos_tramos.setVisible(False)

        tabs = QTabWidget()
        self.diagrama_perfil = DiagramaConductales(height=280)
        tabs.addTab(self.diagrama_perfil, "Perfil longitudinal")
        self.memoria_browser = QTextBrowser()
        tabs.addTab(self.memoria_browser, "Memoria de cálculo")

        botones = QHBoxLayout()
        self.panel_exportar = PanelExportar(self.memoria_actual, "memoria_conductales")
        self.panel_exportar.set_habilitado(False)
        self.boton_pdf = self.panel_exportar.botones["pdf"]
        self.boton_word = self.panel_exportar.botones["docx"]
        self.boton_txt = self.panel_exportar.botones["txt"]
        botones.addWidget(self.panel_exportar)
        botones.addStretch()

        layout.addWidget(self.tabla_resultado)
        layout.addWidget(self.resumen_costos)
        layout.addWidget(self.avisos_tramos)
        layout.addWidget(tabs, 1)
        layout.addLayout(botones)
        return w

    def _on_localidad_cambiada(self) -> None:
        localidad = self.localidad.currentText()
        personalizado = localidad not in datos_lluvia.localidades()
        self.aviso_localidad.setVisible(datos_lluvia.es_estimada(localidad))
        self.intensidad.setReadOnly(not personalizado)
        if not personalizado:
            self.intensidad.setValue(datos_lluvia.valor_diseno(localidad))

    # -------------------------------------------------------------------- tabla
    def _agregar_fila(self, valores: list[str] | None = None) -> None:
        fila = self.tabla.rowCount()
        self.tabla.insertRow(fila)
        valores = valores or [f"Tramo {fila + 1}", "10", "5", "4", "", "0.010", "0.009", "1", "0.00", ""]
        for col, valor in enumerate(valores):
            self.tabla.setItem(fila, col, QTableWidgetItem(str(valor)))

    def _quitar_fila(self) -> None:
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()}, reverse=True)
        for fila in filas:
            self.tabla.removeRow(fila)

    # --------------------------------------------------------------------- calc
    def _texto(self, fila: int, col: int) -> str:
        item = self.tabla.item(fila, col)
        return item.text().strip() if item else ""

    def _leer_tramos(self) -> list[proc_conductales.TramoConductal] | None:
        tramos = []
        for fila in range(self.tabla.rowCount()):
            nombre = self._texto(fila, 0) or f"Tramo {fila + 1}"
            try:
                longitud = float(self._texto(fila, 1))
                ancho_influencia = float(self._texto(fila, 2))
                largo_influencia = float(self._texto(fila, 3))
                diametro_txt = self._texto(fila, 4)
                diametro_mm = float(diametro_txt) if diametro_txt else None
                pendiente = float(self._texto(fila, 5))
                n = float(self._texto(fila, 6))
                cantidad = int(float(self._texto(fila, 7)))
                cota_proyecto = float(self._texto(fila, 8) or 0.0)
                cota_inicial_txt = self._texto(fila, 9)
                cota_inicial = float(cota_inicial_txt) if cota_inicial_txt else None
            except ValueError:
                QMessageBox.warning(self, "Datos inválidos",
                                     f"Revisá los valores numéricos del tramo '{nombre}'.")
                return None
            tramos.append(proc_conductales.TramoConductal(
                nombre=nombre, longitud=longitud, ancho_influencia=ancho_influencia,
                largo_influencia=largo_influencia, diametro_mm=diametro_mm,
                pendiente=pendiente, n=n, cantidad=cantidad,
                cota_proyecto=cota_proyecto, cota_inicial=cota_inicial,
            ))
        return tramos

    def memoria_actual(self):
        """Memoria del último cálculo en el formato común (None si todavía no se calculó)."""
        if self._ultimos_segmentos is None:
            return None
        return reporte_comun.memoria_de("Conductales", self._ultimos_segmentos, self._identificacion(),
                                        self.figuras_memoria())

    def figuras_memoria(self) -> list[tuple[str, object]]:
        """Esquemas del último cálculo como imágenes para la memoria (PDF/Word)."""
        return [(leyenda, diagrama.imagen()) for leyenda, diagrama in self._figuras]

    def _calcular(self) -> None:
        tramos = self._leer_tramos()
        if tramos is None:
            return
        if not tramos:
            QMessageBox.warning(self, "Sin tramos", "Agregá al menos un tramo.")
            return

        intensidad = self.intensidad.value()
        try:
            resultados = proc_conductales.calcular_red(tramos, intensidad)
        except ValueError as exc:
            QMessageBox.warning(self, "Datos inválidos", str(exc))
            return

        self.tabla_resultado.setRowCount(len(resultados))
        for fila, r in enumerate(resultados):
            valores = [
                r.nombre, f"{r.superficie_acumulada:.1f}", f"{r.diametro_mm:.0f}",
                f"{r.velocidad:.2f}", f"{r.caudal_evacuar:.4f}", f"{r.capacidad:.4f}",
                texto_eficiencia(r.eficiencia), "OK" if r.verifica else "NO",
                f"{r.cota_final:.2f}", f"{r.tapada:.2f}",
            ]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                if col == 7:
                    item.setForeground(Qt.darkGreen if r.verifica else Qt.darkRed)
                self.tabla_resultado.setItem(fila, col, item)

        costos = proc_conductales.resumen_costos(resultados)
        if costos["costo_total"] > 0 or costos["sin_precio"]:
            texto = (f"Longitud total: {costos['longitud_total']:.1f} m · "
                     f"Costo total: ${costos['costo_total']:,.0f}")
            if costos["sin_precio"]:
                faltan = ", ".join(f"Ø{d:.0f}" for d in costos["sin_precio"])
                texto += f" · Sin precio cargado: {faltan} mm"
            self.resumen_costos.setText(texto)
        else:
            self.resumen_costos.setText(f"Longitud total: {costos['longitud_total']:.1f} m")

        avisos = [f"⚠ {r.nombre}: {a}" for r in resultados for a in r.avisos]
        self.avisos_tramos.setText("\n".join(avisos))
        self.avisos_tramos.setVisible(bool(avisos))

        segmentos = memoria_cond.memoria_conductales_segmentos(
            resultados, intensidad, self._identificacion())
        self._ultimos_resultados = resultados
        self._ultimos_segmentos = segmentos
        render_memoria(self.memoria_browser, segmentos)

        t0 = tramos[0]
        self.diagrama_perfil.mostrar(resultados, {
            "I": intensidad, "S": t0.pendiente, "n": t0.n, "cantidad": t0.cantidad,
        })
        self._figuras = [("Perfil longitudinal de la red", self.diagrama_perfil.copia())]

        self.panel_exportar.set_habilitado(True)

