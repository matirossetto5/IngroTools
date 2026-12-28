"""Pestaña "Presión": conducción a presión (Darcy-Weisbach / Moody). Calcula la
perdida de carga de un tramo con el diametro indicado, selecciona el menor
diametro que cumple una velocidad maxima (y una perdida maxima opcional), o
calcula el caudal que pasa con una carga disponible.
Motor: `ingrohydra.core.presion` / `ingrohydra.procedimientos.presion`."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QTextBrowser,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ingrohydra.core.presion import REGIMENES
from ingrohydra.datos import presion as datos_presion
from ingrohydra.datos import rugosidad as datos_rugosidad
from ingrohydra.datos import viscosidad as datos_viscosidad
from ingrohydra.procedimientos import presion as proc
from ingrohydra.reporte import comun as reporte_comun
from ingrohydra.reporte import memoria_presion
from ingro_brand.ventana import PanelExportar

from ..widgets.diagrama import DiagramaPresion
from ..widgets.fields import combo, leer_numero, spin_float
from ..widgets.memoria_view import render_memoria

AUTOMATICO = "Automático (menor que cumpla)"
MODO_PERDIDA, MODO_CAUDAL = "Pérdida de carga", "Caudal para una carga disponible"


class PresionPage(QWidget):
    def __init__(self, parent=None, identificacion=None):
        super().__init__(parent)
        self._identificacion = identificacion or (lambda: None)
        self._ultimo_resultado = None
        self._ultimos_segmentos = None
        self._figuras: list = []  # (leyenda, copia del diagrama) del último cálculo

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_form())
        splitter.addWidget(self._build_resultado())
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([420, 640])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(splitter)
        self._on_material_cambiado()

    def _build_form(self) -> QWidget:
        contenido = QWidget()
        layout = QVBoxLayout(contenido)
        layout.setSpacing(12)

        grupo_fluido = QGroupBox("Fluido y material")
        f = QFormLayout(grupo_fluido)
        self.fluido = combo(list(datos_viscosidad.VISCOSIDAD_CINEMATICA))
        self.material = combo(list(datos_rugosidad.RUGOSIDAD_ABSOLUTA))
        self.material.currentIndexChanged.connect(self._on_material_cambiado)
        self.rugosidad_info = QLabel("")
        self.rugosidad_info.setObjectName("pageSubheader")
        f.addRow("Fluido", self.fluido)
        f.addRow("Material", self.material)
        f.addRow("Rugosidad e", self.rugosidad_info)
        layout.addWidget(grupo_fluido)

        grupo_tramo = QGroupBox("Tramo")
        t = QFormLayout(grupo_tramo)
        self.caudal = spin_float(0.001, 100000, 3, 50.0, 1.0, "l/s")
        self.longitud = spin_float(0.1, 1_000_000, 1, 100.0, 10.0, "m")
        self.suma_k = spin_float(0, 1000, 2, 0.0, 0.5)
        self.diametro = combo([AUTOMATICO] + [f"{d:g}" for d in datos_presion.DIAMETROS_MM],
                              editable=True)
        self.velocidad_max = spin_float(0.1, 20, 2, proc.VELOCIDAD_MAX_DEFECTO, 0.1, "m/s")
        self.perdida_max = spin_float(0, 100000, 2, 0.0, 0.5, "m (0 = sin límite)")
        self.modo = combo([MODO_PERDIDA, MODO_CAUDAL])
        self.carga = spin_float(0.01, 100000, 2, 10.0, 0.5, "m")
        t.addRow("Calcular", self.modo)
        t.addRow("Caudal Q", self.caudal)
        t.addRow("Carga disponible", self.carga)
        self._form_tramo = t
        self.modo.currentIndexChanged.connect(self._on_modo_cambiado)
        self._on_modo_cambiado()
        t.addRow("Longitud L", self.longitud)
        t.addRow("Σ K (accesorios)", self.suma_k)
        t.addRow("Diámetro interno [mm]", self.diametro)
        t.addRow("Velocidad máxima", self.velocidad_max)
        t.addRow("Pérdida máxima", self.perdida_max)
        layout.addWidget(grupo_tramo)

        boton = QPushButton("Calcular")
        boton.setObjectName("primaryButton")
        boton.clicked.connect(self._calcular)
        layout.addWidget(boton)
        layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(contenido)
        return scroll

    def _build_resultado(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)
        self.resumen = QLabel("Completá los datos y presioná Calcular.")
        self.resumen.setObjectName("pageSubheader")
        self.resumen.setWordWrap(True)
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Magnitud", "Valor", "Unidad"])
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setMaximumHeight(300)
        self.memoria_browser = QTextBrowser()
        self.memoria_browser.setOpenExternalLinks(False)
        self.diagrama = DiagramaPresion(height=280)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.diagrama, "Esquema")
        self.tabs.addTab(self.memoria_browser, "Memoria de cálculo")
        botones = QHBoxLayout()
        self.panel_exportar = PanelExportar(self.memoria_actual, "memoria_presion")
        self.panel_exportar.set_habilitado(False)
        botones.addWidget(self.panel_exportar)
        botones.addStretch()
        layout.addWidget(self.resumen)
        layout.addWidget(self.tabla)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(botones)
        return w

    def _on_modo_cambiado(self) -> None:
        inverso = self.modo.currentText() == MODO_CAUDAL
        self._form_tramo.setRowVisible(self.caudal, not inverso)
        self._form_tramo.setRowVisible(self.carga, inverso)

    def _on_material_cambiado(self) -> None:
        material = self.material.currentText()
        valor = datos_rugosidad.rugosidad(material)
        if isinstance(valor, tuple):
            texto = (f"{valor[0]:g}–{valor[1]:g} mm (se usa {valor[1]:g} mm, "
                     "el extremo que da más pérdida)")
        else:
            texto = f"{valor:g} mm"
        self.rugosidad_info.setText(texto)

    def memoria_actual(self):
        """Memoria del último cálculo en el formato común (None si todavía no se calculó)."""
        if self._ultimos_segmentos is None:
            return None
        return reporte_comun.memoria_de("Presión", self._ultimos_segmentos, self._identificacion(),
                                        self.figuras_memoria())

    def figuras_memoria(self) -> list[tuple[str, object]]:
        """Esquemas del último cálculo como imágenes para la memoria (PDF/Word)."""
        return [(leyenda, diagrama.imagen()) for leyenda, diagrama in self._figuras]

    def _calcular(self) -> None:
        self.diagrama.limpiar()  # si el cálculo falla no queda a la vista el esquema anterior
        fluido, material = self.fluido.currentText(), self.material.currentText()
        perdida_max = self.perdida_max.value() or None
        try:
            texto_d = self.diametro.currentText().strip()
            carga = self.carga.value() if self.modo.currentText() == MODO_CAUDAL else None
            automatico = texto_d in ("", AUTOMATICO)
            if carga is not None:
                if automatico:
                    raise ValueError("Para calcular el caudal hay que indicar el diámetro interno.")
                res = proc.caudal_disponible(carga, leer_numero(texto_d), self.longitud.value(), material, fluido,
                                             self.suma_k.value())
            elif automatico:
                res = proc.seleccionar_diametro(
                    self.caudal.value(), self.longitud.value(), material, fluido,
                    self.suma_k.value(), self.velocidad_max.value(), perdida_max)
                if res is None:
                    QMessageBox.warning(
                        self, "Sin solución",
                        "Ningún diámetro de la lista cumple la velocidad y la pérdida máximas.")
                    return
            else:
                res = proc.calcular_tramo(
                    self.caudal.value(), leer_numero(texto_d), self.longitud.value(), material, fluido,
                    self.suma_k.value())
        except ValueError as exc:
            QMessageBox.warning(self, "Datos inválidos", str(exc))
            return
        self._ultimo_resultado = res
        self._mostrar(res, perdida_max)
        self._figuras = [("Líneas de energía y piezométrica", self.diagrama.copia())]
        self._ultimos_segmentos = memoria_presion.memoria_presion_segmentos(
            res, fluido, material, proc.rugosidad_mm(material), datos_viscosidad.viscosidad(fluido),
            self.suma_k.value(), self.velocidad_max.value(), perdida_max, automatico, carga)
        render_memoria(self.memoria_browser, self._ultimos_segmentos)
        self.panel_exportar.set_habilitado(True)

    def _mostrar(self, res, perdida_max) -> None:
        cumple_v = res.velocidad <= self.velocidad_max.value()
        cumple_h = perdida_max is None or res.perdida_total <= perdida_max
        ok = cumple_v and cumple_h
        self.diagrama.mostrar(res, ok)
        color = "#1B7A3D" if ok else "#B03030"
        etiqueta = "CUMPLE" if ok else "NO CUMPLE"
        self.resumen.setTextFormat(Qt.RichText)
        self.resumen.setText(
            f"Q = {res.caudal * 1000:.2f} l/s &nbsp;·&nbsp; Ø {res.diametro * 1000:g} mm &nbsp;·&nbsp; V = {res.velocidad:.2f} m/s "
            f"&nbsp;·&nbsp; pérdida total = {res.perdida_total:.2f} m &nbsp;·&nbsp; "
            f"<span style='color:{color}; font-weight:700;'>{etiqueta}</span>"
            + ("<br><i>Régimen de transición: resultado orientativo.</i>"
               if res.regimen == "transicion" else ""))
        filas = [
            ("Caudal Q", f"{res.caudal * 1000:.3f}", "l/s"),
            ("Diámetro interno", f"{res.diametro * 1000:g}", "mm"),
            ("Velocidad V", f"{res.velocidad:.3f}", "m/s"),
            ("Reynolds Re", f"{res.reynolds:,.0f}", "—"),
            ("Régimen", REGIMENES[res.regimen], "—"),
            ("Rugosidad relativa e/D", f"{res.rugosidad_relativa:.6f}", "—"),
            ("Factor de fricción f (Colebrook)", f"{res.factor_friccion:.5f}", "—"),
            ("Pérdida por fricción hf", f"{res.perdida_friccion:.3f}", "m"),
            ("Pérdida localizada hm", f"{res.perdida_localizada:.3f}", "m"),
            ("Pérdida total H", f"{res.perdida_total:.3f}", "m"),
            ("Gradiente J = hf/L", f"{res.gradiente:.5f}", "m/m"),
            ("Caída de presión", f"{res.presion_perdida_kpa(datos_viscosidad.densidad(self.fluido.currentText())):.2f}", "kPa"),
        ]
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            for j, valor in enumerate(fila):
                self.tabla.setItem(i, j, QTableWidgetItem(valor))
