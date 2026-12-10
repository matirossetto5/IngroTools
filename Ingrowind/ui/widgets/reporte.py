"""Reporte de texto con citas normativas clicables: cada «Art. …», «Fig. …» o «Tabla …» se subraya y, al hacer
clic, abre la página del reglamento donde está (ver `ui/reglamento.py`)."""

from __future__ import annotations

import re
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..citas import Cita, cita_en, encontrar_citas
from .memoria_html import a_html
from .visor_pagina import abrir_cita

COLOR_CITA = "#1d5fa8"
ANCHO_FIGURA = 620  # px lógicos de las figuras de la memoria guiada


def formato_cita() -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(COLOR_CITA))
    f.setFontUnderline(True)
    return f


def resaltar_citas(resaltador: QSyntaxHighlighter, linea: str) -> None:
    """Subraya las citas de `linea`. Los resaltadores de cada pestaña lo llaman al final de `highlightBlock`."""
    if resaltador.document().property("sin_citas"):  # memoria de otra edición: las citas no apuntan al PDF vigente
        return
    fmt = formato_cita()
    for c in encontrar_citas(linea):
        resaltador.setFormat(c.inicio, c.fin - c.inicio, fmt)


_RE_SECCION = re.compile(r"^\d+\.\s+\S")
_RE_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_RE_ZONA = re.compile(r"^\s*·\s")
_RE_RESULTADO = re.compile(r"=\s*(-?\d[\d.,]*\s*(?:kN/m²|N/m²|kN·m|kN|N/m|N|m/s|m²|m))\s*$")
_RE_TABLA_RAYA = re.compile(r"^\s*-{12,}\s*$")


def _fmt(color: str, negrita: bool = False, cursiva: bool = False, puntos: float = 0.0,
         fondo: str = "") -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if negrita:
        f.setFontWeight(QFont.Bold)
    if cursiva:
        f.setFontItalic(True)
    if puntos:
        f.setFontPointSize(puntos)
    if fondo:
        f.setBackground(QColor(fondo))
    return f


class ResaltadorMemoria(QSyntaxHighlighter):
    """Da forma tipográfica a las memorias de texto: título, secciones y subsecciones destacadas, líneas de
    «Fuente» atenuadas, encabezados de tabla, resultados finales resaltados y advertencias; más las citas
    normativas subrayadas y clicables. No cambia el texto, solo su formato."""

    def _antes_de_la_regla_vacio(self) -> bool:
        """El título es lo que sigue a la regla de apertura (la que no tiene texto encima); la línea que sigue a la
        regla de cierre es el subtítulo."""
        antes = self.currentBlock().previous().previous()
        return not antes.isValid() or not antes.text().strip()

    def highlightBlock(self, linea: str) -> None:
        despojada = linea.strip()
        previa = self.currentBlock().previous().text().strip() if self.currentBlock().previous().isValid() else ""
        siguiente = self.currentBlock().next().text() if self.currentBlock().next().isValid() else ""
        n = len(linea)
        if despojada and set(despojada) == {"═"}:
            self.setFormat(0, n, _fmt("#b9c7d8"))
        elif despojada and set(despojada) == {"─"}:
            self.setFormat(0, n, _fmt("#cfd8e3"))
        elif _RE_TABLA_RAYA.match(linea):
            self.setFormat(0, n, _fmt("#cbd5e1"))
        elif previa and set(previa) == {"═"} and despojada and self._antes_de_la_regla_vacio():
            self.setFormat(0, n, _fmt("#12304f", True, puntos=13))  # título del documento
        elif _RE_SECCION.match(linea):
            self.setFormat(0, n, _fmt("#16365a", True, puntos=11.5, fondo="#eaf1f9"))
        elif _RE_SUBSECCION.match(linea):
            self.setFormat(0, n, _fmt("#26496f", True))
        elif _RE_TABLA_RAYA.match(siguiente):
            self.setFormat(0, n, _fmt("#16365a", True, fondo="#f1f5f9"))  # encabezado de columnas
        elif despojada.startswith(("Fuente:", "Fuente ")):
            self.setFormat(0, n, _fmt("#6b7a8d", cursiva=True))
        elif despojada.rstrip(":").startswith(("Resumen", "Demostración")):
            self.setFormat(0, n, _fmt("#26496f", True))
        elif _RE_ZONA.match(linea):
            self.setFormat(0, n, _fmt("#1f2937", True))
        elif despojada.upper().startswith(("ADVERTENCIA", "AVISO", "⚠", "ATENCIÓN")):
            self.setFormat(0, n, _fmt("#b45309", True))
        m = _RE_RESULTADO.search(linea)
        if m and not _RE_ZONA.match(linea) and "Fuente" not in linea[:12]:
            self.setFormat(m.start(1), m.end(1) - m.start(1), _fmt("#0b6a45", True))
        resaltar_citas(self, linea)


