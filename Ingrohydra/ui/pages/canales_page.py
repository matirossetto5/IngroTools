"""Pestaña "Canales": canaletas rectangular, trapezoidal y circular
(Manning) + aporte pluvial + memoria de cálculo. Traducción a PySide6 de
`gui/app.py::EditorCorreaFrame`... (Ingrohydra original, Tkinter), llamando
al mismo motor de cálculo sin cambios (`ingrohydra.procedimientos.canales`,
`ingrohydra.core.lluvia`, `ingrohydra.core.cubierta`)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from ingrohydra.core import cubierta as cubierta_mod
from ingrohydra.core.lluvia import aporte as calcular_aporte
from ingrohydra.datos import intensidad_lluvia as datos_lluvia
from ingrohydra.datos import manning as datos_manning
from ingrohydra.procedimientos import canales
from ingrohydra.reporte import memoria as memoria_mod
from ingrohydra.reporte import word as word_mod

from ..widgets.diagrama import DiagramaCaptacion, DiagramaCanal
from ..widgets.fields import aviso_lluvia, combo, combo_buscable, spin_float, spin_int
from ..widgets.memoria_view import render_memoria

PERSONALIZADO = "Personalizado"
MODO_AREA_DIRECTA = "Área directa"
MODO_FALDON = "Medidas de faldón"


class CanalesPage(QWidget):
    def __init__(self, parent=None, identificacion=None):
        super().__init__(parent)
        # Callable que devuelve el dict Obra/Comitente/Profesional (o None).
        self._identificacion = identificacion or (lambda: None)
        self._ultimo_resultado = None
        self._ultimo_segmentos = None

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_form())
        splitter.addWidget(self._build_resultado())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([420, 640])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(splitter)

        self._on_tipo_cambiado()
        self._on_modo_area_cambiado()
        self._on_material_cambiado()
        self._on_localidad_cambiada()
        self._conectar_vivo()
        self._actualizar_vivo()

    # ------------------------------------------------------------- formulario
    def _build_form(self) -> QWidget:
        contenido = QWidget()
        layout = QVBoxLayout(contenido)
        layout.setSpacing(12)

        layout.addWidget(self._grupo_tipo())
        layout.addWidget(self._grupo_geometria())
        layout.addWidget(self._grupo_hidraulica())
        layout.addWidget(self._grupo_aporte())

        self.boton_calcular = QPushButton("Calcular")
        self.boton_calcular.setObjectName("primaryButton")
        self.boton_calcular.clicked.connect(self._calcular)
        layout.addWidget(self.boton_calcular)
        layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(contenido)
        return scroll

    def _grupo_tipo(self) -> QGroupBox:
        grupo = QGroupBox("Tipo de canal")
        self.combo_tipo = combo(["Rectangular", "Trapezoidal", "Circular"])
        self.combo_tipo.currentIndexChanged.connect(self._on_tipo_cambiado)
        layout = QFormLayout(grupo)
        layout.addRow("Sección", self.combo_tipo)
        return grupo

    def _grupo_geometria(self) -> QGroupBox:
        grupo = QGroupBox("Geometría de la sección")
        self.stack_geometria = QStackedWidget()
        self.stack_geometria.addWidget(self._form_rectangular())
        self.stack_geometria.addWidget(self._form_trapezoidal())
        self.stack_geometria.addWidget(self._form_circular())
        self.info_derivados = QLabel("")
        self.info_derivados.setObjectName("pageSubheader")
        self.info_derivados.setWordWrap(True)
        layout = QVBoxLayout(grupo)
        layout.addWidget(self.stack_geometria)
        layout.addWidget(self.info_derivados)
        return grupo

    def _form_rectangular(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.rect_base = spin_float(0.01, 10, 3, 0.48, 0.01, "m")
        self.rect_misma_altura = QCheckBox("Misma altura en ambos lados")
        self.rect_misma_altura.setChecked(True)
        self.rect_misma_altura.toggled.connect(self._on_misma_altura_toggled)
        self.rect_altura = spin_float(0.01, 5, 3, 0.10, 0.01, "m")
        self.rect_altura_izq = spin_float(0.01, 5, 3, 0.10, 0.01, "m")
        self.rect_altura_der = spin_float(0.01, 5, 3, 0.10, 0.01, "m")
        self.rect_altura_izq.setVisible(False)
        self.rect_altura_der.setVisible(False)
        self.rect_pestana_izq = spin_float(0, 0.2, 3, 0.0, 0.005, "m")
        self.rect_pestana_der = spin_float(0, 0.2, 3, 0.0, 0.005, "m")
        self.rect_factor_capacidad = spin_int(1, 100, 50, "%")

        f.addRow("Base b", self.rect_base)
        f.addRow(self.rect_misma_altura)
        f.addRow("Altura de pared", self.rect_altura)
        f.addRow("Altura pared izquierda", self.rect_altura_izq)
        f.addRow("Altura pared derecha", self.rect_altura_der)
        f.addRow("Pestaña izquierda", self.rect_pestana_izq)
        f.addRow("Pestaña derecha", self.rect_pestana_der)
        f.addRow("Factor de capacidad", self.rect_factor_capacidad)
        return w

    def _form_trapezoidal(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.trap_base = spin_float(0.01, 10, 3, 0.40, 0.01, "m")
        self.trap_ancho_superior = spin_float(0.01, 10, 3, 0.60, 0.01, "m")
        self.trap_altura = spin_float(0.01, 5, 3, 0.15, 0.01, "m")
        self.trap_factor_capacidad = spin_int(1, 100, 50, "%")
        f.addRow("Base b", self.trap_base)
        f.addRow("Ancho superior T", self.trap_ancho_superior)
        f.addRow("Altura del canal", self.trap_altura)
        f.addRow("Factor de capacidad", self.trap_factor_capacidad)
        return w

    def _form_circular(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.circ_diametro = spin_float(0.01, 3, 3, 0.20, 0.01, "m")
        self.circ_llenado = spin_float(0.01, 1.0, 2, 0.70, 0.05)
        self.circ_factor = spin_int(1, 100, 100, "%")
        f.addRow("Diámetro D", self.circ_diametro)
        f.addRow("Grado de llenado y/D", self.circ_llenado)
        f.addRow("Factor de capacidad", self.circ_factor)
        return w

    def _grupo_hidraulica(self) -> QGroupBox:
        grupo = QGroupBox("Hidráulica (Manning)")
        layout = QFormLayout(grupo)
        self.pendiente = spin_float(0.0001, 1.0, 4, 0.005, 0.0005)
        materiales = datos_manning.materiales() + [PERSONALIZADO]
        self.material = combo(materiales)
        self.material.setCurrentText("Metal galvanizado")
        self.material.currentIndexChanged.connect(self._on_material_cambiado)
        self.n_manning = spin_float(0.001, 0.1, 4, 0.016, 0.001)
        layout.addRow("Pendiente S", self.pendiente)
        layout.addRow("Material", self.material)
        layout.addRow("Coef. de Manning n", self.n_manning)
        return grupo

    def _grupo_aporte(self) -> QGroupBox:
        grupo = QGroupBox("Aporte pluvial")
        layout = QFormLayout(grupo)

        self.combo_modo_area = combo([MODO_AREA_DIRECTA, MODO_FALDON])
        self.combo_modo_area.currentIndexChanged.connect(self._on_modo_area_cambiado)
        layout.addRow("Área de influencia", self.combo_modo_area)

        self.stack_area = QStackedWidget()
        self.stack_area.addWidget(self._form_area_directa())
        self.stack_area.addWidget(self._form_faldon())
        layout.addRow(self.stack_area)

        self.n_tramos = spin_int(1, 50, 1)
        layout.addRow("Cantidad de tramos (bajadas)", self.n_tramos)

        localidades = datos_lluvia.localidades() + [PERSONALIZADO]
        self.localidad = combo_buscable(localidades)
        self.localidad.currentTextChanged.connect(self._on_localidad_cambiada)
        layout.addRow("Localidad", self.localidad)
        self.aviso_localidad = aviso_lluvia()
        layout.addRow(self.aviso_localidad)

        self.intensidad = spin_float(0, 500, 1, 200.0, 1.0, "mm/h")
        layout.addRow("Intensidad de diseño I", self.intensidad)

        self.coef_escurrimiento = spin_float(0.01, 1.0, 2, 1.0, 0.05)
        layout.addRow("Coef. de escurrimiento C", self.coef_escurrimiento)
        return grupo

    def _form_area_directa(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.area_directa = spin_float(0.01, 100000, 2, 304.0, 1.0, "m²")
        f.addRow("Área A", self.area_directa)
        return w

    def _form_faldon(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.faldon_largo = spin_float(0.01, 1000, 2, 20.0, 0.5, "m")
        self.faldon_ancho = spin_float(0.01, 1000, 2, 15.0, 0.5, "m")
        f.addRow("Largo del faldón", self.faldon_largo)
        f.addRow("Ancho del faldón", self.faldon_ancho)
        return w

    # --------------------------------------------------------------- resultado
    def _build_resultado(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(0, 0, 0, 0)

        self.resumen = QLabel("Completá los datos y presioná Calcular.")
        self.resumen.setObjectName("pageSubheader")
        self.resumen.setWordWrap(True)

        self.aviso_memoria = QLabel(
            "Cambiaste datos después de calcular: la memoria y la exportación "
            "corresponden al último cálculo. Presioná Calcular para actualizarlas.")
        self.aviso_memoria.setWordWrap(True)
        self.aviso_memoria.setStyleSheet("color: #92400e; font-size: 12px;")
        self.aviso_memoria.setVisible(False)

        tabs = QTabWidget()

        tab_esquema = QWidget()
        esquema_layout = QVBoxLayout(tab_esquema)
        esquema_layout.setContentsMargins(4, 4, 4, 4)
        esquema_splitter = QSplitter(Qt.Vertical)
        self.diagrama_captacion = DiagramaCaptacion(height=220)
        self.diagrama_canal = DiagramaCanal(height=280)
        esquema_splitter.addWidget(self.diagrama_captacion)
        esquema_splitter.addWidget(self.diagrama_canal)
        esquema_splitter.setStretchFactor(0, 2)
        esquema_splitter.setStretchFactor(1, 3)
        esquema_layout.addWidget(esquema_splitter)
        tabs.addTab(tab_esquema, "Esquema")

        self.memoria_browser = QTextBrowser()
        self.memoria_browser.setOpenExternalLinks(False)
        tabs.addTab(self.memoria_browser, "Memoria de cálculo")

        botones = QHBoxLayout()
        self.boton_txt = QPushButton("Exportar memoria (.txt)")
        self.boton_word = QPushButton("Exportar a Word (.docx)")
        self.boton_txt.clicked.connect(self._exportar_txt)
        self.boton_word.clicked.connect(self._exportar_word)
        self.boton_txt.setEnabled(False)
        self.boton_word.setEnabled(False)
        botones.addWidget(self.boton_txt)
        botones.addWidget(self.boton_word)
        botones.addStretch()

        layout.addWidget(self.resumen)
        layout.addWidget(self.aviso_memoria)
        layout.addWidget(tabs, 1)
        layout.addLayout(botones)
        return w

    # ------------------------------------------------------------------ eventos
    def _on_tipo_cambiado(self) -> None:
        self.stack_geometria.setCurrentIndex(self.combo_tipo.currentIndex())

    def _on_misma_altura_toggled(self, activo: bool) -> None:
        self.rect_altura.setVisible(activo)
        self.rect_altura_izq.setVisible(not activo)
        self.rect_altura_der.setVisible(not activo)

    def _on_modo_area_cambiado(self) -> None:
        self.stack_area.setCurrentIndex(self.combo_modo_area.currentIndex())

    def _on_material_cambiado(self) -> None:
        material = self.material.currentText()
        personalizado = material == PERSONALIZADO
        self.n_manning.setReadOnly(not personalizado)
        if not personalizado:
            self.n_manning.setValue(datos_manning.coeficiente(material))

    def _on_localidad_cambiada(self) -> None:
        localidad = self.localidad.currentText()
        personalizado = localidad not in datos_lluvia.localidades()
        self.aviso_localidad.setVisible(datos_lluvia.es_estimada(localidad))
        self.intensidad.setReadOnly(not personalizado)
        if not personalizado:
            self.intensidad.setValue(datos_lluvia.valor_diseno(localidad))

    # ------------------------------------------------------------ cálculo en vivo
    def _conectar_vivo(self) -> None:
        """Cualquier cambio del formulario redibuja los esquemas y la tira de
        resultados (como la GUI Tkinter original); la memoria sigue
        requiriendo Calcular."""
        for w in self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(self._actualizar_vivo)
        for w in self.findChildren(QSpinBox):
            w.valueChanged.connect(self._actualizar_vivo)
        for w in self.findChildren(QComboBox):
            w.currentTextChanged.connect(self._actualizar_vivo)
        for w in self.findChildren(QCheckBox):
            w.toggled.connect(self._actualizar_vivo)

    def _actualizar_vivo(self, *_args) -> None:
        self._mostrar_derivados()
        if self._ultimo_segmentos is not None:
            self.aviso_memoria.setVisible(True)
        try:
            resultado = self._resolver_canal()
            aporte = self._resolver_aporte()
        except (ValueError, ZeroDivisionError):
            self.resumen.setText("Revisá los datos: hay valores incompletos o inválidos.")
            self.diagrama_canal.limpiar()
            self.diagrama_captacion.limpiar()
            return
        self._pintar(resultado, aporte)

    def _pintar(self, resultado, aporte) -> None:
        """Tira de resultados (Q canal vs Q a evacuar) y esquemas."""
        n_tramos = self.n_tramos.value()
        q_evacuar = aporte.caudal_m3s / n_tramos if n_tramos > 1 else aporte.caudal_m3s
        verifica = canales.verificar(resultado.caudal, q_evacuar)
        etiqueta = "VERIFICA" if verifica else "NO VERIFICA"
        color = "#1B7A3D" if verifica else "#B03030"
        self.resumen.setText(
            f"Q canal = {resultado.caudal:.4f} m³/s &nbsp;·&nbsp; "
            f"Q a evacuar = {q_evacuar:.4f} m³/s &nbsp;·&nbsp; "
            f"<span style='color:{color}; font-weight:700;'>{etiqueta}</span>"
        )
        self.resumen.setTextFormat(Qt.RichText)

        self.diagrama_canal.mostrar(
            f"Canal {self.combo_tipo.currentText().lower()}",
            self._geometria_dibujo(), verifica=verifica)
        subtitulo = f"{n_tramos} tramo(s)" if n_tramos > 1 else None
        self.diagrama_captacion.mostrar(
            aporte.area_m2, aporte.intensidad_mmh, n_tramos,
            aporte.caudal_lmin / 60.0, q_evacuar * 1000.0,
            verifica=verifica, subtitulo=subtitulo)

    def _mostrar_derivados(self) -> None:
        """Valores que salen de la geometría ingresada (talud, tirante de
        diseño y revancha), igual que la línea de derivados de la GUI Tkinter."""
        tipo = self.combo_tipo.currentText()
        texto = ""
        if tipo == "Trapezoidal":
            altura = self.trap_altura.value()
            if altura > 0:
                factor = self.trap_factor_capacidad.value() / 100.0
                talud = ((self.trap_ancho_superior.value() - self.trap_base.value()) / 2) / altura
                tirante = factor * altura
                texto = (f"Talud Z = {talud:.3f} (H:1V) · tirante de diseño y = {tirante:.3f} m "
                         f"= {factor * 100:.0f}% de {altura:.3f} m (revancha {altura - tirante:.3f} m)")
                if talud < 0:
                    texto += " → el ancho superior debe ser ≥ la base"
        elif tipo == "Rectangular":
            factor = self.rect_factor_capacidad.value() / 100.0
            if self.rect_misma_altura.isChecked():
                h_min = self.rect_altura.value()
            else:
                h_min = min(self.rect_altura_izq.value(), self.rect_altura_der.value())
            tirante = factor * h_min
            texto = (f"Tirante de diseño y = {tirante:.3f} m = {factor * 100:.0f}% de "
                     f"{h_min:.3f} m (revancha {h_min - tirante:.3f} m)")
        self.info_derivados.setText(texto)

    # -------------------------------------------------------------------- calc
    def _calcular(self) -> None:
        try:
            resultado = self._resolver_canal()
            aporte = self._resolver_aporte()
        except ValueError as exc:
            QMessageBox.warning(self, "Datos inválidos", str(exc))
            return

        n_tramos = self.n_tramos.value()
        faldon = None
        if self.combo_modo_area.currentText() == MODO_FALDON:
            faldon = cubierta_mod.cubierta(
                self.faldon_largo.value(), self.faldon_ancho.value(), n_tramos
            )

        localidad_txt = self.localidad.currentText()
        localidad = localidad_txt if localidad_txt in datos_lluvia.localidades() else None
        identificacion = self._identificacion()

        segmentos = memoria_mod.memoria_segmentos(
            resultado, aporte, n_tramos, faldon, identificacion, localidad
        )
        self._ultimo_resultado = resultado
        self._ultimo_segmentos = segmentos
        render_memoria(self.memoria_browser, segmentos)

        self._pintar(resultado, aporte)
        self.aviso_memoria.setVisible(False)

        puede_exportar = self._ultimo_segmentos is not None
        self.boton_txt.setEnabled(puede_exportar)
        self.boton_word.setEnabled(puede_exportar and word_mod.DISPONIBLE)

    def _resolver_canal(self):
        tipo = self.combo_tipo.currentText()
        pendiente = self.pendiente.value()
        n = self.n_manning.value()
        if tipo == "Rectangular":
            if self.rect_misma_altura.isChecked():
                altura = self.rect_altura.value()
                altura_izq = altura_der = altura
            else:
                altura_izq = self.rect_altura_izq.value()
                altura_der = self.rect_altura_der.value()
            factor = self.rect_factor_capacidad.value() / 100.0
            base = self.rect_base.value()
            tirante = factor * min(altura_izq, altura_der)
            res = canales.rectangular(
                base, tirante, pendiente, n, factor=1.0,
                altura_izq=altura_izq, altura_der=altura_der,
                pestana_izq=self.rect_pestana_izq.value(),
                pestana_der=self.rect_pestana_der.value(),
            )
            res.detalle["factor_capacidad"] = factor
            return res
        if tipo == "Trapezoidal":
            base = self.trap_base.value()
            ancho_superior = self.trap_ancho_superior.value()
            altura = self.trap_altura.value()
            factor = self.trap_factor_capacidad.value() / 100.0
            tirante = factor * altura
            talud = ((ancho_superior - base) / 2) / altura
            res = canales.trapezoidal(base, tirante, talud, pendiente, n, factor=1.0)
            res.detalle["ancho_superior"] = ancho_superior
            res.detalle["altura"] = altura
            res.detalle["factor_capacidad"] = factor
            res.detalle["ancho_a_agua"] = base + 2 * talud * tirante
            return res
        # Circular
        factor = self.circ_factor.value() / 100.0
        return canales.circular(
            self.circ_diametro.value(), self.circ_llenado.value(),
            pendiente, n, factor=factor,
        )

    def _geometria_dibujo(self) -> dict:
        """Datos de geometría (en metros) para `DiagramaCanal.mostrar`,
        leídos directo de los campos del formulario -- mismas claves que
        `gui/app.py::_geometria_dibujo` (Tkinter)."""
        tipo = self.combo_tipo.currentText()
        if tipo == "Rectangular":
            if self.rect_misma_altura.isChecked():
                altura_izq = altura_der = self.rect_altura.value()
            else:
                altura_izq = self.rect_altura_izq.value()
                altura_der = self.rect_altura_der.value()
            factor = self.rect_factor_capacidad.value() / 100.0
            return {
                "base": self.rect_base.value(),
                "tirante": factor * min(altura_izq, altura_der),
                "altura_izq": altura_izq, "altura_der": altura_der,
                "pestana_izq": self.rect_pestana_izq.value(),
                "pestana_der": self.rect_pestana_der.value(),
            }
        if tipo == "Trapezoidal":
            base = self.trap_base.value()
            altura = self.trap_altura.value()
            ancho_superior = self.trap_ancho_superior.value()
            factor = self.trap_factor_capacidad.value() / 100.0
            talud = ((ancho_superior - base) / 2) / altura if altura else 0.0
            return {
                "base": base, "altura": altura,
                "tirante": factor * altura, "talud": talud,
            }
        # Circular
        return {
            "diametro": self.circ_diametro.value(),
            "grado": self.circ_llenado.value(),
        }

    def _resolver_aporte(self):
        n_tramos = self.n_tramos.value()
        if self.combo_modo_area.currentText() == MODO_FALDON:
            faldon = cubierta_mod.cubierta(
                self.faldon_largo.value(), self.faldon_ancho.value(), n_tramos
            )
            area = faldon.area_faldon
        else:
            area = self.area_directa.value()
        return calcular_aporte(
            self.intensidad.value(), area, self.coef_escurrimiento.value()
        )

    # ---------------------------------------------------------------- exportar
    def _exportar_txt(self) -> None:
        if self._ultimo_resultado is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", "memoria_canal.txt", "Texto (*.txt)"
        )
        if not ruta:
            return
        from ingrohydra.reporte import mathmarkup as mk
        texto = "\n".join(
            mk.to_plain(t) if tag in memoria_mod.MATH_TAGS else t
            for tag, t in self._ultimo_segmentos
        )
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)
        QMessageBox.information(self, "Memoria exportada", f"Guardada en:\n{ruta}")

    def _exportar_word(self) -> None:
        if self._ultimo_segmentos is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar a Word", "memoria_canal.docx", "Word (*.docx)"
        )
        if not ruta:
            return
        try:
            word_mod.exportar([("Canal", self._ultimo_segmentos)], ruta)
        except RuntimeError as exc:
            QMessageBox.critical(self, "No se pudo exportar", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada", f"Guardada en:\n{ruta}")
