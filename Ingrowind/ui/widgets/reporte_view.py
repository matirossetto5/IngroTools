"""Visor de la memoria de cálculo (texto monoespaciado) con resaltado de títulos, subsecciones,
zonas y citas normativas ([Art. …] / [Fig. …] / [Tabla …]) — equivalente a los tags de Tkinter."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QPlainTextEdit

PATRON_SECCION = re.compile(r"^\d+\.\s")
PATRON_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
PATRON_ZONA = re.compile(r"^\s*·\s")
PATRON_CITA = re.compile(r"\[[^\]]*(?:Art\.|Fig\.|Tabla)[^\]]*\]")


def _formato(color: str, negrita: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if negrita:
        f.setFontWeight(QFont.Bold)
    return f


class ResaltadorReporte(QSyntaxHighlighter):
    def __init__(self, documento) -> None:
        super().__init__(documento)
        self._doble = _formato("#1a3b5d")
        self._simple = _formato("#9aa5b1")
        self._titulo = _formato("#1a3b5d", True)
        self._seccion = _formato("#1a3b5d", True)
        self._subseccion = _formato("#33475b", True)
        self._zona = _formato("#111827", True)
        self._cita = _formato("#a15c00")

    def highlightBlock(self, linea: str) -> None:
        despojada = linea.strip()
        if despojada and set(despojada) == {"═"}:
            self.setFormat(0, len(linea), self._doble)
        elif despojada and set(despojada) == {"─"}:
            self.setFormat(0, len(linea), self._simple)
        elif despojada.startswith("MEMORIA DE CÁLCULO"):
            self.setFormat(0, len(linea), self._titulo)
        elif PATRON_SECCION.match(linea):
            self.setFormat(0, len(linea), self._seccion)
        elif PATRON_SUBSECCION.match(linea):
            self.setFormat(0, len(linea), self._subseccion)
        elif PATRON_ZONA.match(linea):
            self.setFormat(0, len(linea), self._zona)
        for m in PATRON_CITA.finditer(linea):
            self.setFormat(m.start(), m.end() - m.start(), self._cita)


class ReporteView(QPlainTextEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.setFont(fuente)
        self.setStyleSheet("background: #fbfbfb;")
        self._resaltador = ResaltadorReporte(self.document())

    def set_resultado(self, texto: str) -> None:
        self.setPlainText(texto)
