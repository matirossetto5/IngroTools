"""Esquemas del sistema pluvial en SVG (sin Qt), para la versión web.

Es la misma geometría, la misma paleta y los mismos rótulos que `ui/widgets/diagrama.py` (QPainter, escritorio):
cada función de acá es la traducción de un `_dibujar` de allá sobre un lienzo SVG que imita sus primitivos
(`_linea`, `_poligono`, `_texto`, `_cota_h`, `_cota_v`…). Si cambia un dibujo del escritorio, cambiarlo también acá.

    svg_canal(tipo, params, verifica)            sección transversal del canal, a escala
    svg_captacion(area, I, n, q_total, q_tramo, verifica, subtitulo)   techo -> canaleta
    svg_conductales(resultados, datos)           perfil longitudinal de la red enterrada
    svg_bajantes(resultados, factor_llenado)     bajadas con su película anular (Wyly-Eaton)
    svg_presion(resultado, cumple)               líneas de energía y piezométrica

Solo usa la biblioteca estándar (el núcleo de Ingrohydra no tiene dependencias externas).
"""

from __future__ import annotations

import math
from html import escape

from ..procedimientos import canales
from .memoria import texto_eficiencia

# ---- Paleta (idéntica a ui/widgets/diagrama.py) ------------------------------------------------------------------
COLOR_FONDO = "#ffffff"
COLOR_PARED = "#3a4149"
COLOR_AGUA = "#cbe6fb"
COLOR_AGUA_BORDE = "#4a90d9"
COLOR_COTA = "#b04a2f"
COLOR_TEXTO = "#222222"
COLOR_AUX = "#9aa3ab"
COLOR_TECHO = "#e7ddd0"
COLOR_LLUVIA = "#6fa8dc"
COLOR_SUELO = "#ece1c6"
COLOR_SUELO_BORDE = "#9c8b6b"
COLOR_REGISTRO = "#7a848d"
COLOR_ALERTA = "#c0392b"
COLOR_ALERTA_AGUA = "#f4ccc5"
COLOR_OK = "#2e7d32"

_PARED = 3
_FUENTE = "Segoe UI, Arial, sans-serif"
_MONO = "Consolas, 'DejaVu Sans Mono', monospace"
_PX_POR_PT = 96 / 72  # Qt mide la fuente en puntos


def _colores(verifica):
    if verifica is False:
        return COLOR_ALERTA, COLOR_ALERTA_AGUA, COLOR_ALERTA
    return COLOR_PARED, COLOR_AGUA, COLOR_AGUA_BORDE


def _f(v: float) -> str:
    return f"{v:.1f}"


