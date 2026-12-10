"""Reporte de texto con citas normativas clicables: cada «Art. …», «Fig. …» o «Tabla …» se subraya y, al hacer
clic, abre la página del reglamento donde está (ver `ui/reglamento.py`)."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from ..citas import Cita, cita_en, encontrar_citas
from .visor_pagina import abrir_cita

COLOR_CITA = "#1d5fa8"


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