# Nombre histórico: el resaltador por defecto de todas las memorias.
ResaltadorCitas = ResaltadorMemoria


class ReporteTexto(QPlainTextEdit):
    """Texto de solo lectura, monoespaciado, con citas clicables. `resaltador` = clase de QSyntaxHighlighter que
    ya incluya `resaltar_citas` (por defecto solo subraya las citas)."""

    def __init__(self, parent: QWidget | None = None, resaltador: type[QSyntaxHighlighter] = ResaltadorCitas) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont()
        fuente.setFamilies(["Cascadia Mono", "JetBrains Mono", "Consolas", "DejaVu Sans Mono", "Menlo", "monospace"])
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.setFont(fuente)
        # Aspecto de hoja: fondo blanco, margen interior y selección suave.
        self.setStyleSheet("QPlainTextEdit { background: #ffffff; border: 1px solid #dde2e8; border-radius: 8px;"
                           " padding: 12px 18px; color: #1f2937; selection-background-color: #cfe3ff;"
                           " selection-color: #0b1f33; }")
        self.document().setDocumentMargin(10)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._resaltador = resaltador(self.document())
        self.setToolTip("Hacé clic en una cita (Art., Fig., Tabla) para abrir esa página del reglamento.")

    def setPlainText(self, texto: str) -> None:  # noqa: N802 -- API de Qt
        super().setPlainText(texto)
        self._interlineado()

    def _interlineado(self) -> None:
        """Más aire entre renglones (se pierde al reemplazar el texto, por eso se reaplica)."""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.Document)
        formato = QTextBlockFormat()
        formato.setLineHeight(128, QTextBlockFormat.ProportionalHeight.value)
        cursor.mergeBlockFormat(formato)

    def poner_citas_activas(self, activas: bool) -> None:
        """Con ``False`` las citas no se subrayan ni abren el PDF (p. ej. memoria CIRSOC 102-2005: el visor y el
        índice de páginas son los de la edición 2025)."""
        self.document().setProperty("sin_citas", not activas)
        self._resaltador.rehighlight()
        self.setToolTip("Hacé clic en una cita (Art., Fig., Tabla) para abrir esa página del reglamento." if activas
                        else "Memoria según otra edición del reglamento: las citas no tienen enlace al PDF.")

    def cita_bajo(self, pos) -> Cita | None:
        if self.document().property("sin_citas"):
            return None
        cursor = self.cursorForPosition(pos)
        return cita_en(cursor.block().text(), cursor.positionInBlock())

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:
        self.viewport().setCursor(Qt.PointingHandCursor if self.cita_bajo(ev.position().toPoint())
                                  else Qt.IBeamCursor)
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:
        super().mouseReleaseEvent(ev)
        if ev.button() == Qt.LeftButton and not self.textCursor().hasSelection():
            cita = self.cita_bajo(ev.position().toPoint())
            if cita is not None:
                self.abrir(cita)

    def abrir(self, cita: Cita) -> None:
        abrir_cita(self, cita)


