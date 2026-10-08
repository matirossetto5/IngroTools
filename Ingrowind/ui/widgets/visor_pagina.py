"""Diálogo que muestra una página del reglamento (imagen con zoom)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget


class VisorPagina(QDialog):
    def __init__(self, titulo: str, png: bytes, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resize(900, 1000)
        self._pix = QPixmap()
        self._pix.loadFromData(png)
        self._zoom = 0.7
        self._lbl = QLabel()
        self._lbl.setAlignment(Qt.AlignCenter)
        scroll = QScrollArea()
        scroll.setWidget(self._lbl)
        scroll.setWidgetResizable(False)
        botones = QHBoxLayout()
        for texto, f in (("Acercar +", 1.25), ("Alejar −", 0.8)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, f=f: self._escalar(f))
            botones.addWidget(b)
        botones.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addLayout(botones)
        layout.addWidget(scroll, 1)
        self._escalar(1.0)

    def _escalar(self, factor: float) -> None:
        self._zoom = max(0.1, min(4.0, self._zoom * factor))
        p = self._pix.scaledToWidth(int(self._pix.width() * self._zoom), Qt.SmoothTransformation)
        self._lbl.setPixmap(p)
        self._lbl.resize(p.size())
