"""Pestaña «Edificio — SPRFV» (PySide6): migrada de la ventana Tkinter anterior (retirada, ver el historial de git).

Formulario a la izquierda; a la derecha la vista de la nave, el esquema de presiones y el
reporte / memoria de cálculo. Las vistas se redibujan solas al editar (con retardo), el
botón «Calcular» genera el reporte de texto y «Exportar» la memoria en PDF. No agrega
cálculo: arma el mismo `argparse.Namespace` que la CLI y usa `gui.ejecutar_edificio_sprfv`."""

from __future__ import annotations

import argparse
import html
import logging
import math
from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_edificio_sprfv import (
    _NOMBRES_CLASIFICACION,
    METODOS_G,
    ErrorEntrada,
    calcular_resultados,
    generar_reporte,
)
from gui.ejecutar_edificio_sprfv_2005 import (
    calcular_resultados_2005,
    generar_reporte_2005,
    generar_reporte_comparacion,
)
from reportes import escena_3d, memoria_pdf, visual_edificio
from viento102.edificio_sprfv.clasificacion_cerramiento import (
    Superficie,
    areas_brutas_nave_dos_aguas,
    clasificar_cerramiento,
)
from viento102.edificio_sprfv import alturas_cubierta
from viento102.edificio_sprfv.tipos import DireccionViento
from viento102.orientacion import eje_viento

from reportes import unidades as un
from ..widgets.datos_proyecto import pedir_datos_proyecto
from ..widgets.formulario import DEFECTOS_VIENTO, ETIQUETAS_CLASIFICACION, FormularioBase, a_float
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.pagina import ANCHO_PANEL_FORMULARIO
from ..widgets.reporte import ResaltadorMemoria, MemoriaGuiada
from ..widgets.seccion import Seccion, Segmentado, TarjetaResultado, nota
from ..widgets.visor_3d import Visor3D, imagen_escena, renderizar

logger = logging.getLogger(__name__)

