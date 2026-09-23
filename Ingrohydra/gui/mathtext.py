"""
Render de formulas matematicas sobre un Canvas de Tkinter.

Toma el marcado de `ingrohydra.reporte.mathmarkup` (fracciones, superindices,
subindices, raices) y lo dibuja como se veria en un texto matematico: la
fraccion con numerador sobre denominador y su linea divisoria, los exponentes
elevados y en cuerpo menor, los subindices bajos, etc.

    cv = mathtext.render(parent, marcado, color="#333", size=12)
    text_widget.window_create("end", window=cv)

El algoritmo hace dos pasadas: `_layout` mide cada nodo (ancho, ascenso sobre
la linea base y descenso bajo ella) y devuelve una funcion `draw` que lo pinta
respecto de una linea base dada; `render` crea el Canvas del tamano justo y
dibuja todo con la linea base ya posicionada.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from ingrohydra.reporte.mathmarkup import parse


# Fuente serif con estilo matematico (presente en Windows). Italica como en la
# notacion matematica clasica.
FAMILY = "Cambria"

_font_cache: dict = {}


def _font(size: float, bold: bool = False) -> tkfont.Font:
    size = max(int(round(size)), 6)
    key = (size, bold)
    f = _font_cache.get(key)
    if f is None:
        f = tkfont.Font(family=FAMILY, size=size, slant="italic",
                        weight="bold" if bold else "normal")
        _font_cache[key] = f
    return f


def _layout(node, size, bold, color):
    """Mide un nodo y devuelve (ancho, ascenso, descenso, draw).

    `draw(cv, x, base_y)` lo dibuja con su borde izquierdo en `x` y su linea
    base en la coordenada `base_y` del canvas (eje Y hacia abajo).
    """
    kind = node[0]

    if kind == "text":
        f = _font(size, bold)
        t = node[1]
        w = f.measure(t)
        asc = f.metrics("ascent")
        desc = f.metrics("descent")

        def draw(cv, x, y, _f=f, _t=t):
            cv.create_text(x, y - _asc(_f), text=_t, font=_f, fill=color,
                           anchor="nw")
        return w, asc, desc, draw

    if kind == "row":
        hijos = [_layout(c, size, bold, color) for c in node[1]]
        w = sum(c[0] for c in hijos)
        asc = max((c[1] for c in hijos), default=0)
        desc = max((c[2] for c in hijos), default=0)

        def draw(cv, x, y, _h=hijos):
            cx = x
            for cw, _ca, _cd, cdraw in _h:
                cdraw(cv, cx, y)
                cx += cw
        return w, asc, desc, draw

    if kind == "sup":
        base = _layout(node[1], size, bold, color)
        exp = _layout(node[2], size * 0.72, bold, color)
        subir = base[1] * 0.5
        w = base[0] + exp[0]
        asc = max(base[1], subir + exp[1])
        desc = base[2]

        def draw(cv, x, y, _b=base, _e=exp, _s=subir):
            _b[3](cv, x, y)
            _e[3](cv, x + _b[0], y - _s)
        return w, asc, desc, draw

    if kind == "sub":
        base = _layout(node[1], size, bold, color)
        sb = _layout(node[2], size * 0.72, bold, color)
        bajar = base[2] * 0.3 + size * 0.28
        w = base[0] + sb[0]
        asc = base[1]
        desc = max(base[2], bajar + sb[2])

        def draw(cv, x, y, _b=base, _s=sb, _d=bajar):
            _b[3](cv, x, y)
            _s[3](cv, x + _b[0], y + _d)
        return w, asc, desc, draw

    if kind == "frac":
        num = _layout(node[1], size * 0.98, bold, color)
        den = _layout(node[2], size * 0.98, bold, color)
        pad = max(size * 0.20, 2.0)
        gap = max(size * 0.16, 2.0)
        axis = size * 0.34
        inner = max(num[0], den[0])
        w = inner + 2 * pad
        num_base = axis + gap + num[2]
        den_base = axis - gap - den[1]
        asc = num_base + num[1]
        desc = den[2] - den_base

        def draw(cv, x, y, _n=num, _d=den, _i=inner, _p=pad, _a=axis,
                 _nb=num_base, _db=den_base, _w=w):
            nx = x + _p + (_i - _n[0]) / 2
            dx = x + _p + (_i - _d[0]) / 2
            _n[3](cv, nx, y - _nb)
            _d[3](cv, dx, y - _db)
            cv.create_line(x + _p * 0.4, y - _a, x + _w - _p * 0.4, y - _a,
                           fill=color)
        return w, asc, desc, draw

    if kind == "sqrt":
        inner = _layout(node[1], size, bold, color)
        rw = size * 0.6
        toppad = max(size * 0.16, 2.0)
        w = rw + inner[0] + 2
        asc = inner[1] + toppad
        desc = inner[2]

        def draw(cv, x, y, _in=inner, _rw=rw, _w=w, _asc=asc):
            top = y - _asc
            cv.create_line(x, y - _in[1] * 0.45,
                           x + _rw * 0.4, y + _in[2],
                           x + _rw * 0.72, top,
                           x + _w, top, fill=color)
            _in[3](cv, x + _rw, y)
        return w, asc, desc, draw

    return 0, 0, 0, (lambda cv, x, y: None)


def _asc(font: tkfont.Font) -> int:
    return font.metrics("ascent")


def render(parent, marcado: str, color: str = "#26323d", size: float = 12,
           bold: bool = False, bg: str = "#fbfcfe", pad: int = 4) -> tk.Canvas:
    """Crea un Canvas del tamano justo con la formula ya dibujada."""
    nodo = ("row", parse(marcado))
    w, asc, desc, draw = _layout(nodo, size, bold, color)
    ancho = int(round(w + 2 * pad + 2))
    alto = int(round(asc + desc + 2 * pad))
    cv = tk.Canvas(parent, width=ancho, height=alto, bg=bg,
                   highlightthickness=0, bd=0)
    draw(cv, pad, pad + asc)
    return cv
