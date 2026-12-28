"""Render de fórmulas a imagen con el motor mathtext de matplotlib (no requiere una
instalación de LaTeX): fracciones, raíces y sub/superíndices apilados en lugar de texto
plano con "/", "√" y "_". Lo usa la vista del informe en pantalla (`ui_pyside/informe_html.py`)
para las ecuaciones de `Referencia.expresion_tex`; el PDF y el Word las arma el motor común."""

from __future__ import annotations

import struct
from functools import lru_cache
from io import BytesIO

COLOR = "#0b3d91"
DPI = 200
FONTSIZE = 11.0


@lru_cache(maxsize=256)
def _render(linea: str, fontsize: float) -> bytes:
    from matplotlib import mathtext
    from matplotlib.font_manager import FontProperties

    buf = BytesIO()
    mathtext.math_to_image(
        f"${linea}$", buf, dpi=DPI, prop=FontProperties(size=fontsize), color=COLOR,
    )
    return buf.getvalue()


def _dimensiones_png(data: bytes) -> tuple[int, int]:
    ancho, alto = struct.unpack(">II", data[16:24])
    return ancho, alto


def formula_png(linea: str, fontsize: float = FONTSIZE) -> tuple[bytes, tuple[float, float]]:
    """PNG de una línea de fórmula en mathtext y su tamaño en puntos (72
    dpi), listo para insertarse como imagen en el PDF."""
    png = _render(linea, fontsize)
    ancho_px, alto_px = _dimensiones_png(png)
    escala = 72.0 / DPI
    return png, (ancho_px * escala, alto_px * escala)