class _Lienzo:
    """Primitivos de dibujo con la misma firma que `_DiagramaBase` (QPainter), acumulando SVG."""

    def __init__(self, w: int, h: int, titulo: str = "") -> None:
        self.w, self.h, self.titulo = w, h, titulo
        self.partes: list[str] = []

    def svg(self) -> str:
        t = f"<title>{escape(self.titulo)}</title>" if self.titulo else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="100%" '
                f'preserveAspectRatio="xMidYMid meet" font-family="{_FUENTE}" role="img">{t}'
                f'<rect width="{self.w}" height="{self.h}" fill="{COLOR_FONDO}"/>{"".join(self.partes)}</svg>')

    # ---- primitivos --------------------------------------------------------------------------------------------
    def linea(self, x1, y1, x2, y2, color, width=1, dash=None, arrow=None) -> None:
        extra = f' stroke-dasharray="{dash[0]} {dash[1]}"' if dash else ""
        self.partes.append(f'<line x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" y2="{_f(y2)}" stroke="{color}" '
                           f'stroke-width="{width}" stroke-linecap="round"{extra}/>')
        if arrow in ("last", "both"):
            self.punta_flecha(x1, y1, x2, y2, color)
        if arrow == "both":
            self.punta_flecha(x2, y2, x1, y1, color)

    def punta_flecha(self, x_desde, y_desde, x_hasta, y_hasta, color) -> None:
        ang = math.atan2(y_hasta - y_desde, x_hasta - x_desde)
        largo, abre = 7, math.radians(22)
        p1 = (x_hasta - largo * math.cos(ang - abre), y_hasta - largo * math.sin(ang - abre))
        p2 = (x_hasta - largo * math.cos(ang + abre), y_hasta - largo * math.sin(ang + abre))
        self.poligono([x_hasta, y_hasta, *p1, *p2], color)

    def poligono(self, pts, fill, stroke=None, width=1) -> None:
        coords = " ".join(f"{_f(pts[i])},{_f(pts[i + 1])}" for i in range(0, len(pts), 2))
        borde = f' stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"' if stroke else ""
        self.partes.append(f'<polygon points="{coords}" fill="{fill}"{borde}/>')

    def polilinea(self, pts, color, width=1) -> None:
        coords = " ".join(f"{_f(pts[i])},{_f(pts[i + 1])}" for i in range(0, len(pts), 2))
        self.partes.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="{width}" '
                           f'stroke-linecap="round" stroke-linejoin="round"/>')

    def rect(self, x, y, w, h, fill, stroke, width=1) -> None:
        self.partes.append(f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(w)}" height="{_f(h)}" fill="{fill}" '
                           f'stroke="{stroke}" stroke-width="{width}"/>')

    def circulo(self, cx, cy, r, fill="none", stroke=None, width=1, dash=False) -> None:
        borde = f' stroke="{stroke}" stroke-width="{width}"' if stroke else ""
        guiones = ' stroke-dasharray="4 3"' if dash else ""
        self.partes.append(f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}" fill="{fill}"{borde}{guiones}/>')

    def anillo(self, cx, cy, r_ext, r_int, fill) -> None:
        def circ(r):
            return (f"M{_f(cx - r)},{_f(cy)} a{_f(r)},{_f(r)} 0 1,0 {_f(2 * r)},0 "
                    f"a{_f(r)},{_f(r)} 0 1,0 {_f(-2 * r)},0 z")
        self.partes.append(f'<path d="{circ(r_ext)} {circ(r_int)}" fill="{fill}" fill-rule="evenodd"/>')

    def texto(self, x, y, texto, color=COLOR_TEXTO, size=9, bold=False, italic=False, anchor="center", angle=0,
              family=None) -> None:
        ancla = {"w": "start", "e": "end"}.get(anchor, "middle")
        attrs = [f'x="{_f(x)}"', f'y="{_f(y)}"', f'fill="{color}"', f'font-size="{size * _PX_POR_PT:.1f}"',
                 f'text-anchor="{ancla}"', 'dominant-baseline="central"', 'style="white-space:pre"']
        if bold:
            attrs.append('font-weight="700"')
        if italic:
            attrs.append('font-style="italic"')
        if family:
            attrs.append(f'font-family="{family}"')
        if angle:
            attrs.append(f'transform="rotate({-angle} {_f(x)} {_f(y)})"')
        self.partes.append(f"<text {' '.join(attrs)}>{escape(texto)}</text>")

    def cota_h(self, x1, x2, py, texto, color=COLOR_COTA) -> None:
        self.linea(x1, py, x2, py, color, arrow="both")
        self.linea(x1, py - 5, x1, py + 5, color)
        self.linea(x2, py - 5, x2, py + 5, color)
        self.texto((x1 + x2) / 2, py + 12, texto, COLOR_TEXTO)

    def cota_v(self, px, y1, y2, texto, lado="der") -> None:
        self.linea(px, y1, px, y2, COLOR_COTA, arrow="both")
        self.linea(px - 5, y1, px + 5, y1, COLOR_COTA)
        self.linea(px - 5, y2, px + 5, y2, COLOR_COTA)
        dx = 11 if lado == "der" else -11
        # Qt rota 90° con el texto anclado a un costado: en SVG se centra sobre la cota, ya rotado.
        self.texto(px + dx, (y1 + y2) / 2, texto, COLOR_TEXTO, angle=90)

    def nivel_agua(self, x1, x2, py, color) -> None:
        self.linea(x1, py, x2, py, color, width=2)
        self.texto((x1 + x2) / 2, py - 9, "N.A.", color, size=8, italic=True)

    def titulo_(self, texto) -> None:
        self.texto(self.w / 2, 16, texto, COLOR_PARED, size=11, bold=True)

    def banner(self, verifica) -> None:
        if verifica is None:
            return
        self.texto(self.w - 12, 14, "VERIFICA" if verifica else "NO VERIFICA",
                   COLOR_OK if verifica else COLOR_ALERTA, size=10, bold=True, anchor="e")


