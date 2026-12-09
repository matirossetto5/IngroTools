"""Pestaña «Edificio — SPRFV» (PySide6): migrada de la ventana Tkinter anterior (retirada, ver el historial de git).

Formulario a la izquierda; a la derecha la vista de la nave, el esquema de presiones y el
reporte / memoria de cálculo. Las vistas se redibujan solas al editar (con retardo), el
botón «Calcular» genera el reporte de texto y «Exportar» la memoria en PDF. No agrega
cálculo: arma el mismo `argparse.Namespace` que la CLI y usa `gui.ejecutar_edificio_sprfv`."""

from __future__ import annotations

import argparse
import logging
import re
from datetime import date

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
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
from reportes import memoria_pdf, visual_edificio
from viento102.edificio_sprfv.clasificacion_cerramiento import (
    Superficie,
    areas_brutas_nave_dos_aguas,
    clasificar_cerramiento,
)
from viento102.edificio_sprfv.tipos import DireccionViento

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase, a_float
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.reporte import ReporteTexto, resaltar_citas

logger = logging.getLogger(__name__)

CAMPOS_GEOMETRICOS = ("cumbrera", "normal_cumbrera", "altura", "theta")
RETARDO_REDIBUJADO_MS = 150
DIRECCIONES_VISTA = {
    "Normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Paralela a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}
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
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "g": "",
    "metodo_g": METODOS_G["fijo_085"], "origen_n1": "Dato: n1 ingresada", "n1": "", "beta": "1",
    **{clave: "" for clave in ABERTURAS},
    **DEFECTOS_VIENTO,
}
TEXTO_INICIAL = 'Completá los datos y apretá "Calcular" para ver el reporte y la memoria de cálculo acá.'

_RE_SECCION = re.compile(r"^\d+\.\s")
_RE_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_RE_ZONA = re.compile(r"^\s*·\s")