CAMPOS_GEOMETRICOS = ("cumbrera", "normal_cumbrera", "altura", "theta")
# Cómo se dan las alturas de la nave: clave -> (etiqueta, campos que se escriben; el resto se calcula).
MODOS_ALTURAS = {
    "media": ("Altura media h y pendiente θ", ("altura", "theta")),
    "columna_theta": ("Altura de columna y pendiente θ", ("altura_columna", "theta")),
    "columna_cumbrera": ("Altura de columna y de cumbrera", ("altura_columna", "altura_cumbrera")),
}
CAMPOS_ALTURAS = ("altura_columna", "altura_cumbrera", "altura", "theta")
ESTILO_CALCULADO = "QLineEdit { background: #eef1f5; color: #4b5563; }"
ETIQUETAS_ALTURAS = {
    "altura_columna": "Altura de columna", "altura_cumbrera": "Altura de cumbrera",
    "altura": "Altura media de cubierta", "theta": "Pendiente de cubierta",
}
RETARDO_REDIBUJADO_MS = 150
DIRECCIONES_VISTA = {
    "Normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Paralela a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}
MODO_GEOMETRIA, MODO_PRESIONES = "Geometría", "Presiones"
MODOS_3D = (MODO_GEOMETRIA, MODO_PRESIONES)
# Factor de ráfaga (Art. 1.9): etiqueta visible -> clave de `METODOS_G` del runner.
METODOS_G_UI = {etiqueta: clave for clave, etiqueta in METODOS_G.items()}
SISTEMAS_N1_UI = {
    "Dato: n1 ingresada": None,
    "Estimar: pórtico de acero (Ec. 1.9-2)": "portico_acero",
    "Estimar: pórtico de hormigón (Ec. 1.9-3)": "portico_hormigon",
    "Estimar: otros sistemas (Ec. 1.9-4)": "otros",
}
# Aberturas por superficie para clasificar el cerramiento (Art. 1.10): clave -> etiqueta.
ABERTURAS = {
    "ab_long1": "Pared longitudinal 1",
    "ab_long2": "Pared longitudinal 2",
    "ab_hastial1": "Hastial 1",
    "ab_hastial2": "Hastial 2",
    "ab_cubierta": "Cubierta",
}
DEFECTOS = {
    "modo_alturas": "media", "altura_columna": "", "altura_cumbrera": "",
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "g": "", "rumbo_cumbrera": "", "kzt_paralela": "", "kzt_abertura": "", "kzt_abertura_paralela": "",
    "metodo_g": METODOS_G["fijo_085"], "origen_n1": "Dato: n1 ingresada", "n1": "", "beta": "1",
    **{clave: "" for clave in ABERTURAS},
    **DEFECTOS_VIENTO,
    "norma": "CIRSOC 102-25", "v_2005": "",
}
NORMAS = {"CIRSOC 102-25": "2025", "CIRSOC 102-2005": "2005"}
SUBTITULOS_NORMA = {
    "2025": "Sistema principal resistente a la fuerza del viento · CIRSOC 102-25, Cap. 2",
    "2005": "Sistema principal resistente a la fuerza del viento · CIRSOC 102-2005, Cap. 5 (Fig. 3)",
}
TEXTO_INICIAL = 'Completá los datos y apretá "Calcular" para ver el reporte y la memoria de cálculo acá.'

ResaltadoReporte = ResaltadorMemoria  # tipografía común de las memorias (ui/widgets/reporte.py)


class EdificioSprfvPage(FormularioBase):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo_resultado = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_REDIBUJADO_MS)
        self._timer.timeout.connect(self.actualizar_vistas)

        layout = QHBoxLayout(self)
        layout.addWidget(self._build_formulario())
        layout.addWidget(self._build_resultados(), 1)

        self._on_clasificacion()
        self.restablecer(avisar=False)
        self._campos["norma"].currentIndexChanged.connect(self._on_norma)
        self.conectar_cambios(self._programar)
        for combo in (self.combo_direccion, self.combo_gcpi, self.combo_techo):
            combo.currentIndexChanged.connect(self._programar)
        self.actualizar_vistas()

    # ---------------------------------------------------------------- formulario
    def _build_formulario(self) -> QWidget:
        geo = Seccion(1, "Geometría de la nave")
        geo.form.addRow("L — paralela a la cumbrera [m]", self._texto("cumbrera"))
        geo.form.addRow("B — normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        geo.form.addRow("Datos de altura", self._combo_claves(
            "modo_alturas", {k: etiqueta for k, (etiqueta, _) in MODOS_ALTURAS.items()}))
        geo.form.addRow("Altura de columna (alero) [m]", self._texto("altura_columna"))
        geo.form.addRow("Altura de cumbrera [m]", self._texto("altura_cumbrera"))
        geo.form.addRow("h — altura media de cubierta [m]", self._texto("altura"))
        geo.form.addRow("θ — pendiente de cubierta [°]", self._texto("theta"))
        geo.form.addRow("Rumbo de la cumbrera [° desde el N] (opcional)", self._texto("rumbo_cumbrera"))
        self.nota_rumbo = nota("")
        geo.form.addRow(self.nota_rumbo)
        self.aviso_alturas = nota("")
        self.aviso_alturas.setStyleSheet("color: #b42318; font-size: 12px;")
        geo.form.addRow(self.aviso_alturas)
        geo.form.addRow(nota("Nave rectangular a dos aguas. Para θ ≤ 10° h es la altura de alero; con θ > 10° es "
                             "el promedio de alero y cumbrera (Art. 1.3). Los campos en gris se calculan."))
        self._error_alturas = ""
        self._sincronizando = False
        for clave in CAMPOS_ALTURAS + ("normal_cumbrera", "modo_alturas"):
            señal = (self._campos[clave].currentIndexChanged if clave == "modo_alturas"
                     else self._campos[clave].textChanged)
            señal.connect(self._sincronizar_alturas)

        sitio = Seccion(2, "Viento y terreno")
        self.agregar_campos_sitio(sitio.form)
        self._campos["exposicion"].addItem("A")  # solo existe en la edición 2005 (Art. 5.6.1)
        sitio.form.insertRow(0, "Norma de cálculo", self._combo("norma", list(NORMAS)))
        sitio.form.insertRow(1, nota("«CIRSOC 102-2005» calcula con la edición anterior (Cap. 5, Fig. 3, Tablas 1 a 7); la "
                                     "pestaña «Comparación 2005 / 2025» muestra las dos juntas. La exposición A y el factor de "
                                     "importancia I (categoría) son de la 2005; Ke y la altitud, de la 2025."))
        self.fila_v_2005(sitio.form)
        sitio.form.addRow(nota("Kzt variable (opcional): K3 baja con la altura y el relieve puede afectar distinto a cada "
                               "dirección. Vacío = igual al Kzt de arriba (que rige a la altura h, viento normal a la "
                               "cumbrera)."))
        for clave, etiqueta, destino, contexto in (
                ("kzt_paralela", "Kzt viento paralelo a la cumbrera, a h", "kzt_paralela",
                 "viento paralelo a la cumbrera, a la altura h"),
                ("kzt_abertura", "Kzt a la altura de la abertura (normal)", "kzt_abertura",
                 "viento normal a la cumbrera, a la altura de la abertura"),
                ("kzt_abertura_paralela", "Kzt a la abertura (paralelo)", "kzt_abertura_paralela",
                 "viento paralelo a la cumbrera, a la altura de la abertura")):
            fila = QHBoxLayout()
            fila.setContentsMargins(0, 0, 0, 0)
            fila.addWidget(self._texto(clave), 1)
            boton = QPushButton("Asistente…")
            boton.setToolTip("Calcula este Kzt con el asistente (Art. 1.8): usá la misma altura z indicada")
            boton.clicked.connect(lambda _=False, d=destino, c=contexto: self._asistente_kzt_extra(d, c))
            fila.addWidget(boton)
            contenedor = QWidget()
            contenedor.setLayout(fila)
            sitio.form.addRow(etiqueta, contenedor)

        cerr = Seccion(3, "Cerramiento (Art. 1.10)")
        self.agregar_campos_cerramiento(cerr.form)
        self._agregar_bloque_aberturas(cerr.form)

        rafaga = Seccion(4, "Factor de ráfaga (Art. 1.9)", abierta=False)
        rafaga.form.addRow("Método", self._combo("metodo_g", list(METODOS_G_UI)))
        rafaga.form.addRow("Frecuencia natural n1", self._combo("origen_n1", list(SISTEMAS_N1_UI)))
        rafaga.form.addRow("n1 [Hz]", self._texto("n1"))
        rafaga.form.addRow("Amortiguamiento β [%]", self._texto("beta"))
        rafaga.form.addRow(nota("Gf usa n1 y β; con «Estimar» n1 sale de la frecuencia aproximada del Art. 1.9.3 "
                                "(h < 90 m y h < 4·L). β orientativo (Coment. C 1.9): acero 1 %, hormigón 1,5–2 %."))
        rafaga.form.addRow("Forzar G (vacío = según el método)", self._texto("g"))
        self._campos["metodo_g"].currentIndexChanged.connect(self._on_metodo_g)
        self._campos["origen_n1"].currentIndexChanged.connect(self._on_metodo_g)
        self.secciones = {"geometria": geo, "sitio": sitio, "cerramiento": cerr, "rafaga": rafaga}

        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        lay.setContentsMargins(4, 4, 10, 4)
        lay.setSpacing(10)
        for seccion in self.secciones.values():
            lay.addWidget(seccion)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(cuerpo)

        # Acciones fijas al pie (no se pierden al desplazar el formulario).
        calcular = QPushButton("Calcular memoria")
        calcular.setObjectName("primaryButton")
        calcular.setCursor(Qt.PointingHandCursor)
        calcular.clicked.connect(self.calcular)
        exportar = QPushButton("Exportar PDF…")
        exportar.clicked.connect(self.exportar_pdf)
        restablecer = QPushButton("Restablecer")
        restablecer.setToolTip("Vuelve a los valores por defecto")
        restablecer.clicked.connect(self.restablecer)
        acciones = QHBoxLayout()
        acciones.addWidget(calcular, 2)
        acciones.addWidget(exportar, 1)
        acciones.addWidget(restablecer, 1)

        panel = QWidget()
        lp = QVBoxLayout(panel)
        lp.setContentsMargins(0, 0, 0, 0)
        subtitulo = self.subtitulo = QLabel(SUBTITULOS_NORMA["2025"])
        subtitulo.setStyleSheet("color: #64738a; font-size: 12px; padding: 2px 4px 6px 4px;")
        lp.addWidget(subtitulo)
        lp.addWidget(scroll, 1)
        lp.addLayout(acciones)
        panel.setFixedWidth(ANCHO_PANEL_FORMULARIO)
        return panel

    def _agregar_bloque_aberturas(self, form: QFormLayout) -> None:
        """Áreas de aberturas por superficie y botón que deriva la clasificación de cerramiento (Art. 1.10)
        con las áreas brutas de la nave; el resultado se vuelca en el combo «Clasificación de cerramiento»."""
        self.boton_aberturas = QPushButton("▸  Clasificar desde las aberturas (opcional)")
        self.boton_aberturas.setCheckable(True)
        self.boton_aberturas.setCursor(Qt.PointingHandCursor)
        self.boton_aberturas.setStyleSheet("QPushButton { border: none; background: transparent; text-align: left;"
                                           " color: #3d5a80; font-weight: 600; padding: 4px 0; }")
        form.addRow(self.boton_aberturas)
        self.panel_aberturas = QWidget()
        sub = QFormLayout(self.panel_aberturas)
        sub.setContentsMargins(0, 0, 0, 0)
        sub.addRow(nota("Área de aberturas de cada superficie [m²]; vacío = sin aberturas."))
        for clave, etiqueta in ABERTURAS.items():
            sub.addRow(etiqueta, self._texto(clave))
            self._campos[clave].setPlaceholderText("0")
        boton = QPushButton("Clasificar con estas aberturas")
        boton.clicked.connect(self.clasificar_por_aberturas)
        sub.addRow(boton)
        self.resultado_aberturas = nota("Vacío = sin aberturas en esa superficie.")
        sub.addRow(self.resultado_aberturas)
        form.addRow(self.panel_aberturas)
        self.panel_aberturas.setVisible(False)

        def plegar(abierto: bool) -> None:
            self.panel_aberturas.setVisible(abierto)
            self.boton_aberturas.setText(("▾" if abierto else "▸") + "  Clasificar desde las aberturas (opcional)")

        self.boton_aberturas.toggled.connect(plegar)

    def clasificar_por_aberturas(self) -> str | None:
        """Calcula la clasificación y la pone en el combo; devuelve la clave elegida (o None si hay error)."""
        try:
            brutas, cubierta = areas_brutas_nave_dos_aguas(
                self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
                self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
                self._leer_float("altura", "Altura media de cubierta"),
                self._leer_float("theta", "Ángulo de cubierta"))
            aberturas = {
                etiqueta: self._leer_float_opcional(clave, f"Aberturas {etiqueta.lower()}") or 0.0
                for clave, etiqueta in ABERTURAS.items()
            }
            paredes = {nombre: Superficie(area, aberturas[nombre]) for nombre, area in brutas.items()}
            resultado = clasificar_cerramiento(paredes, Superficie(cubierta, aberturas["Cubierta"]))
        except (ErrorEntrada, ValueError) as exc:
            self.resultado_aberturas.setText(f"No se pudo clasificar: {exc}")
            return None
        clave = next(k for k, v in _NOMBRES_CLASIFICACION.items() if v is resultado.clasificacion)
        self.poner("clasificacion", clave)
        self._on_clasificacion()
        texto = f"Resultado: {ETIQUETAS_CLASIFICACION.get(clave, clave).lower()}."
        if resultado.paredes_dominantes:
            texto += f" Abertura dominante en: {', '.join(resultado.paredes_dominantes)}."
        if clave in ("parcialmente_abierto", "parcialmente_cerrado"):
            texto += " Completá la altura de la abertura más alta."
        self.resultado_aberturas.setText(texto + "\n" + "\n".join(resultado.resumen()))
        return clave

    def _sincronizar_alturas(self) -> None:
        """Completa los campos de altura que se calculan según el modo elegido (alero, cumbrera, h y θ)."""
        if self._sincronizando:
            return
        self._sincronizando = True
        try:
            editables = MODOS_ALTURAS[self.valor("modo_alturas")][1]
            for clave in CAMPOS_ALTURAS:
                calculado = clave not in editables
                self._campos[clave].setReadOnly(calculado)
                self._campos[clave].setStyleSheet(ESTILO_CALCULADO if calculado else "")
            entradas = [a_float(self.valor(c)) for c in editables]
            b = a_float(self.valor("normal_cumbrera"))
            self._error_alturas = ""
            resultado = None
            if b is not None and None not in entradas:
                try:
                    resultado = self._convertir_alturas(self.valor("modo_alturas"), entradas, b)
                except ValueError as exc:
                    self._error_alturas = str(exc)
            valores = {} if resultado is None else {
                "altura_columna": resultado.alero, "altura_cumbrera": resultado.cumbrera,
                "altura": resultado.h, "theta": resultado.theta}
            for clave in CAMPOS_ALTURAS:
                if clave not in editables:
                    self._campos[clave].setText(self._num(valores[clave]) if clave in valores else "")
            self.aviso_alturas.setText(self._error_alturas)
            self.aviso_alturas.setVisible(bool(self._error_alturas))
        finally:
            self._sincronizando = False

    @staticmethod
    def _convertir_alturas(modo: str, entradas: list[float], b: float) -> alturas_cubierta.AlturasNave:
        if modo == "media":
            return alturas_cubierta.desde_h_y_theta(entradas[0], entradas[1], b)
        if modo == "columna_theta":
            return alturas_cubierta.desde_columna_y_theta(entradas[0], entradas[1], b)
        return alturas_cubierta.desde_columna_y_cumbrera(entradas[0], entradas[1], b)

    @staticmethod
    def _num(valor: float) -> str:
        return f"{valor:.4f}".rstrip("0").rstrip(".")

    def _validar_alturas(self) -> None:
        """Levanta `ErrorEntrada` si los datos de altura del modo elegido faltan o no son compatibles."""
        for clave in MODOS_ALTURAS[self.valor("modo_alturas")][1]:
            self._leer_float(clave, ETIQUETAS_ALTURAS[clave])
        if self._error_alturas:
            raise ErrorEntrada(self._error_alturas)

    def _on_metodo_g(self) -> None:
        flexible = METODOS_G_UI.get(self.valor("metodo_g")) == "flexible"
        dato = SISTEMAS_N1_UI.get(self.valor("origen_n1")) is None
        self._campos["origen_n1"].setEnabled(flexible)
        self._campos["n1"].setEnabled(flexible and dato)
        self._campos["beta"].setEnabled(flexible)

    def _build_resultados(self) -> QWidget:
        # Tarjetas con los números clave, al día con cada edición (no hace falta «Calcular» para verlos).
        self.tarjetas = {
            "qh": TarjetaResultado("Presión dinámica qh", "qh = 0,613·Kh·Kzt·Kd·Ke·V² (Ec. 1.8-1), en la unidad de presión elegida", True),
            "g": TarjetaResultado("Factor de ráfaga", "G o Gf según el método elegido (Art. 1.9)"),
            "gcpi": TarjetaResultado("Presión interna GCpi", "Tabla 1.11-1 según el cerramiento"),
            "pmax": TarjetaResultado("Presión máx.", "Mayor p neta positiva de todos los casos"),
            "pmin": TarjetaResultado("Succión máx.", "Mayor p neta negativa de todos los casos"),
        }
        fila_tarjetas = QHBoxLayout()
        fila_tarjetas.setSpacing(8)
        for t in self.tarjetas.values():
            fila_tarjetas.addWidget(t, 1)

        self.aviso_calculo = QLabel("")
        self.aviso_calculo.setWordWrap(True)
        self.aviso_calculo.setStyleSheet("color: #b42318; font-size: 12px; padding: 2px 4px;")
        self.aviso_calculo.setVisible(False)

        self.tabs = QTabWidget()

        self.visor = Visor3D()
        self.tab_modelo = QWidget()
        lm = QVBoxLayout(self.tab_modelo)
        lm.setContentsMargins(0, 6, 0, 0)
        lm.addWidget(self.visor, 1)
        lm.addWidget(nota("Arrastrá para girar · clic derecho o Mayús para desplazar · rueda para acercar · "
                          "doble clic restablece · pasá el mouse sobre una cara para ver Cp, q y p."))
        self.tabs.addTab(self.tab_modelo, "Modelo 3D")

        self.presiones = MplCanvas((9, 6))
        self.tabs.addTab(self.presiones, "Zonas en planta")

        self.geometria = MplCanvas((9, 4.5))
        self.tabs.addTab(self.geometria, "Planta y gablete")

        self.reporte = MemoriaGuiada(resaltador=ResaltadoReporte)
        self.tabs.addTab(self.reporte, "Memoria de cálculo")
        self.reporte.setPlainText(TEXTO_INICIAL)

        self.comparacion = MemoriaGuiada(resaltador=ResaltadoReporte)
        self.comparacion.poner_citas_activas(False)
        self.tabs.addTab(self.comparacion, "Comparación 2005 / 2025")

        # Caso de carga mostrado (vale para el 3D y la planta de zonas): arriba de las pestañas, solo en ellas.
        self.modo_3d = Segmentado(list(MODOS_3D))
        self.modo_3d.elegir(MODO_PRESIONES)
        self.modo_3d.cambio.connect(lambda _t: self._on_modo())
        self.combo_direccion = QComboBox()
        self.combo_direccion.addItems(list(DIRECCIONES_VISTA))
        self.combo_gcpi = QComboBox()
        self.combo_gcpi.addItems(["GCpi+", "GCpi-"])
        self.combo_techo = QComboBox()
        self.combo_techo.addItems(["Succión", "Presión"])
        sel = QHBoxLayout()
        sel.setContentsMargins(0, 0, 0, 0)
        sel.addWidget(self.modo_3d)
        sel.addSpacing(12)
        self._controles_caso = []
        for texto, combo in (("Viento", self.combo_direccion), ("Presión interna", self.combo_gcpi),
                             ("Cubierta", self.combo_techo)):
            etiqueta = QLabel(texto)
            etiqueta.setStyleSheet("color: #64738a;")
            sel.addWidget(etiqueta)
            sel.addWidget(combo)
            self._controles_caso += [etiqueta, combo]
        sel.addStretch(1)
        self.barra_caso = QWidget()
        self.barra_caso.setLayout(sel)
        self.tabs.currentChanged.connect(self._on_pestana)

        contenedor = QWidget()
        lc = QVBoxLayout(contenedor)
        lc.setContentsMargins(6, 0, 0, 0)
        lc.addWidget(self.aviso_calculo)
        lc.addLayout(fila_tarjetas)
        lc.addWidget(self.barra_caso)
        lc.addWidget(self.tabs, 1)
        self._on_pestana()
        return contenedor

    def _asistente_kzt_extra(self, destino: str, contexto: str) -> None:
        """Asistente de Kzt para un campo variable: a h (paralelo) o a la altura de la abertura."""
        z = a_float(self.valor("altura_abertura")) if "abertura" in destino else None
        self.abrir_asistente_kzt(destino, z, contexto)

    def rumbo_cumbrera(self) -> float | None:
        """Rumbo de la cumbrera ingresado (° desde el Norte), o None si está vacío o no es un número finito."""
        valor = a_float(self.valor("rumbo_cumbrera"))
        return valor if valor is not None and math.isfinite(valor) else None

    def _rotular_orientacion(self) -> None:
        rumbo = self.rumbo_cumbrera()
        if rumbo is None:
            self.nota_rumbo.setText("Opcional: con el rumbo, las direcciones de viento se rotulan con puntos cardinales "
                                    "y la planta muestra el Norte. No cambia el cálculo.")
            return
        self.nota_rumbo.setText(f"Viento normal a la cumbrera: eje {eje_viento(rumbo, True)} · paralelo: eje "
                                f"{eje_viento(rumbo, False)} (cada dirección se evalúa en ambos sentidos).")

    def _on_pestana(self) -> None:
        actual = self.tabs.currentWidget()
        self.barra_caso.setVisible(actual in (self.tab_modelo, self.presiones))
        self.modo_3d.setVisible(actual is self.tab_modelo)
        self._on_modo()

    def _on_modo(self) -> None:
        en_geometria = self.tabs.currentWidget() is self.tab_modelo and self.modo_3d.actual() == MODO_GEOMETRIA
        for w in self._controles_caso:
            w.setEnabled(not en_geometria)
        self._mostrar_3d()

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        v25, v05 = self.velocidades()
        """Arma el `Namespace` del pipeline; levanta `ErrorEntrada` ante datos faltantes o inválidos."""
        self._validar_alturas()
        clasificacion = self.valor("clasificacion")
        altura_abertura = self.altura_abertura()
        return argparse.Namespace(
            cumbrera=self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
            altura=self._leer_float("altura", "Altura media de cubierta"),
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            v=v25,
            exposicion=self.valor("exposicion"),
            categoria_riesgo=self.valor("categoria_riesgo"),
            v_2005=v05,
            clasificacion=clasificacion,
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            rumbo_cumbrera=self._leer_float_opcional("rumbo_cumbrera", "Rumbo de la cumbrera"),
            kzt_paralela=self._leer_float_opcional("kzt_paralela", "Kzt (viento paralelo)"),
            kzt_abertura=self._leer_float_opcional("kzt_abertura", "Kzt a la altura de la abertura"),
            kzt_abertura_paralela=self._leer_float_opcional("kzt_abertura_paralela", "Kzt a la abertura (paralelo)"),
            altura_abertura=altura_abertura,
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            **self._args_g(),
        )

    def norma(self) -> str:
        """Edición con la que se calcula: ``"2025"`` o ``"2005"``."""
        return NORMAS.get(self.valor("norma"), "2025")

    def _calcular(self, args: argparse.Namespace):
        """Resultado de la edición elegida (la exposición A solo existe en la 2005)."""
        if self.norma() == "2005":
            return calcular_resultados_2005(args)
        if args.exposicion == "A":
            raise ErrorEntrada("La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D).",
                               "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005.")
        return calcular_resultados(args)

    def _on_norma(self) -> None:
        n = self.norma()
        self.subtitulo.setText(SUBTITULOS_NORMA[n])
        self.reporte.poner_citas_activas(n == "2025")
        self.tarjetas["qh"].setToolTip("qh = 0,613·Kh·Kzt·Kd·Ke·V² (Ec. 1.13-1), en la unidad de presión elegida" if n == "2025"
                                       else "qh = 0,613·Kh·Kzt·Kd·V²·I (Art. 5.10, Ec. 13), en la unidad de presión elegida")

    def _args_g(self) -> dict:
        metodo = METODOS_G_UI.get(self.valor("metodo_g"), "fijo_085")
        if metodo != "flexible":
            return {"metodo_g": metodo, "n1": None, "sistema_n1": None, "beta": None}
        sistema = SISTEMAS_N1_UI.get(self.valor("origen_n1"))
        beta = self._leer_float("beta", "Amortiguamiento β")
        return {
            "metodo_g": metodo,
            "n1": None if sistema else self._leer_float("n1", "Frecuencia natural n1"),
            "sistema_n1": sistema,
            "beta": beta / 100.0,
        }

    # ---------------------------------------------------------------- reacciones
    def _programar(self) -> None:
        self._timer.start()

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        self._sincronizar_alturas()
        self._on_clasificacion()
        self._on_metodo_g()
        self.resultado_aberturas.setText("Vacío = sin aberturas en esa superficie.")
        if avisar:
            self.reporte.setPlainText(TEXTO_INICIAL)

    def actualizar_vistas(self) -> None:
        """Redibuja la vista y el esquema de presiones con el formulario actual, sin esperar a
        «Calcular». Ante datos incompletos deja un aviso en vez de lanzar una excepción."""
        self._timer.stop()
        self._rotular_orientacion()
        valores = {c: a_float(self.valor(c)) for c in CAMPOS_GEOMETRICOS}
        geo = None
        if all(v is not None for v in valores.values()):
            geo = visual_edificio.geometria_valida(
                valores["cumbrera"], valores["normal_cumbrera"], valores["altura"], valores["theta"])
        self._geo = geo

        motivo = ""
        try:
            args = self.armar_args()
            self._ultimo_resultado = self._calcular(args)
        except ErrorEntrada as exc:
            self._ultimo_resultado = None
            motivo = self.mensaje_error(exc).replace("\n\n", " ")
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado al actualizar las vistas")
            self._ultimo_resultado = None
            motivo = "Error inesperado al calcular: revisá los datos (el detalle quedó en el registro)."
        self.poner_aviso_calculo(motivo)
        self._actualizar_comparacion(motivo)

        direccion = DIRECCIONES_VISTA[self.combo_direccion.currentText()]
        zonas = self._ultimo_resultado.resultados[direccion] if self._ultimo_resultado is not None else None
        visual_edificio.dibujar_esquema_presiones(
            self.presiones.figura, geo, zonas, direccion,
            self.combo_gcpi.currentText() == "GCpi+", self.combo_techo.currentText() == "Succión", con_3d=False,
            rumbo_cumbrera=self.rumbo_cumbrera())
        self.presiones.redibujar()
        visual_edificio.dibujar_planta_gablete(self.geometria.figura, geo)
        self.geometria.redibujar()
        self._mostrar_3d()
        self._actualizar_figuras_memoria()
        self._actualizar_tarjetas()

    def _actualizar_figuras_memoria(self) -> None:
        """La memoria guiada trae los mismos modelos 3D que el PDF: la nave y las presiones de cada dirección."""
        geo, r = getattr(self, "_geo", None), self._ultimo_resultado
        if geo is None or r is None:
            self.reporte.poner_figuras([], None)
            return
        gcpi_pos = self.combo_gcpi.currentText() == "GCpi+"
        succion = self.combo_techo.currentText() == "Succión"
        nombres = {DireccionViento.NORMAL_A_CUMBRERA: "Viento normal a la cumbrera",
                   DireccionViento.PARALELA_A_CUMBRERA: "Viento paralelo a la cumbrera"}

        def fabrica(caso: str):
            if caso == "Geometría de la nave":
                return imagen_escena(escena_3d.escena_nave(geo))
            direccion = next(d for d, n in nombres.items() if n == caso)
            return imagen_escena(escena_3d.escena_presiones(geo, r.resultados[direccion], direccion, gcpi_pos,
                                                            succion))

        def destino(caso: str) -> str:
            return {"Geometría de la nave": "Datos de entrada", "Viento normal a la cumbrera": "viento normal",
                    "Viento paralelo a la cumbrera": "viento paralelo"}.get(caso, "")

        self.reporte.poner_figuras(["Geometría de la nave", *(nombres[d] for d in r.resultados if d in nombres)],
                                   fabrica, destino)

    def _actualizar_comparacion(self, motivo: str) -> None:
        """Pestaña de comparación: las dos ediciones con los datos actuales del formulario."""
        if motivo:
            self.comparacion.setPlainText(f"No se puede comparar todavía: {motivo}")
            return
        try:
            self.comparacion.setPlainText(generar_reporte_comparacion(self.armar_args()))
        except ErrorEntrada as exc:
            self.comparacion.setPlainText(f"No se puede comparar: {self.mensaje_error(exc).replace(chr(10) * 2, ' ')}")

    def _mostrar_3d(self) -> None:
        if not hasattr(self, "visor"):
            return
        geo = getattr(self, "_geo", None)
        if self.modo_3d.actual() == MODO_GEOMETRIA:
            self.visor.mostrar(escena_3d.escena_nave(geo))
            return
        direccion = DIRECCIONES_VISTA[self.combo_direccion.currentText()]
        zonas = self._ultimo_resultado.resultados[direccion] if self._ultimo_resultado is not None else None
        self.visor.mostrar(escena_3d.escena_presiones(
            geo, zonas, direccion, self.combo_gcpi.currentText() == "GCpi+",
            self.combo_techo.currentText() == "Succión"))

    def poner_aviso_calculo(self, texto: str = "") -> None:
        """Muestra (o esconde, con texto vacío) el motivo por el que no hay resultado: dato inválido o error
        inesperado. Sin esto la pantalla quedaba con «—» y el usuario no sabía qué corregir."""
        self.aviso_calculo.setText(texto)
        self.aviso_calculo.setVisible(bool(texto))

    def _actualizar_tarjetas(self) -> None:
        r = self._ultimo_resultado
        if r is None:
            for t in self.tarjetas.values():
                t.poner("—", "revisá los datos")
            return
        todas = [z for zs in r.resultados.values() for z in zs]
        gcpi = max((abs(z.gcpi_utilizado) for z in todas), default=0.0)
        pmax = max((z.p_neta for z in todas), default=0.0)
        pmin = min((z.p_neta for z in todas), default=0.0)
        sub = (f"Kh = {r.kh:.2f} · Kd = {r.kd:.2f} · I = {r.importancia:.2f}" if r.norma == "2005"
               else f"Kh = {r.kh:.2f} · Kd = {r.kd:.2f} · Ke = {r.ke:.2f}")
        if r.kzt_variable:
            paralela = r.qh_por_direccion[DireccionViento.PARALELA_A_CUMBRERA]
            sub = f"normal · paralelo: {un.fmt(paralela, 3, signo=False)} {un.actual()} (Kzt variable)"
        self.tarjetas["qh"].poner(f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}", sub)
        self.tarjetas["g"].poner(f"{r.g:.3f}", self.valor("metodo_g").split(" (")[0])
        self.tarjetas["gcpi"].poner(f"± {gcpi:.2f}", ETIQUETAS_CLASIFICACION.get(self.valor("clasificacion"), ""))
        self.tarjetas["pmax"].poner(f"{un.fmt(pmax, 2)} {un.actual()}", "presión (empuja)")
        self.tarjetas["pmin"].poner(f"{un.fmt(pmin, 2)} {un.actual()}", "succión (tira)")

    # ---------------------------------------------------------------- acciones
    def calcular(self) -> None:
        try:
            args = self.armar_args()
            reporte = generar_reporte_2005(args) if self.norma() == "2005" else generar_reporte(args)
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "Error de cálculo", self.mensaje_error(exc))
            return
        self.reporte.setPlainText(reporte)
        self.tabs.setCurrentWidget(self.reporte)

    def memoria_comun(self, proyecto=None):
        """Memoria en el formato común (PDF, Word y texto) con la geometría, las zonas en planta y las vistas 3D de la
        nave y de las presiones. Con la edición 2005 o sin datos válidos, solo el texto."""
        from reportes import memoria_comun
        try:  # el texto sale de los datos actuales, aunque no se haya vuelto a apretar «Calcular memoria»
            args = self.armar_args()
            texto = generar_reporte_2005(args) if self.norma() == "2005" else generar_reporte(args)
        except ErrorEntrada:
            texto = self.reporte.toPlainText()
        if not texto.strip() or texto == TEXTO_INICIAL:
            return None
        resultados = [(html.unescape(t.leyenda.text()), html.unescape(t.valor.text())) for t in self.tarjetas.values()]
        imagenes, destinos = [], []
        if self.norma() != "2005":
            try:
                args = self.armar_args()
                imagenes, destinos = memoria_pdf.imagenes_sprfv(
                    args, calcular_resultados(args), self.combo_gcpi.currentText() == "GCpi+",
                    self.combo_techo.currentText() == "Succión", renderizar)
            except ErrorEntrada:
                pass
        return memoria_comun.memoria_de_texto(
            "SPRFV de Edificio", texto, getattr(self, "datos_formulario", lambda: [])(), resultados, proyecto, imagenes, destinos,
            "Vistas esquemáticas: flechas normales a cada cara, de largo proporcional a |p| (la presión llega a la "
            "cara, la succión sale de ella).")

    def exportar_pdf(self) -> None:
        """PDF por el motor común: el mismo contenido que el Word y el texto (y el mismo formato que el resto de las
        herramientas), con la geometría, las zonas en planta y las vistas 3D en su paso. También con la edición 2005
        (solo el texto de la memoria)."""
        try:
            self.armar_args()
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "No se puede exportar", self.mensaje_error(exc))
            return
        proyecto = pedir_datos_proyecto(self)
        if proyecto is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_edificio_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            self.generar_pdf(ruta, proyecto)
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")

    def generar_pdf(self, ruta: str, proyecto=None) -> None:
        from ingro_brand.memoria import exportar_pdf
        exportar_pdf(self.memoria_comun(proyecto), ruta)
