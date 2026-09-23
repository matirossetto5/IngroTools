"""Render de fórmulas a imagen tipo ecuación de Word/Equation Editor, usando
el motor mathtext de matplotlib (no requiere una instalación de LaTeX
externa). Se usa desde `memoria.py` para insertar las ecuaciones de la
memoria de cálculo con fracciones, raíces y sub/superíndices apilados en
lugar de texto plano con "/", "√" y "_".

Dos formas de uso:

  - `formula_png(linea)`: PNG en memoria — para las ecuaciones "Expresión:"
    (bloque aparte, `Referencia.expresion_tex`).
  - `formula_archivo(linea, fontsize)`: PNG cacheado en un archivo temporal
    — necesario para insertar la fórmula *inline*, dentro del texto de un
    paso (`<img src="...">` en un `Paragraph` de reportlab exige una ruta,
    no admite bytes en memoria).
"""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
from functools import lru_cache
from io import BytesIO

COLOR = "#0b3d91"
DPI = 200
FONTSIZE = 11.0

_CACHE_DIR = os.path.join(tempfile.gettempdir(), "fundar_eq_cache")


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


@lru_cache(maxsize=512)
def formula_archivo(linea: str, fontsize: float = FONTSIZE) -> tuple[str, tuple[float, float]]:
    """Como `formula_png`, pero escribe la imagen a un archivo en un caché
    temporal (por hash del contenido) y devuelve su ruta, para usarla en un
    tag `<img>` inline dentro de un `Paragraph`."""
    png, tam = formula_png(linea, fontsize)
    os.makedirs(_CACHE_DIR, exist_ok=True)
    clave = hashlib.md5(f"{fontsize}:{linea}".encode("utf-8")).hexdigest()
    ruta = os.path.join(_CACHE_DIR, f"{clave}.png")
    if not os.path.exists(ruta):
        with open(ruta, "wb") as f:
            f.write(png)
    return ruta, tam
