"""Tabla con una sección por resultado (título, encabezados de columnas, filas y notas), para los
resultados de ``gui.tablas_resultado.Seccion`` (silos y tanques, otras estructuras)."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from gui.tablas_resultado import formatear

FONDO_SECCION, COLOR_NEGATIVO, COLOR_NOTA = "#eef2f7", "#b91c1c", "#6b7280"
PREFIJOS_NEGATIVOS = ("p", "cp", "gcp", "neg", "tabla", "formula", "a", "b")


def crear_tabla() -> QTableWidget:
    t = QTableWidget(0, 1)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    return t


def _item(texto: str, negrita=False, derecha=False, fondo=None, color=None) -> QTableWidgetItem:
    item = QTableWidgetItem(texto)
    if negrita:
        f = QFont(item.font())
        f.setBold(True)
        item.setFont(f)
    if derecha:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if fondo:
        item.setBackground(QBrush(QColor(fondo)))
    if color:
        item.setForeground(QBrush(QColor(color)))
    return item


def poblar(tabla: QTableWidget, secciones) -> None:
    """Vuelca ``secciones`` en ``tabla``; los valores negativos de presiones y coeficientes van en rojo."""
    tabla.clear()
    ncols = 1 + max((len(s.columnas) for s in secciones), default=1)
    tabla.setColumnCount(ncols)
    tabla.setRowCount(0)
    for sec in secciones:
        fila = tabla.rowCount()
        tabla.insertRow(fila)
        tabla.setItem(fila, 0, _item(f"{sec.titulo}   [{sec.cita}]", negrita=True, fondo=FONDO_SECCION))
        tabla.setSpan(fila, 0, 1, ncols)
        tabla.insertRow(fila + 1)
        tabla.setItem(fila + 1, 0, _item("", negrita=True))
        for c, (_, titulo, _) in enumerate(sec.columnas, start=1):
            tabla.setItem(fila + 1, c, _item(titulo, negrita=True, derecha=True))
        for f in sec.filas:
            fila = tabla.rowCount()
            tabla.insertRow(fila)
            tabla.setItem(fila, 0, _item(f.etiqueta))
            for c, (clave, _, fmt) in enumerate(sec.columnas, start=1):
                v = f.valores[clave]
                negativo = (isinstance(v, (int, float)) and not math.isnan(v) and v < 0
                            and clave.startswith(PREFIJOS_NEGATIVOS))
                tabla.setItem(fila, c, _item(formatear(v, fmt), derecha=True,
                                             color=COLOR_NEGATIVO if negativo else None))
        for nota in sec.notas:
            fila = tabla.rowCount()
            tabla.insertRow(fila)
            tabla.setItem(fila, 0, _item(nota, color=COLOR_NOTA))
            tabla.setSpan(fila, 0, 1, ncols)
