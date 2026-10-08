"""Pestaña «Edificio — SPRFV» (PySide6): migración de `gui/gui_edificio.py` (Tkinter).

Formulario a la izquierda; a la derecha la vista de la nave, el esquema de presiones y el
reporte / memoria de cálculo. Las vistas se redibujan solas al editar (con retardo), el
botón «Calcular» genera el reporte de texto y «Exportar» la memoria en PDF. No agrega
cálculo: arma el mismo `argparse.Namespace` que la CLI y usa `gui.ejecutar_edificio_sprfv`."""

from __future__ import annotations

import argparse
import logging
import re
from datetime import date

from PySide6.QtCore import QRegularExpression, QTimer
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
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
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.visor_pagina import VisorPagina

logger = logging.getLogger(__name__)

PERSONALIZADO = "(Personalizado)"
CLASIFICACIONES_CON_ABERTURA = {"parcialmente_abierto", "parcialmente_cerrado"}
CAMPOS_GEOMETRICOS = ("cumbrera", "normal_cumbrera", "altura", "theta")
RETARDO_REDIBUJADO_MS = 150
DIRECCIONES_VISTA = {
    "Normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Paralela a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}
DEFECTOS = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "v": "45",
    "exposicion": "C", "clasificacion": "cerrado", "kzt": "1.0", "altitud": "0",
    "altura_abertura": "", "g": "", "ciudad": PERSONALIZADO, "categoria_riesgo": "II",
}
TEXTO_INICIAL = 'Completá los datos y apretá "Calcular" para ver el reporte y la memoria de cálculo acá.'

_RE_SECCION = re.compile(r"^\d+\.\s")
_RE_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_RE_ZONA = re.compile(r"^\s*·\s")
_RE_CITA = QRegularExpression(r"\[[^\]]*(?:Art\.|Fig\.|Tabla)[^\]]*\]")


