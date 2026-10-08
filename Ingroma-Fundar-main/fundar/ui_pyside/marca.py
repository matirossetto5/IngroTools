"""Barra de marca (logo + producto + subtítulo) compartida por las ventanas de Fundar."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ingro_brand import wordmark_pixmap

SUBTITULO = "Cálculo y dimensionamiento de fundaciones — CIRSOC 201-2025"


def barra_marca(producto: str = "Ingroma Fundar", subtitulo: str = SUBTITULO) -> QWidget:
    bar = QWidget()
    bar.setObjectName("brandBar")
    logo = QLabel()
    pixmap = wordmark_pixmap(26)
    if not pixmap.isNull():
        logo.setPixmap(pixmap)
    lbl_producto = QLabel(producto)
    lbl_producto.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
    lbl_sub = QLabel(subtitulo)
    lbl_sub.setStyleSheet("color: #9aa5b1; padding-left: 12px;")
    row = QHBoxLayout(bar)
    row.setContentsMargins(16, 10, 16, 10)
    row.addWidget(logo)
    row.addWidget(lbl_producto)
    row.addWidget(lbl_sub)
    row.addStretch()
    return bar
