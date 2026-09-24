"""Pestaña provisoria para las páginas todavía no migradas a PySide6.

Reemplazar por su página real a medida que avance la migración (ver
ESTADO_MIGRACION_PYSIDE6.md, en la raíz del proyecto)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class PlaceholderPage(QWidget):
    def __init__(self, nombre: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        etiqueta = QLabel(
            f"«{nombre}» todavía no está migrada a PySide6.\n\n"
            "Disponible por ahora en la interfaz Tkinter (python run_ui.py)."
        )
        etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setStyleSheet("color: #6b7280; font-size: 13px;")
        layout.addWidget(etiqueta)
