"""Diálogo que muestra una página del reglamento renderizada como imagen."""

from __future__ import annotations

from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QScrollArea, QVBoxLayout, QWidget


class VisorPagina(QDialog):
    def __init__(self, imagen: QImage, titulo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        etiqueta = QLabel()
        etiqueta.setPixmap(QPixmap.fromImage(imagen))
        scroll = QScrollArea()
        scroll.setWidget(etiqueta)
        QVBoxLayout(self).addWidget(scroll)
        self.resize(900, 800)