def _fmt(color: str, negrita: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if negrita:
        f.setFontWeight(QFont.Bold)
    return f


class ResaltadoReporte(QSyntaxHighlighter):
    """Títulos de sección, subsecciones, zonas y citas normativas ([Art. …] / [Fig. …])."""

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
        it = _RE_CITA.globalMatch(linea)
        while it.hasNext():
            m = it.next()
            self.setFormat(m.capturedStart(), m.capturedLength(), _fmt("#a15c00"))


def _a_float(texto: str) -> float | None:
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


class EdificioSprfvPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._campos: dict[str, QWidget] = {}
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
        for w in self._campos.values():
            (w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged).connect(
                self._programar)
        for combo in (self.combo_direccion, self.combo_gcpi, self.combo_techo):
            combo.currentIndexChanged.connect(self._programar)
        self.actualizar_vistas()

    # ---------------------------------------------------------------- formulario
    def _texto(self, clave: str) -> QLineEdit:
        edit = QLineEdit()
        self._campos[clave] = edit
        return edit

    def _combo(self, clave: str, opciones: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.addItems(opciones)
        self._campos[clave] = combo
        return combo

    def _build_formulario(self) -> QWidget:
        form = QFormLayout()
        form.addRow("Dimensión paralela a la cumbrera [m]", self._texto("cumbrera"))
        form.addRow("Dimensión normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        form.addRow("Altura media de cubierta h [m]", self._texto("altura"))
        form.addRow("Ángulo de cubierta θ [grados]", self._texto("theta"))
        form.addRow("Velocidad básica del viento V [m/s]", self._texto("v"))

        # Ciudad + categoría de riesgo (Fig. 1.5-1D, Art. 1.5.1): completan V con la tabla del
        # propio reglamento. Para otras localidades, «Ver mapa de viento» abre el mapa real.
        form.addRow("Ciudad (Fig. 1.5-1D, opcional)",
                    self._combo("ciudad", [PERSONALIZADO] + ciudades_disponibles()))
        form.addRow("Categoría de Riesgo (Art. 1.14)", self._combo("categoria_riesgo", ["I", "II", "III", "IV"]))
        self._campos["ciudad"].currentIndexChanged.connect(self._on_ciudad_o_riesgo)
        self._campos["categoria_riesgo"].currentIndexChanged.connect(self._on_ciudad_o_riesgo)
        mapa = QPushButton("Ver mapa de viento")
        mapa.clicked.connect(self.ver_mapa_viento)
        completo = QPushButton("Ver reglamento completo")
        completo.clicked.connect(self.ver_reglamento_completo)
        fila_mapa = QHBoxLayout()
        fila_mapa.addWidget(mapa)
        fila_mapa.addWidget(completo)
        form.addRow(fila_mapa)

        form.addRow("Categoría de exposición", self._combo("exposicion", ["B", "C", "D"]))
        form.addRow("Clasificación de cerramiento",
                    self._combo("clasificacion", sorted(_NOMBRES_CLASIFICACION)))
        self._campos["clasificacion"].currentIndexChanged.connect(self._on_clasificacion)
        form.addRow("Factor topográfico Kzt (1,0 = sin efectos)", self._texto("kzt"))
        form.addRow("Altitud del terreno s.n.m. [m]", self._texto("altitud"))
        form.addRow("Altura de la abertura más alta [m]", self._texto("altura_abertura"))
        nota = QLabel("Obligatorio para clasificación parcialmente abierta o parcialmente "
                      "cerrada (Art. 2.4.1).")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: #6b7280;")
        form.addRow(nota)
        form.addRow("Forzar factor de ráfaga G (vacío = 0,85, rígido)", self._texto("g"))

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

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()

        self.vista = MplCanvas((8, 3.2))
        vista = QWidget()
        lv = QVBoxLayout(vista)
        ayuda = QLabel("Se actualiza sola a medida que cambiás cumbrera, normal a cumbrera, altura "
                       "o θ. Arrastrá el 3D para rotar, rueda del mouse para zoom.")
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
        pres = QWidget()
        lp = QVBoxLayout(pres)
        lp.addLayout(sel)
        lp.addWidget(self.presiones, 1)
        self.tabs.addTab(pres, "Esquema de presiones")

        self.reporte = QPlainTextEdit()
        self.reporte.setReadOnly(True)
        self.reporte.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.reporte.setFont(fuente)
        self._resaltado = ResaltadoReporte(self.reporte.document())
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        self.reporte.setPlainText(TEXTO_INICIAL)
        return self.tabs

    # ---------------------------------------------------------------- lectura / escritura
    def valor(self, clave: str) -> str:
        w = self._campos[clave]
        return w.currentText() if isinstance(w, QComboBox) else w.text()

    def poner(self, clave: str, valor: str) -> None:
        w = self._campos[clave]
        if isinstance(w, QComboBox):
            i = w.findText(valor)
            if i >= 0:
                w.setCurrentIndex(i)
        else:
            w.setText(valor)

    def _leer_float(self, clave: str, etiqueta: str) -> float:
        texto = self.valor(clave).strip().replace(",", ".")
        try:
            return float(texto)
        except ValueError:
            raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None

    def _leer_float_opcional(self, clave: str, etiqueta: str) -> float | None:
        if not self.valor(clave).strip():
            return None
        return self._leer_float(clave, etiqueta)

    def armar_args(self) -> argparse.Namespace:
        """Arma el `Namespace` del pipeline; levanta `ErrorEntrada` ante datos faltantes o inválidos."""
        clasificacion = self.valor("clasificacion")
        altura_abertura = None
        if clasificacion in CLASIFICACIONES_CON_ABERTURA:
            altura_abertura = self._leer_float_opcional("altura_abertura", "Altura de la abertura más alta")
            if altura_abertura is None:
                raise ErrorEntrada("Esta clasificación necesita la altura de la abertura más alta (Art. 2.4.1).")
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
        )

    # ---------------------------------------------------------------- reacciones
    def _on_clasificacion(self) -> None:
        requiere = self.valor("clasificacion") in CLASIFICACIONES_CON_ABERTURA
        edit = self._campos["altura_abertura"]
        edit.setEnabled(requiere)
        if not requiere:
            edit.setText("")

    def _on_ciudad_o_riesgo(self) -> None:
        ciudad = self.valor("ciudad")
        if ciudad == PERSONALIZADO:
            return
        categoria = CategoriaRiesgo[self.valor("categoria_riesgo")]
        self.poner("v", f"{v_por_ciudad(ciudad, categoria):.1f}")

    def _programar(self) -> None:
        self._timer.start()

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        self._on_clasificacion()
        if avisar:
            self.reporte.setPlainText(TEXTO_INICIAL)

    def actualizar_vistas(self) -> None:
        """Redibuja la vista y el esquema de presiones con el formulario actual, sin esperar a
        «Calcular». Ante datos incompletos deja un aviso en vez de lanzar una excepción."""
        self._timer.stop()
        valores = {c: _a_float(self.valor(c)) for c in CAMPOS_GEOMETRICOS}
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

    # ---------------------------------------------------------------- acciones
    @staticmethod
    def _mensaje(exc: ErrorEntrada) -> str:
        return str(exc) + (f"\n\n{exc.sugerencia}" if exc.sugerencia else "")

    def calcular(self) -> None:
        try:
            reporte = generar_reporte(self.armar_args())
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "Error de cálculo", self._mensaje(exc))
            return
        self.reporte.setPlainText(reporte)
        self.tabs.setCurrentIndex(2)

    def exportar_pdf(self) -> None:
        try:
            args = self.armar_args()
            resultado = calcular_resultados(args)
        except ErrorEntrada as exc:
            QMessageBox.critical(self, "No se puede exportar", self._mensaje(exc))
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

    def ver_mapa_viento(self) -> None:
        pagina = reglamento.pagina_mapa(self.valor("ciudad") == PERSONALIZADO,
                                        self.valor("categoria_riesgo"))
        try:
            png = reglamento.renderizar_pagina(pagina)
        except FileNotFoundError as exc:
            QMessageBox.critical(self, "No se encontró el PDF", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 -- cualquier falla de lectura se informa igual
            QMessageBox.critical(self, "No se pudo leer el PDF", str(exc))
            return
        VisorPagina(f"CIRSOC 102-25 — página {pagina}", png, self).exec()

    def ver_reglamento_completo(self) -> None:
        if not reglamento.RUTA_REGLAMENTO.exists():
            QMessageBox.critical(self, "No se encontró el PDF",
                                 f"No está el archivo:\n{reglamento.RUTA_REGLAMENTO}")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(reglamento.RUTA_REGLAMENTO)))
