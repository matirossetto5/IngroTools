"""Fábricas de controles reutilizables entre las 3 páginas (Canales,
Bajantes, Conductales), en la línea de `gui/widgets.py` de la GUI Tkinter
original: mismo patrón, adaptado a PySide6. El estilo visual (colores,
bordes, foco) lo da `ingro_brand/style.qss`; acá solo se fija el
comportamiento (rangos, decimales, autocompletado)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QCompleter, QDoubleSpinBox, QLabel, QSpinBox


def spin_float(minimo: float = 0.0, maximo: float = 1_000_000.0, decimales: int = 3,
               valor: float = 0.0, paso: float = 0.01, sufijo: str = "") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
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
    """Combo con autocompletado por substring (equivalente al combo
    "buscable" de la GUI Tkinter: se tipea para filtrar, sin distinguir
    mayúsculas/acentos en la búsqueda de Qt)."""
    c = QComboBox()
    c.addItems(items)
    c.setEditable(True)
    c.setInsertPolicy(QComboBox.NoInsert)
    completer = QCompleter(items, c)
    completer.setCaseSensitivity(Qt.CaseInsensitive)
    completer.setFilterMode(Qt.MatchContains)
    completer.setCompletionMode(QCompleter.PopupCompletion)
    c.setCompleter(completer)
    return c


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
