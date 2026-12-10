"""SVG -> imagen RGBA para las memorias (PDF/Word) del motor común (esquemas de Entrepisos); usa QtSvg, así el motor sigue sin Qt."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def svg_a_array(svg: str, ancho_px: int = 1500) -> np.ndarray | None:
    """Dibuja el SVG sobre fondo blanco con `ancho_px` de ancho; None si el SVG no se puede leer."""
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return None
    tam = renderer.defaultSize()
    if tam.width() <= 0 or tam.height() <= 0:
        return None
    alto_px = max(1, round(ancho_px * tam.height() / tam.width()))
    imagen = QImage(ancho_px, alto_px, QImage.Format.Format_RGBA8888)
    imagen.fill(QColor("white"))
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    renderer.render(pintor)
    pintor.end()
    ptr = imagen.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8, count=imagen.sizeInBytes()).reshape(alto_px, imagen.bytesPerLine() // 4, 4)
    return arr[:, :ancho_px, :].copy()


__all__ = ["svg_a_array"]