# ======================================================================================================== canal
def svg_canal(tipo: str, prm: dict, verifica=None, w: int = 820, h: int = 330) -> str:
    """Sección del canal ("Canal rectangular" / "Canal trapezoidal" / "Canal circular"), a escala."""
    c = _Lienzo(w, h, "Sección del canal")
    cp, ca, cab = _colores(verifica)
    {"Canal rectangular": _rectangular, "Canal trapezoidal": _trapezoidal, "Canal circular": _circular}[tipo](
        c, prm, cp, ca, cab)
    c.banner(verifica)
    return c.svg()


def _transformacion(w, h, xmin, xmax, zmin, zmax):
    padx, padz = 84, 52
    dx = max(xmax - xmin, 1e-6)
    dz = max(zmax - zmin, 1e-6)
    escala = min((w - 2 * padx) / dx, (h - 2 * padz) / dz)
    offx = (w - dx * escala) / 2
    offz = (h - dz * escala) / 2
    return (lambda x: offx + (x - xmin) * escala), (lambda z: h - offz - (z - zmin) * escala), escala


def _rectangular(c: _Lienzo, prm, cp, ca, cab) -> None:
    w, h = c.w, c.h
    b = float(prm["base"])
    y = float(prm["tirante"])
    rev = float(prm.get("revancha", 0.03))
    Hi = float(prm.get("altura_izq", y + rev))
    Hd = float(prm.get("altura_der", y + rev))
    pei = float(prm.get("pestana_izq", 0.0))
    ped = float(prm.get("pestana_der", 0.0))
    fx, fz, _ = _transformacion(w, h, -pei, b + ped, 0, max(Hi, Hd, y))

    c.poligono([fx(0), fz(0), fx(b), fz(0), fx(b), fz(y), fx(0), fz(y)], ca)
    c.nivel_agua(fx(0), fx(b), fz(y), cab)
    c.polilinea([fx(0), fz(Hi), fx(0), fz(0), fx(b), fz(0), fx(b), fz(Hd)], cp, _PARED)
    if pei > 0:
        c.linea(fx(0), fz(Hi), fx(-pei), fz(Hi), cp, _PARED)
        c.texto(fx(-pei / 2), fz(Hi) - 8, f"{pei:.02f}", COLOR_TEXTO, size=7)
    if ped > 0:
        c.linea(fx(b), fz(Hd), fx(b + ped), fz(Hd), cp, _PARED)
        c.texto(fx(b + ped / 2), fz(Hd) - 8, f"{ped:.02f}", COLOR_TEXTO, size=7)

    c.cota_h(fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
    c.cota_v(fx(b) + 18, fz(0), fz(y), f"y = {y:.3f} m")
    c.cota_v(fx(b) + 44, fz(0), fz(Hd), f"Hd = {Hd:.3f} m")
    c.cota_v(fx(0) - 18, fz(0), fz(Hi), f"Hi = {Hi:.3f} m", lado="izq")

    D = pei + Hi + b + Hd + ped
    ok, ideal, piezas = canales.aprovecha_chapa(D)
    if ok:
        txt, col = f"Desarrollo de chapa D = {D:.3f} m   ({piezas} pieza(s) por chapa de 1.22 m)", COLOR_COTA
    else:
        txt = f"Desarrollo D = {D:.3f} m   NO modula 1.22 m   -> sugerido {ideal:.3f} m ({piezas} piezas)"
        col = COLOR_ALERTA
    c.texto(w / 2, h - 12, txt, col, size=9, bold=True)
    c.titulo_("Sección rectangular")


def _trapezoidal(c: _Lienzo, prm, cp, ca, cab) -> None:
    b, y, Z = float(prm["base"]), float(prm["tirante"]), float(prm["talud"])
    H = float(prm.get("altura", y + float(prm.get("revancha", 0.03))))
    xL_top, xR_top = -Z * H, b + Z * H
    T = b + 2 * Z * H
    fx, fz, _ = _transformacion(c.w, c.h, min(xL_top, 0), max(xR_top, b), 0, H)

    c.poligono([fx(0), fz(0), fx(b), fz(0), fx(b + Z * y), fz(y), fx(-Z * y), fz(y)], ca)
    c.nivel_agua(fx(-Z * y), fx(b + Z * y), fz(y), cab)
    c.polilinea([fx(xL_top), fz(H), fx(0), fz(0), fx(b), fz(0), fx(xR_top), fz(H)], cp, _PARED)
    c.linea(fx(xL_top), fz(H), fx(xR_top), fz(H), COLOR_AUX, dash=(3, 3))

    c.cota_h(fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
    c.cota_h(fx(xL_top), fx(xR_top), fz(H) - 20, f"T = {T:.2f} m", color=COLOR_AUX)
    c.cota_v(fx(xR_top) + 24, fz(0), fz(y), f"y = {y:.3f} m")
    c.texto((fx(b) + fx(xR_top)) / 2 + 4, (fz(0) + fz(H)) / 2, f"Z={Z:.2f}", COLOR_TEXTO, size=8, anchor="w")
    c.titulo_("Sección trapezoidal")


def _circular(c: _Lienzo, prm, cp, ca, cab) -> None:
    D, g = float(prm["diametro"]), float(prm["grado"])
    r = D / 2
    y = g * D
    fx, fz, esc = _transformacion(c.w, c.h, -r, r, 0, D)
    cx, cy = fx(0), fz(r)
    rp = r * esc
    surf = fz(y)

    pts = []
    for i in range(0, 361, 4):
        a = math.radians(i)
        px, py = cx + rp * math.cos(a), cy + rp * math.sin(a)
        if py >= surf:
            pts.extend((px, py))
    if len(pts) >= 6:
        c.poligono(pts, ca)
    c.circulo(cx, cy, rp, stroke=cp, width=_PARED)
    d = surf - cy
    if abs(d) < rp:
        half = math.sqrt(rp * rp - d * d)
        c.linea(cx - half, surf, cx + half, surf, cab, width=2)

    c.linea(cx - rp, cy, cx + rp, cy, COLOR_COTA, arrow="both")
    c.texto(cx, cy - 10, f"D = {D:.2f} m", COLOR_TEXTO, size=9, bold=True)
    c.cota_v(cx + rp + 26, fz(0), fz(y), f"y = {y:.3f} m")
    theta = 2 * math.degrees(math.acos(max(-1, min(1, 1 - 2 * g))))
    c.texto(cx, cy + rp + 22, f"llenado y/D = {g:.2f}   (theta = {theta:.0f}°)", COLOR_TEXTO, size=9)
    c.titulo_("Sección circular")


# ==================================================================================================== captación
def svg_captacion(area, intensidad, n_tramos, q_total_ls, q_tramo_ls, verifica=None, subtitulo=None,
                  w: int = 900, h: int = 300) -> str:
    """Esquema (no a escala) de dónde proviene el caudal a evacuar."""
    c = _Lienzo(w, h, "Captación: techo → canaleta")
    cp, ca, cab = _colores(verifica)
    N = max(int(n_tramos), 1)
    c.texto(w / 2, 14, "Captación:  techo  ->  canaleta", COLOR_PARED, size=11, bold=True)
    off = 0
    if subtitulo:
        c.texto(w / 2, 30, subtitulo, COLOR_TEXTO, size=8)
        off = 16

    mx = 46
    left, right = mx, w - mx
    skew = min(26, (right - left) * 0.12)
    rain_top = 26 + off
    rf_y0 = 62 + off
    rf_y1 = rf_y0 + max(46, (h - rf_y0 - 90) * 0.6)
    gut_y0 = rf_y1 + 8
    gut_y1 = gut_y0 + 12

    pasos = max(6, N * 2)
    for i in range(pasos):
        x = left + 10 + (right - left - 20) * i / (pasos - 1)
        c.linea(x, rain_top + 8, x, rf_y0 - 6, COLOR_LLUVIA, arrow="last")
    c.texto(left, rain_top - 2, f"lluvia I = {intensidad:.0f} mm/h", COLOR_LLUVIA, size=9, bold=True, anchor="w")

    A, B, C, Dp = (left + skew, rf_y0), (right, rf_y0), (right - skew, rf_y1), (left, rf_y1)
    c.poligono([*A, *B, *C, *Dp], COLOR_TECHO, stroke=cp, width=2)
    c.texto((left + right) / 2, (rf_y0 + rf_y1) / 2 - 6, "Techo", COLOR_TEXTO, size=9, bold=True)
    c.texto((left + right) / 2, (rf_y0 + rf_y1) / 2 + 12, f"Área de influencia A = {area:.1f} m²", COLOR_TEXTO, size=9)

    def top_x(f):
        return (left + skew) + f * (right - (left + skew))

    def bot_x(f):
        return left + f * ((right - skew) - left)

    for k in range(1, N):
        c.linea(top_x(k / N), rf_y0, bot_x(k / N), rf_y1, COLOR_AUX, dash=(3, 3))
    for k in range(N):
        fc = (k + 0.5) / N
        xb = bot_x(fc)
        c.linea(xb, rf_y1 - 14, xb, gut_y0, cab, width=2, arrow="last")
        if N <= 12:
            c.texto(top_x(fc), rf_y0 + 12, f"{k + 1}", COLOR_TEXTO, size=8)

    c.rect(left, gut_y0, (right - skew) - left, gut_y1 - gut_y0, ca, cp, 2)
    for k in range(1, N):
        xk = left + (right - skew - left) * k / N
        c.linea(xk, gut_y0, xk, gut_y1, cp)
    c.texto(right - skew + 6, (gut_y0 + gut_y1) / 2, "canaleta", COLOR_TEXTO, size=8, italic=True, anchor="w")

    base_y = gut_y1 + 22
    c.texto(left, base_y, f"N tramos = {N}      Q total = {q_total_ls:.1f} l/s", COLOR_TEXTO, size=10, anchor="w",
            family=_MONO)
    col_tr = COLOR_ALERTA if verifica is False else COLOR_TEXTO
    c.texto(left, base_y + 18, f"Caudal a evacuar por tramo = {q_tramo_ls:.2f} l/s", col_tr, size=10, anchor="w",
            family=_MONO)
    if verifica is not None:
        c.texto(right, base_y + 9, "El canal VERIFICA" if verifica else "El canal NO VERIFICA",
                COLOR_OK if verifica else COLOR_ALERTA, size=10, bold=True, anchor="e")
    return c.svg()


# ================================================================================================== conductales
def svg_conductales(res, datos: dict | None = None, w: int = 1000, h: int = 380) -> str:
    """Perfil longitudinal de la red pluvial enterrada (terreno, caños, registros, cotas y tapadas)."""
    c = _Lienzo(w, h, "Perfil longitudinal de la red")
    res = list(res)
    xs = [0.0]
    for r in res:
        xs.append(xs[-1] + r.longitud)
    total = xs[-1] or 1.0
    cp = [r.cota_inicial + r.desnivel for r in res]
    terr = cp + [cp[-1]]
    inv = [res[0].cota_inicial] + [r.cota_final for r in res]
    diam = [r.diametro_mm / 1000.0 for r in res]
    claves = [inv[i] + diam[i] for i in range(len(res))]
    zmax = max(max(terr), max(claves))
    zmin = min(min(inv), min(terr))
    span = max(zmax - zmin, 1e-3)
    zlo, zhi = zmin - 0.08 * span, zmax + 0.12 * span
    padL, padR, padT, padB = 58, 92, 46, 58

    def fx(x):
        return padL + x / total * (w - padL - padR)

    def fz(z):
        return (h - padB) - (z - zlo) / (zhi - zlo) * (h - padT - padB)

    top = []
    for i, x in enumerate(xs):
        top.extend((fx(x), fz(terr[i])))
    c.poligono(top + [fx(xs[-1]), h - padB, fx(0.0), h - padB], COLOR_SUELO)
    c.polilinea(top, COLOR_SUELO_BORDE, 2)
    c.texto(fx(0.0) + 4, fz(terr[0]) - 10, f"Terreno  Cp = {terr[0]:.2f} m", COLOR_SUELO_BORDE, size=8, bold=True,
            anchor="w")

    algun_nok = False
    for i, r in enumerate(res):
        x0, x1 = xs[i], xs[i + 1]
        ci, cf, d = inv[i], inv[i + 1], diam[i]
        pared, agua, borde = _colores(r.verifica)
        algun_nok |= r.verifica is False
        c.poligono([fx(x0), fz(ci), fx(x1), fz(cf), fx(x1), fz(cf + d), fx(x0), fz(ci + d)], agua)
        c.linea(fx(x0), fz(ci), fx(x1), fz(cf), pared, width=3)
        c.linea(fx(x0), fz(ci + d), fx(x1), fz(cf + d), borde, dash=(4, 3))
        xm = (x0 + x1) / 2
        zm = (ci + cf) / 2 + d + 0.02 * span
        c.texto(fx(xm), fz(zm) - 2, f"Ø{r.diametro_mm:.0f}", COLOR_TEXTO, size=8, bold=True)
        c.texto(fx(xm), fz(zm) + 12, f"Ef={texto_eficiencia(r.eficiencia)}", COLOR_OK if r.verifica else COLOR_ALERTA,
                size=8)
        c.texto(fx(xm), h - padB + 22, r.nombre, COLOR_AUX, size=8)

    for i, x in enumerate(xs):
        px = fx(x)
        c.linea(px, fz(terr[i]), px, fz(inv[i]), COLOR_REGISTRO)
        c.rect(px - 4, fz(terr[i]) - 4, 8, 6, "#ffffff", COLOR_REGISTRO)
        c.texto(px, fz(inv[i]) + 12, f"{inv[i]:.2f}", COLOR_COTA, size=7)
        if i < len(res):
            tap = res[i].tapada
            crown = inv[i] + diam[i]
            col_t = COLOR_ALERTA if tap < 0 else COLOR_COTA
            c.linea(px + 10, fz(terr[i]), px + 10, fz(crown), col_t, arrow="both")
            c.texto(px + 14, (fz(terr[i]) + fz(crown)) / 2, f"t={tap:.2f}", col_t, size=7, anchor="w")

    c.linea(fx(0.0), h - padB, fx(total), h - padB, COLOR_AUX)
    c.texto(fx(total) + 6, h - padB, f"L={total:.1f} m", COLOR_AUX, size=8, anchor="w")
    c.texto(w / 2, 16, "Perfil longitudinal de la red", COLOR_PARED, size=11, bold=True)
    d = datos or {}
    pie = []
    if "I" in d:
        pie.append(f"I = {d['I']:.0f} mm/h")
    if "S" in d:
        pie.append(f"pendiente = {d['S'] * 100:.2f} %")
    if "n" in d:
        pie.append(f"n = {d['n']:.3f}")
    if d.get("cantidad", 1) > 1:
        pie.append(f"{d['cantidad']} caños en paralelo")
    if pie:
        c.texto(w / 2, 32, "     ".join(pie), COLOR_TEXTO, size=9, family=_MONO)
    c.texto(w - 12, 14, "Toda la red VERIFICA" if not algun_nok else "Hay tramos que NO verifican",
            COLOR_OK if not algun_nok else COLOR_ALERTA, size=10, bold=True, anchor="e")
    return c.svg()


# ===================================================================================================== bajantes
MAX_BAJADAS = 8


def svg_bajantes(res, factor_llenado: float, w: int = 900, h: int = 340) -> str:
    """Sección de la bajante crítica con la película anular (r_i = r·sqrt(1 − f)) y una bajada por tramo."""
    c = _Lienzo(w, h, "Bajantes pluviales (flujo anular)")
    res = list(res)
    f = float(factor_llenado)
    c.texto(w / 2, 16, "Bajantes pluviales (flujo anular)", COLOR_PARED, size=11, bold=True)
    todas_ok = all(r.verifica for r in res)
    c.texto(w - 12, 14, "Todas VERIFICAN" if todas_ok else "Hay bajadas que NO verifican",
            COLOR_OK if todas_ok else COLOR_ALERTA, size=10, bold=True, anchor="e")

    critica = min(res, key=lambda r: r.eficiencia)
    ancho_sec = min(220.0, w * 0.34)
    cx, cy = ancho_sec / 2 + 10, h / 2 + 4
    rp = max(min(ancho_sec / 2 - 26, (h - 110) / 2), 18)
    pared, agua, borde = _colores(critica.verifica)
    ri = rp * math.sqrt(max(0.0, 1.0 - min(f, 1.0)))
    c.anillo(cx, cy, rp, ri, agua)
    c.circulo(cx, cy, ri, stroke=borde, width=1, dash=True)
    c.circulo(cx, cy, rp, stroke=pared, width=_PARED)
    c.texto(cx, cy, "aire", COLOR_AUX, size=8, italic=True)
    c.linea(cx - rp, cy + rp + 14, cx + rp, cy + rp + 14, COLOR_COTA, arrow="both")
    c.texto(cx, cy + rp + 26, f"Ø int. {critica.diametro_mm:.1f} mm", COLOR_TEXTO, size=9, bold=True)
    c.texto(cx, cy - rp - 28, f"Sección crítica: {critica.tramo}", COLOR_PARED, size=9, bold=True)
    c.texto(cx, cy - rp - 14, f"película anular f = {f:.2f}", borde, size=8)

    visibles = res[:MAX_BAJADAS]
    x0, x1 = ancho_sec + 30, w - 20
    y_top, y_bot = 58, h - 64
    c.rect(x0, y_top - 14, x1 - x0, 10, COLOR_TECHO, COLOR_PARED)
    c.texto(x0 + 4, y_top - 24, "canaleta", COLOR_TEXTO, size=8, italic=True, anchor="w")
    d_max = max(r.diametro_mm for r in visibles) or 1.0
    paso = (x1 - x0) / len(visibles)
    for i, r in enumerate(visibles):
        pared, agua, borde = _colores(r.verifica)
        xc = x0 + paso * (i + 0.5)
        ancho = max(10.0, min(paso * 0.42, 44.0) * r.diametro_mm / d_max)
        pel = max(2.0, ancho / 2 * (1 - math.sqrt(max(0.0, 1 - min(f, 1.0)))))
        c.poligono([xc - ancho / 2, y_top, xc - ancho / 2 + pel, y_top, xc - ancho / 2 + pel, y_bot,
                    xc - ancho / 2, y_bot], agua)
        c.poligono([xc + ancho / 2 - pel, y_top, xc + ancho / 2, y_top, xc + ancho / 2, y_bot,
                    xc + ancho / 2 - pel, y_bot], agua)
        c.linea(xc - ancho / 2, y_top - 4, xc - ancho / 2, y_bot, pared, width=2)
        c.linea(xc + ancho / 2, y_top - 4, xc + ancho / 2, y_bot, pared, width=2)
        c.linea(xc, y_top + 6, xc, y_top + 30, COLOR_LLUVIA, arrow="last")
        aporte = r.detalle.get("aporte_ls", r.aporte_m3s * 1000.0)
        c.texto(xc + ancho / 2 + 4, y_top + 20, f"{aporte:.2f} l/s", COLOR_LLUVIA, size=8, anchor="w")
        c.texto(xc, y_bot + 12, r.tramo, COLOR_TEXTO, size=8, bold=True)
        c.texto(xc, y_bot + 26, f"Ø{r.nominal or '—'}", COLOR_TEXTO, size=8)
        c.texto(xc, y_bot + 40, f"Ef={texto_eficiencia(r.eficiencia)}", COLOR_OK if r.verifica else COLOR_ALERTA,
                size=8)
    if len(res) > len(visibles):
        c.texto(x1, h - 10, f"(+{len(res) - len(visibles)} bajadas más en la tabla)", COLOR_AUX, size=8, anchor="e")
    return c.svg()


# ====================================================================================================== presión
def svg_presion(r, cumple=None, w: int = 900, h: int = 320) -> str:
    """Tramo a presión (no a escala): línea de energía (cae hm en accesorios y hf a lo largo) y piezométrica."""
    c = _Lienzo(w, h, "Conducción a presión — líneas de energía")
    g = 9.81
    cv = r.velocidad ** 2 / (2 * g)
    c.titulo_("Conducción a presión — líneas de energía")
    if cumple is not None:
        c.texto(w - 12, 14, "CUMPLE" if cumple else "NO CUMPLE", COLOR_OK if cumple else COLOR_ALERTA, size=10,
                bold=True, anchor="e")

    padL, padR = 70, 160
    xa, xb = padL, w - padR
    y_tubo = h - 74
    y_ref = 50
    total = max(r.perdida_total + cv, 1e-9)
    escala = (y_tubo - 30 - y_ref) / total

    def yz(caida: float) -> float:
        return y_ref + caida * escala

    pared, agua, borde = _colores(cumple)
    alto_tubo = 18
    c.poligono([xa, y_tubo - alto_tubo / 2, xb, y_tubo - alto_tubo / 2, xb, y_tubo + alto_tubo / 2,
                xa, y_tubo + alto_tubo / 2], agua)
    c.linea(xa, y_tubo - alto_tubo / 2, xb, y_tubo - alto_tubo / 2, pared, width=2)
    c.linea(xa, y_tubo + alto_tubo / 2, xb, y_tubo + alto_tubo / 2, pared, width=2)
    for xf in (0.3, 0.55, 0.8):
        x = xa + (xb - xa) * xf
        c.linea(x - 14, y_tubo, x + 10, y_tubo, borde, width=2, arrow="last")
    c.cota_h(xa, xb, y_tubo + alto_tubo / 2 + 14, f"L = {r.longitud:.1f} m")
    c.texto(xa - 8, y_tubo, f"Ø {r.diametro * 1000:g}", COLOR_TEXTO, size=9, bold=True, anchor="e")

    x_acc = xa + min(24.0, (xb - xa) * 0.08)
    e0, e1, e2 = yz(0.0), yz(r.perdida_localizada), yz(r.perdida_total)
    c.linea(xa, e0, x_acc, e0, COLOR_COTA, width=2)
    c.linea(x_acc, e0, x_acc, e1, COLOR_COTA, width=2, dash=(3, 2))
    c.linea(x_acc, e1, xb, e2, COLOR_COTA, width=2)
    c.texto(xb + 6, e2, "L. energía", COLOR_COTA, size=8, bold=True, anchor="w")
    dv = cv * escala
    c.linea(xa, e0 + dv, x_acc, e0 + dv, COLOR_AGUA_BORDE, width=2, dash=(6, 3))
    c.linea(x_acc, e1 + dv, xb, e2 + dv, COLOR_AGUA_BORDE, width=2, dash=(6, 3))
    c.texto(xb + 6, e2 + dv + (12 if dv < 14 else 0), "L. piezométrica", COLOR_AGUA_BORDE, size=8, bold=True,
            anchor="w")
    c.linea(xa, y_ref - 12, xb, y_ref - 12, COLOR_AUX, dash=(2, 4))
    c.texto(xa, y_ref - 20, "energía en el origen", COLOR_AUX, size=8, italic=True, anchor="w")

    if r.perdida_localizada > 0:
        c.texto(x_acc + 6, (e0 + e1) / 2, f"hm = {r.perdida_localizada:.2f} m", COLOR_TEXTO, size=8, anchor="w")
    c.texto((x_acc + xb) / 2, (e1 + e2) / 2 - 12, f"hf = {r.perdida_friccion:.2f} m  (J = {r.gradiente:.4f})",
            COLOR_TEXTO, size=8)
    c.cota_v(w - 22, e0, e2, f"H = {r.perdida_total:.2f} m", lado="izq")
    c.texto(w / 2, h - 24, f"Q = {r.caudal * 1000:.2f} l/s   V = {r.velocidad:.2f} m/s   V²/2g = {cv:.3f} m",
            COLOR_TEXTO, size=9, family=_MONO)
    c.texto(w / 2, h - 10, f"Re = {r.reynolds:,.0f}   f = {r.factor_friccion:.4f}", COLOR_TEXTO, size=9, family=_MONO)
    return c.svg()