class MemoriaGuiada(QWidget):
    """Memoria de cálculo para leer: vista guiada (pasos, ecuaciones con su «Donde», tablas) y, a un clic, el texto
    original. Mismo contrato que ``ReporteTexto`` (``setPlainText`` / ``toPlainText`` / ``poner_citas_activas``):
    el texto original es la fuente de verdad (lo que se exporta y lo que verifican los tests)."""

    _ESTILO_BOTON = ("QPushButton { background: #ffffff; border: 1px solid #d5dce5; padding: 3px 10px; color: #334155;"
                     " font-size: 12px; } QPushButton:hover { border-color: #9fb3c8; }"
                     " QPushButton:checked { background: #1d5fa8; color: white; border-color: #1d5fa8; }")

    def __init__(self, parent: QWidget | None = None, resaltador: type[QSyntaxHighlighter] = ResaltadorCitas) -> None:
        super().__init__(parent)
        self._original = ""
        self._citas: list[Cita] = []
        self._activas = True
        self._casos_figuras: list[str] = []
        self._fabrica_figuras: Callable[[str], QImage] | None = None
        self._destino_figuras: Callable[[str], str] = lambda caso: ""
        self._figuras_pendientes = False
        self.texto = ReporteTexto(resaltador=resaltador)
        self.navegador = QTextBrowser()
        self.navegador.setOpenLinks(False)
        self.navegador.setOpenExternalLinks(False)
        self.navegador.anchorClicked.connect(self._enlace)
        self.navegador.setStyleSheet("QTextBrowser { background: #ffffff; border: 1px solid #dde2e8; border-radius: 8px;"
                                     " padding: 6px 12px; }")
        self.pila = QStackedWidget()
        self.pila.addWidget(self.navegador)
        self.pila.addWidget(self.texto)

        self.boton_guiada = QPushButton("Vista guiada")
        self.boton_texto = QPushButton("Ver texto original")
        for b in (self.boton_guiada, self.boton_texto):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(self._ESTILO_BOTON)
        self.boton_guiada.setChecked(True)
        self.boton_guiada.clicked.connect(lambda: self.mostrar_guiada(True))
        self.boton_texto.clicked.connect(lambda: self.mostrar_guiada(False))
        menos, mas, copiar = QPushButton("A−"), QPushButton("A+"), QPushButton("Copiar texto")
        for b, ayuda in ((menos, "Letra más chica"), (mas, "Letra más grande"),
                         (copiar, "Copia la memoria (texto plano) al portapapeles")):
            b.setStyleSheet(self._ESTILO_BOTON)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(ayuda)
        menos.clicked.connect(lambda: self._zoom(-1))
        mas.clicked.connect(lambda: self._zoom(+1))
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(self._original))
        barra = QHBoxLayout()
        barra.setContentsMargins(0, 0, 0, 0)
        barra.setSpacing(4)
        barra.addWidget(self.boton_guiada)
        barra.addWidget(self.boton_texto)
        barra.addSpacing(10)
        leyenda = QLabel("Cada paso muestra la ecuación, el reemplazo con tus datos y el resultado.")
        leyenda.setStyleSheet("color: #6b7a8d; font-size: 12px;")
        barra.addWidget(leyenda, 1)
        for b in (menos, mas, copiar):
            barra.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.addLayout(barra)
        lay.addWidget(self.pila, 1)

    # ------------------------------------------------------------------ contrato de ReporteTexto
    def setPlainText(self, texto: str) -> None:  # noqa: N802 -- API de Qt
        self._original = texto
        self.texto.setPlainText(texto)
        self._renderizar()

    def toPlainText(self) -> str:  # noqa: N802
        return self._original

    def document(self):
        return self.texto.document()

    def poner_citas_activas(self, activas: bool) -> None:
        self._activas = activas
        self.texto.poner_citas_activas(activas)
        if self._original:
            self._renderizar()

    def cita_bajo(self, pos) -> Cita | None:
        return self.texto.cita_bajo(pos)

    # ------------------------------------------------------------------ vista guiada
    def mostrar_guiada(self, guiada: bool) -> None:
        self.pila.setCurrentWidget(self.navegador if guiada else self.texto)
        self.boton_guiada.setChecked(guiada)
        self.boton_texto.setChecked(not guiada)

    def poner_figuras(self, casos: list[str], fabrica: Callable[[str], QImage] | None,
                      destino: Callable[[str], str] | None = None) -> None:
        """Figuras de la memoria: ``fabrica(caso)`` devuelve la imagen de cada caso (p. ej. el modelo 3D). Se dibujan
        recién cuando la memoria se ve, para no pagar el render en cada tecla del formulario. ``destino(caso)`` es un
        texto del título del paso donde va esa figura (sin destino, va al bloque del principio)."""
        self._destino_figuras = destino or (lambda caso: "")
        self._casos_figuras = list(casos) if fabrica is not None else []
        self._fabrica_figuras = fabrica
        if self._original:
            self._renderizar()

    def showEvent(self, event) -> None:  # noqa: N802 -- API de Qt
        super().showEvent(event)
        if self._figuras_pendientes:
            self._renderizar()

    def _renderizar(self) -> None:
        imagenes: list[tuple[str, QImage]] = []
        self._figuras_pendientes = bool(self._casos_figuras) and not self.isVisible()
        if self._casos_figuras and self._fabrica_figuras is not None and not self._figuras_pendientes:
            try:
                imagenes = [(caso, self._fabrica_figuras(caso)) for caso in self._casos_figuras]
            except Exception:  # noqa: BLE001 -- un dibujo que falla no debe dejar la memoria en blanco
                imagenes = []
        figuras = [(caso, f"fig:{k}", round(ANCHO_FIGURA * img.height() / max(img.width(), 1)),
                    self._destino_figuras(caso))
                   for k, (caso, img) in enumerate(imagenes)]
        pagina, self._citas = a_html(self._original, self._activas, figuras)
        barra = self.navegador.verticalScrollBar().value()
        self.navegador.setHtml(pagina)
        for k, (_, img) in enumerate(imagenes):  # setHtml vacía los recursos: se agregan después
            self.navegador.document().addResource(QTextDocument.ImageResource, QUrl(f"fig:{k}"), img)
        self.navegador.verticalScrollBar().setValue(barra)

    def _zoom(self, paso: int) -> None:
        for w in (self.navegador, self.texto):
            w.zoomIn(paso) if paso > 0 else w.zoomOut(-paso)

    def _enlace(self, url: QUrl) -> None:
        if url.scheme() == "cita":
            try:
                abrir_cita(self, self._citas[int(url.path())])
            except (ValueError, IndexError):
                pass
        elif url.fragment() or url.toString().startswith("#"):
            self.navegador.scrollToAnchor(url.fragment() or url.toString().lstrip("#"))


