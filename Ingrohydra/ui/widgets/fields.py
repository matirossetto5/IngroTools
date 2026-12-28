"""Fábricas de controles que comparten las páginas. El estilo visual (colores, bordes, foco) lo da
`ingro_brand/style.qss`; acá solo se fija el comportamiento (rangos, decimales, autocompletado)."""

from __future__ import annotations

import math

from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLabel, QSpinBox

from ingro_brand.buscable import hacer_buscable
from ingro_brand.numeros import CampoDecimal


def spin_float(minimo: float = 0.0, maximo: float = 1_000_000.0, decimales: int = 3,
               valor: float = 0.0, paso: float = 0.01, sufijo: str = "") -> QDoubleSpinBox:
    s = CampoDecimal()
    s.setRange(minimo, maximo)
    s.setDecimals(decimales)
    s.setSingleStep(paso)
    s.setValue(valor)
    if sufijo:
        s.setSuffix(" " + sufijo)
    return s


def spin_int(minimo: int = 1, maximo: int = 1000, valor: int = 1, sufijo: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(minimo, maximo)
    s.setValue(valor)
    if sufijo:
        s.setSuffix(" " + sufijo)
    return s


def combo(items: list[str], editable: bool = False) -> QComboBox:
    c = QComboBox()
    c.addItems(items)
    c.setEditable(editable)
    return c


def combo_buscable(items: list[str]) -> QComboBox:
    """Combo en el que se escribe para filtrar (`ingro_brand.buscable`)."""
    c = QComboBox()
    c.addItems(items)
    hacer_buscable(c)
    return c


def leer_numero(texto: str) -> float:
    """Número escrito en una celda (coma o punto decimal). ValueError si no es un número común (nan e inf tampoco)."""
    numero = float(texto.strip().replace(",", "."))
    if not math.isfinite(numero):
        raise ValueError(texto)
    return numero


def subtitulo(texto: str) -> QLabel:
    label = QLabel(texto)
    label.setObjectName("pageSubheader")
    return label


AVISO_LLUVIA_ESTIMADA = (
    "⚠ Intensidad estimada por analogía climática regional (no de la tabla de "
    "referencia). Verificar con la curva IDF de la estación más cercana antes de "
    "usarla en un proyecto ejecutivo."
)


def aviso_lluvia() -> QLabel:
    """Etiqueta de advertencia (oculta) para las localidades con intensidad estimada."""
    label = QLabel(AVISO_LLUVIA_ESTIMADA)
    label.setWordWrap(True)
    label.setStyleSheet("color: #92400e; font-size: 12px;")
    label.setVisible(False)
    return label
