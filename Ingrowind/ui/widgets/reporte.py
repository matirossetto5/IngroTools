"""Reporte de texto con citas normativas clicables: cada «Art. …», «Fig. …» o «Tabla …» se subraya y, al hacer
clic, abre la página del reglamento donde está (ver `ui/reglamento.py`)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QSyntaxHighlighter, QTextCharFormat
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


class ResaltadorCitas(QSyntaxHighlighter):
    def highlightBlock(self, linea: str) -> None:
        resaltar_citas(self, linea)


class ReporteTexto(QPlainTextEdit):
    """Texto de solo lectura, monoespaciado, con citas clicables. `resaltador` = clase de QSyntaxHighlighter que
    ya incluya `resaltar_citas` (por defecto solo subraya las citas)."""

    def __init__(self, parent: QWidget | None = None, resaltador: type[QSyntaxHighlighter] = ResaltadorCitas) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.setFont(fuente)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._resaltador = resaltador(self.document())
        self.setToolTip("Hacé clic en una cita (Art., Fig., Tabla) para abrir esa página del reglamento.")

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