def _fmt(color: str, negrita: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if negrita:
        f.setFontWeight(QFont.Bold)
    return f


class ResaltadoReporte(QSyntaxHighlighter):
    """Títulos de sección, subsecciones y zonas; las citas normativas (Art., Fig., Tabla) van subrayadas y son clicables."""

    def highlightBlock(self, linea: str) -> None:
        despojada = linea.strip()
        if despojada and set(despojada) == {"═"}:
            self.setFormat(0, len(linea), _fmt("#1a3b5d"))
        elif despojada and set(despojada) == {"─"}:
            self.setFormat(0, len(linea), _fmt("#9aa5b1"))
        elif despojada.startswith("MEMORIA DE CÁLCULO"):
            self.setFormat(0, len(linea), _fmt("#1a3b5d", True))
        elif _RE_SECCION.match(linea):
            self.setFormat(0, len(linea), _fmt("#1a3b5d", True))
        elif _RE_SUBSECCION.match(linea):
            self.setFormat(0, len(linea), _fmt("#33475b", True))
        elif _RE_ZONA.match(linea):
            fmt = QTextCharFormat()
            fmt.setFontWeight(QFont.Bold)
            self.setFormat(0, len(linea), fmt)
        resaltar_citas(self, linea)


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
        self.conectar_cambios(self._programar)
        for combo in (self.combo_direccion, self.combo_gcpi, self.combo_techo):
            combo.currentIndexChanged.connect(self._programar)
        self.actualizar_vistas()

    # ---------------------------------------------------------------- formulario
    def _build_formulario(self) -> QWidget:
        form = QFormLayout()
        form.addRow("Dimensión paralela a la cumbrera [m]", self._texto("cumbrera"))
        form.addRow("Dimensión normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        form.addRow("Altura media de cubierta h [m]", self._texto("altura"))
        form.addRow("Ángulo de cubierta θ [grados]", self._texto("theta"))
        self.agregar_bloque_viento(form)
        self._agregar_bloque_aberturas(form)
        form.addRow("Factor de ráfaga (Art. 1.9)", self._combo("metodo_g", list(METODOS_G_UI)))
        form.addRow("Frecuencia natural n1", self._combo("origen_n1", list(SISTEMAS_N1_UI)))
        form.addRow("n1 [Hz]", self._texto("n1"))
        form.addRow("Amortiguamiento β [%]", self._texto("beta"))
        nota_g = QLabel("Gf usa n1 y β; con «Estimar» n1 sale de la frecuencia aproximada del Art. 1.9.3 "
                        "(h < 90 m y h < 4·L). β orientativo (Coment. C 1.9): acero 1 %, hormigón 1,5–2 %.")
        nota_g.setWordWrap(True)
        nota_g.setStyleSheet("color: #6b7280;")
        form.addRow(nota_g)
        form.addRow("Forzar factor de ráfaga G (vacío = según el método)", self._texto("g"))
        self._campos["metodo_g"].currentIndexChanged.connect(self._on_metodo_g)
        self._campos["origen_n1"].currentIndexChanged.connect(self._on_metodo_g)

        calcular = QPushButton("Calcular")
        calcular.clicked.connect(self.calcular)
        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        exportar = QPushButton("Exportar memoria de cálculo (PDF)…")
        exportar.clicked.connect(self.exportar_pdf)
        fila = QHBoxLayout()
        fila.addWidget(calcular)
        fila.addWidget(restablecer)

        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        titulo = QLabel("Datos de entrada")
        titulo.setStyleSheet("font-weight: bold; font-size: 14px;")
        lay.addWidget(titulo)
        lay.addLayout(form)
        lay.addLayout(fila)
        lay.addWidget(exportar)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        scroll.setMinimumWidth(430)
        scroll.setMaximumWidth(520)
        return scroll

    def _agregar_bloque_aberturas(self, form: QFormLayout) -> None:
        """Áreas de aberturas por superficie y botón que deriva la clasificación de cerramiento (Art. 1.10)
        con las áreas brutas de la nave; el resultado se vuelca en el combo «Clasificación de cerramiento»."""
        titulo = QLabel("Clasificar el cerramiento desde las aberturas (Art. 1.10, opcional)")
        titulo.setStyleSheet("font-weight: bold; margin-top: 6px;")
        form.addRow(titulo)
        for clave, etiqueta in ABERTURAS.items():
            form.addRow(f"Aberturas {etiqueta.lower()} [m²]", self._texto(clave))
        boton = QPushButton("Clasificar con estas aberturas")
        boton.clicked.connect(self.clasificar_por_aberturas)
        form.addRow(boton)
        self.resultado_aberturas = QLabel("Vacío = sin aberturas en esa superficie.")
        self.resultado_aberturas.setWordWrap(True)
        self.resultado_aberturas.setStyleSheet("color: #6b7280;")
        form.addRow(self.resultado_aberturas)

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
        texto = f"Resultado: {clave.replace('_', ' ')}."
        if resultado.paredes_dominantes:
            texto += f" Abertura dominante en: {', '.join(resultado.paredes_dominantes)}."
        if clave in ("parcialmente_abierto", "parcialmente_cerrado"):
            texto += " Completá la altura de la abertura más alta."
        self.resultado_aberturas.setText(texto + "\n" + "\n".join(resultado.resumen()))
        return clave

    def _on_metodo_g(self) -> None:
        flexible = METODOS_G_UI.get(self.valor("metodo_g")) == "flexible"
        dato = SISTEMAS_N1_UI.get(self.valor("origen_n1")) is None
        self._campos["origen_n1"].setEnabled(flexible)
        self._campos["n1"].setEnabled(flexible and dato)
        self._campos["beta"].setEnabled(flexible)

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()

        self.vista = MplCanvas((8, 3.2))
        vista = QWidget()
        lv = QVBoxLayout(vista)
        ayuda = QLabel("Se actualiza sola a medida que cambiás cumbrera, normal a cumbrera, altura "
                       "o θ. En el 3D: botón izquierdo rota, derecho desplaza, rueda hace zoom y doble clic restablece; también hay vistas predefinidas abajo.")
        ayuda.setStyleSheet("color: #6b7280;")
        ayuda.setWordWrap(True)
        lv.addWidget(ayuda)
        lv.addWidget(self.vista, 1)
        self.tabs.addTab(vista, "Vista de la nave")

        self.combo_direccion = QComboBox()
        self.combo_direccion.addItems(list(DIRECCIONES_VISTA))
        self.combo_gcpi = QComboBox()
        self.combo_gcpi.addItems(["GCpi+", "GCpi-"])
        self.combo_techo = QComboBox()
        self.combo_techo.addItems(["Succión", "Presión"])
        sel = QHBoxLayout()
        for texto, combo in (("Dirección de viento:", self.combo_direccion),
                             ("Presión interna:", self.combo_gcpi),
                             ("Caso de cubierta:", self.combo_techo)):
            sel.addWidget(QLabel(texto))
            sel.addWidget(combo)
        sel.addStretch(1)
        self.presiones = MplCanvas((11, 4.6))
        self.tabs.addTab(self.presiones, "Esquema de presiones")

        # Vista 3D grande con flechas proporcionales a |p| (idea de la calculadora web «CIRSOC Viento»).
        self.presiones_3d = MplCanvas((11, 6.2))
        p3d = QWidget()
        l3 = QVBoxLayout(p3d)
        ayuda_3d = QLabel("Flechas normales a cada cara, de largo proporcional a |p|: la presión empuja la cara, "
                          "la succión sale de ella. Botón izquierdo rota; doble clic restablece.")
        ayuda_3d.setStyleSheet("color: #6b7280;")
        ayuda_3d.setWordWrap(True)
        l3.addWidget(ayuda_3d)
        l3.addWidget(self.presiones_3d, 1)
        self.tabs.addTab(p3d, "Presiones en 3D")

        self.reporte = ReporteTexto(resaltador=ResaltadoReporte)
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        self.reporte.setPlainText(TEXTO_INICIAL)

        # El caso de carga mostrado (dirección, GCpi, cubierta) vale para las dos vistas de presiones: va arriba
        # de las pestañas y solo se ve en ellas.
        self.barra_caso = QWidget()
        self.barra_caso.setLayout(sel)
        self.tabs.currentChanged.connect(self._on_pestana)
        contenedor = QWidget()
        lc = QVBoxLayout(contenedor)
        lc.setContentsMargins(0, 0, 0, 0)
        lc.addWidget(self.barra_caso)
        lc.addWidget(self.tabs, 1)
        self._on_pestana()
        return contenedor

    def _on_pestana(self) -> None:
        self.barra_caso.setVisible(self.tabs.currentWidget() in (self.presiones, self.presiones_3d.parentWidget()))

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        """Arma el `Namespace` del pipeline; levanta `ErrorEntrada` ante datos faltantes o inválidos."""
        clasificacion = self.valor("clasificacion")
        altura_abertura = self.altura_abertura()
        return argparse.Namespace(
            cumbrera=self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
            altura=self._leer_float("altura", "Altura media de cubierta"),
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            clasificacion=clasificacion,
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            altura_abertura=altura_abertura,
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            **self._args_g(),
        )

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
        self._on_clasificacion()
        self._on_metodo_g()
        self.resultado_aberturas.setText("Vacío = sin aberturas en esa superficie.")
        if avisar:
            self.reporte.setPlainText(TEXTO_INICIAL)

    def actualizar_vistas(self) -> None:
        """Redibuja la vista y el esquema de presiones con el formulario actual, sin esperar a
        «Calcular». Ante datos incompletos deja un aviso en vez de lanzar una excepción."""
        self._timer.stop()
        valores = {c: a_float(self.valor(c)) for c in CAMPOS_GEOMETRICOS}
        geo = None
        if all(v is not None for v in valores.values()):
            geo = visual_edificio.geometria_valida(
                valores["cumbrera"], valores["normal_cumbrera"], valores["altura"], valores["theta"])
        visual_edificio.dibujar(self.vista.figura, geo)
        self.vista.redibujar()

        try:
            self._ultimo_resultado = calcular_resultados(self.armar_args())
        except ErrorEntrada:
            self._ultimo_resultado = None
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado al actualizar las vistas")
            self._ultimo_resultado = None

        direccion = DIRECCIONES_VISTA[self.combo_direccion.currentText()]
        zonas = self._ultimo_resultado.resultados[direccion] if self._ultimo_resultado is not None else None
        visual_edificio.dibujar_esquema_presiones(
            self.presiones.figura, geo, zonas, direccion,
            self.combo_gcpi.currentText() == "GCpi+", self.combo_techo.currentText() == "Succión")
        self.presiones.redibujar()
        visual_edificio.dibujar_presiones_3d(
            self.presiones_3d.figura, geo, zonas, direccion,
            self.combo_gcpi.currentText() == "GCpi+", self.combo_techo.currentText() == "Succión")
        self.presiones_3d.redibujar()

    # ---------------------------------------------------------------- acciones
    def calcular(self) -> None:
        try:
            reporte = generar_reporte(self.armar_args())
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "Error de cálculo", self.mensaje_error(exc))
            return
        self.reporte.setPlainText(reporte)
        self.tabs.setCurrentWidget(self.reporte)

    def exportar_pdf(self) -> None:
        try:
            args = self.armar_args()
            resultado = calcular_resultados(args)
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "No se puede exportar", self.mensaje_error(exc))
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_edificio_{date.today().isoformat()}.pdf", "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf.generar_memoria_pdf(
                ruta, args, resultado, DIRECCIONES_VISTA[self.combo_direccion.currentText()],
                self.combo_gcpi.currentText() == "GCpi+", self.combo_techo.currentText() == "Succión")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