def conectar_citas_en_tabla(tabla) -> None:
    """Doble clic en una celda con citas (columna «Fuente») abre el reglamento en esa página; si la celda trae
    varias, ofrece un menú para elegir cuál."""
    from PySide6.QtGui import QCursor
    from PySide6.QtWidgets import QMenu

    def abrir_desde(fila: int, columna: int) -> None:
        item = tabla.item(fila, columna)
        citas = encontrar_citas(item.text()) if item is not None else []
        if len(citas) == 1:
            abrir_cita(tabla, citas[0])
        elif citas:
            menu = QMenu(tabla)
            for c in citas:
                menu.addAction(f"Abrir {c.etiqueta}").triggered.connect(lambda _=False, c=c: abrir_cita(tabla, c))
            menu.exec(QCursor.pos())

    tabla.cellDoubleClicked.connect(abrir_desde)
    tabla.setToolTip("Doble clic en una celda con una cita (Art., Fig., Tabla) abre esa página del reglamento.")


def rotular_encabezados(tabla) -> None:
    """Pone en los encabezados «[N/m²]» la unidad de presión elegida (recuerda los títulos originales)."""
    from reportes import unidades as un
    base = tabla.property("encabezados_base")
    if base is None:
        base = [tabla.horizontalHeaderItem(i).text() if tabla.horizontalHeaderItem(i) else ""
                for i in range(tabla.columnCount())]
        tabla.setProperty("encabezados_base", base)
    tabla.setHorizontalHeaderLabels([un.rotular(h) for h in base])
