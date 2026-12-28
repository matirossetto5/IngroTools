"""Vista 3D de la instalación (axonometría en SVG, sin librerías): los paneles
sobre el techo o en filas sobre el suelo, la estructura, la flecha del norte y
el sol del mediodía del solsticio de invierno con las sombras que proyectan
las filas. Pensada para mostrarle al cliente cómo va a quedar."""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

from engine.diagrams.array_geometry import (
    FLUSH_ROW_GAP_M,
    PANEL_GAP_M,
    ArrayLayout,
    DrawingMount,
)
from engine.formatting import num

WIDTH, HEIGHT = 760, 440
PAD = 36
YAW_DEG = 28.0
ELEVATION_DEG = 32.0
RACK_FRONT_HEIGHT_M = 0.4
MAX_DETAILED_PANELS = 160
"""Con más paneles se omite la cuadrícula de celdas (el dibujo queda liviano)."""
STRIP_THRESHOLD = 400
"""Con más paneles, cada tramo de fila se dibuja como una tira continua."""
MAX_SEPARATORS = 3000
MAX_INVERTER_LABELS = 24

Point3 = tuple[float, float, float]  # (s a lo largo de la fila, q hacia el fondo, z arriba)


def _unit(deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return math.sin(rad), math.cos(rad)  # (este, norte)


def _to_array_frame(east: float, north: float, azimuth_deg: float) -> tuple[float, float]:
    """Vector horizontal del mundo al marco del arreglo, visto de frente."""
    fe, fn = _unit(azimuth_deg)  # hacia donde miran los paneles
    # A la derecha de quien mira el arreglo de frente (de espaldas a donde miran los paneles).
    right = (-math.cos(math.radians(azimuth_deg)), math.sin(math.radians(azimuth_deg)))
    s = east * right[0] + north * right[1]
    q = east * -fe + north * -fn
    return s, q


class _Camera:
    def __init__(self, yaw_deg: float = YAW_DEG):
        self.cy, self.sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
        self.ce, self.se = math.cos(math.radians(ELEVATION_DEG)), math.sin(math.radians(ELEVATION_DEG))
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0

    def raw(self, p: Point3) -> tuple[float, float]:
        s, q, z = p
        x1 = s * self.cy + q * self.sy
        depth = -s * self.sy + q * self.cy
        return x1, -(z * self.ce + depth * self.se)

    def depth(self, p: Point3) -> float:
        s, q, _ = p
        return -s * self.sy + q * self.cy

    def fit(self, points: list[Point3], top_reserved: float = 40.0) -> None:
        xs, ys = zip(*(self.raw(p) for p in points), strict=True)
        w, h = max(xs) - min(xs) or 1.0, max(ys) - min(ys) or 1.0
        self.scale = min((WIDTH - 2 * PAD) / w, (HEIGHT - 2 * PAD - top_reserved) / h)
        self.ox = PAD + (WIDTH - 2 * PAD - w * self.scale) / 2 - min(xs) * self.scale
        self.oy = PAD + top_reserved + (HEIGHT - 2 * PAD - top_reserved - h * self.scale) / 2 - min(ys) * self.scale

    def __call__(self, p: Point3) -> tuple[float, float]:
        x, y = self.raw(p)
        return self.ox + x * self.scale, self.oy + y * self.scale


def _poly(cam: _Camera, pts: list[Point3], fill: str, stroke: str = "none", width: float = 1.0, extra: str = "") -> str:
    coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in (cam(p) for p in pts))
    return f'<polygon points="{coords}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" {extra}/>'


def _line(cam: _Camera, a: Point3, b: Point3, stroke: str, width: float = 1.0, extra: str = "") -> str:
    (x1, y1), (x2, y2) = cam(a), cam(b)
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{width}" {extra}/>'


def _panel_corners(layout: ArrayLayout, row: int, col: int) -> list[Point3]:
    s0 = col * (layout.panel_along_row_m + PANEL_GAP_M)
    return _quad(layout, row, s0, s0 + layout.panel_along_row_m)


def _strips(layout: ArrayLayout) -> list[tuple[list[Point3], int]]:
    """Tramos continuos de paneles de cada fila de cada inversor: (esquinas, paneles)."""
    by_row: dict[tuple[int, int], list[int]] = {}
    for slot in layout.slots:
        by_row.setdefault((slot.row, slot.inverter_index), []).append(slot.col)
    pitch = layout.panel_along_row_m + PANEL_GAP_M
    out = []
    for (row, _), cols in by_row.items():
        cols.sort()
        start = prev = cols[0]
        for col in cols[1:] + [None]:
            if col is not None and col == prev + 1:
                prev = col
                continue
            out.append((_quad(layout, row, start * pitch, prev * pitch + layout.panel_along_row_m), prev - start + 1))
            if col is not None:
                start = prev = col
    return out


def _quad(layout: ArrayLayout, row: int, s0: float, s1: float) -> list[Point3]:
    beta = math.radians(layout.tilt_deg)
    if layout.mount == DrawingMount.FLUSH:
        t0 = row * (layout.panel_up_slope_m + FLUSH_ROW_GAP_M)
        base_q, base_z = t0 * math.cos(beta), t0 * math.sin(beta) + 0.06
    else:
        base_q, base_z = row * layout.row_pitch_m, RACK_FRONT_HEIGHT_M
    dq, dz = layout.panel_up_slope_m * math.cos(beta), layout.panel_up_slope_m * math.sin(beta)
    return [(s0, base_q, base_z), (s1, base_q, base_z), (s1, base_q + dq, base_z + dz), (s0, base_q + dq, base_z + dz)]


def _lerp(a: Point3, b: Point3, t: float) -> Point3:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t


def installation_3d_svg(
    layout: ArrayLayout, sun_azimuth_deg: float | None = None, title: str = "Vista 3D de la instalación",
    sun_elevation_deg: float | None = None, sun_label: str = "sol del 21 de junio al mediodía",
    yaw_deg: float = YAW_DEG,
) -> str:
    """`sun_azimuth_deg`/`sun_elevation_deg`: posición del sol para las sombras
    (por defecto, el mediodía del solsticio de invierno del hemisferio sur).
    `yaw_deg` gira la vista alrededor de la instalación."""
    cam = _Camera(yaw_deg)
    beta = math.radians(layout.tilt_deg)
    length = layout.row_length_m
    margin = 0.8
    sun_az = 0.0 if sun_azimuth_deg is None else sun_azimuth_deg
    sun_el = math.radians(layout.winter_noon_elevation_deg if sun_elevation_deg is None else sun_elevation_deg)
    se_, sn_ = _unit(sun_az)
    ss, sq = _to_array_frame(se_ * math.cos(sun_el), sn_ * math.cos(sun_el), layout.azimuth_deg)
    sz = math.sin(sun_el)

    strip_mode = layout.n_panels > STRIP_THRESHOLD
    if strip_mode:
        panels = [(count, corners) for corners, count in _strips(layout)]
    else:
        panels = [(1, _panel_corners(layout, slot.row, slot.col)) for slot in layout.slots]
    all_pts = [p for _, corners in panels for p in corners]

    parts: list[str] = [
        (
            "<defs>"
            '<linearGradient id="pv" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="#2d5f93"/><stop offset="0.55" stop-color="#1b3b63"/>'
            '<stop offset="1" stop-color="#14304f"/></linearGradient>'
            '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#e8f1fb"/><stop offset="1" stop-color="#f7fafc"/></linearGradient>'
            '<radialGradient id="sun"><stop offset="0" stop-color="#ffe58a"/><stop offset="1" stop-color="#f5b82e"/></radialGradient>'
            "</defs>"
        ),
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="url(#sky)"/>',
    ]

    if layout.mount == DrawingMount.FLUSH:
        top_t = layout.rows * (layout.panel_up_slope_m + FLUSH_ROW_GAP_M)
        t_lo, t_hi = -margin, top_t + margin
        r0 = (-margin, t_lo * math.cos(beta), t_lo * math.sin(beta))
        r1 = (length + margin, t_lo * math.cos(beta), t_lo * math.sin(beta))
        r2 = (length + margin, t_hi * math.cos(beta), t_hi * math.sin(beta))
        r3 = (-margin, t_hi * math.cos(beta), t_hi * math.sin(beta))
        wall_h = 2.6
        w0, w1 = (r0[0], r0[1], r0[2] - wall_h), (r1[0], r1[1], r1[2] - wall_h)
        ground_pts = [r0, r1, r2, r3, w0, w1]
        cam.fit(all_pts + ground_pts)
        parts.append(_poly(cam, [w0, w1, r1, r0], "#e9e1d6", "#b8ab98", 1))          # fachada
        parts.append(_poly(cam, [r0, r1, r2, r3], "#b5523b", "#7f3524", 1.2))       # techo
        for k in range(1, 14):  # líneas de tejas
            t = t_lo + (t_hi - t_lo) * k / 14
            a = (-margin, t * math.cos(beta), t * math.sin(beta))
            b = (length + margin, t * math.cos(beta), t * math.sin(beta))
            parts.append(_line(cam, a, b, "#9c432f", 0.6, 'opacity="0.6"'))
    else:
        depth = layout.total_depth_m
        g = [(-margin, -margin, 0.0), (length + margin, -margin, 0.0), (length + margin, depth + margin, 0.0),
             (-margin, depth + margin, 0.0)]
        cam.fit(all_pts + g)
        parts.append(_poly(cam, g, "#dfe6d6", "#b9c4ad", 1))
        # sombras sobre el suelo (proyección según el sol)
        if sz > 0.05:
            for _, corners in panels:
                shadow = [(x - ss * z / sz, y - sq * z / sz, 0.0) for x, y, z in corners]
                parts.append(_poly(cam, shadow, "#3b4a3a", extra='opacity="0.22"'))

    # norte
    ne, nn = _to_array_frame(0.0, 1.0, layout.azimuth_deg)
    base = (-margin * 0.5, -margin * 0.5, 0.0) if layout.mount == DrawingMount.RACKS else None
    detailed = layout.n_panels <= MAX_DETAILED_PANELS
    separators = strip_mode and layout.n_panels <= MAX_SEPARATORS
    sparse_legs = layout.n_panels > MAX_DETAILED_PANELS
    order = sorted(panels, key=lambda item: -max(cam.depth(p) for p in item[1]))
    for index, (count, corners) in enumerate(order):
        if layout.mount == DrawingMount.RACKS and (not sparse_legs or strip_mode or index % 3 == 0):
            low_a, low_b, high_b, high_a = corners
            n_legs = max(2, math.ceil(count / 3) + 1) if strip_mode else 2
            for k in range(n_legs):
                t = k / (n_legs - 1)
                low, high = _lerp(low_a, low_b, t), _lerp(high_a, high_b, t)
                parts.append(_line(cam, (high[0], high[1], 0.0), high, "#7d8793", 1.6 if not sparse_legs else 1.0))
                parts.append(_line(cam, (low[0], low[1], 0.0), low, "#7d8793", 1.6 if not sparse_legs else 1.0))
        parts.append(_poly(cam, corners, "url(#pv)", "#c9d3df", 1.2 if not strip_mode else 0.8))
        if separators and count > 1:
            p0, p1, p2, p3 = corners
            for k in range(1, count):
                parts.append(_line(cam, _lerp(p0, p1, k / count), _lerp(p3, p2, k / count), "#c9d3df", 0.5))
        if detailed:
            p0, p1, p2, p3 = corners
            for k in (1, 2):
                parts.append(_line(cam, _lerp(p0, p1, k / 3), _lerp(p3, p2, k / 3), "#5a86b5", 0.5, 'opacity="0.7"'))
            for k in range(1, 6):
                parts.append(_line(cam, _lerp(p0, p3, k / 6), _lerp(p1, p2, k / 6), "#5a86b5", 0.5, 'opacity="0.7"'))
            parts.append(_line(cam, _lerp(p3, p2, 0.1), _lerp(p3, p2, 0.45), "#ffffff", 1.2, 'opacity="0.35"'))

    # rótulo de cada inversor, al frente de su bloque
    if 1 < layout.n_inverters <= MAX_INVERTER_LABELS:
        pitch = layout.panel_along_row_m + PANEL_GAP_M
        for block in layout.blocks:
            front = _quad(layout, block.row0, block.col0 * pitch, (block.col0 + block.cols) * pitch - PANEL_GAP_M)
            lx, ly = cam(_lerp(front[0], front[1], 0.5))
            label = f"Inv. {block.number}"
            parts.append(f'<rect x="{lx - 20:.1f}" y="{ly + 4:.1f}" width="40" height="15" rx="4" fill="#1f2937" opacity="0.85"/>')
            parts.append(f'<text x="{lx:.1f}" y="{ly + 15:.1f}" font-size="10" font-weight="bold" text-anchor="middle" '
                         f'fill="#ffffff">{label}</text>')

    # flecha del norte (sobre el suelo o el techo, en una esquina)
    anchor = base if base is not None else (-margin * 0.6, 0.0, 0.0)
    tip = (anchor[0] + ne * 1.4, anchor[1] + nn * 1.4, anchor[2])
    (ax, ay), (tx, ty) = cam(anchor), cam(tip)
    angle = math.atan2(ty - ay, tx - ax)
    head = [(tx, ty), (tx - 9 * math.cos(angle - 0.4), ty - 9 * math.sin(angle - 0.4)),
            (tx - 9 * math.cos(angle + 0.4), ty - 9 * math.sin(angle + 0.4))]
    parts.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="#1f2937" stroke-width="2"/>')
    parts.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in head)}" fill="#1f2937"/>')
    parts.append(f'<text x="{tx + 10 * math.cos(angle):.1f}" y="{ty + 10 * math.sin(angle) + 4:.1f}" '
                 'font-size="13" font-weight="bold" text-anchor="middle" fill="#1f2937">N</text>')

    # sol y leyenda
    parts.append(f'<circle cx="{WIDTH - 46}" cy="40" r="17" fill="url(#sun)"/>')
    for k in range(8):
        a = k * math.pi / 4
        parts.append(f'<line x1="{WIDTH - 46 + 22 * math.cos(a):.1f}" y1="{40 + 22 * math.sin(a):.1f}" '
                     f'x2="{WIDTH - 46 + 29 * math.cos(a):.1f}" y2="{40 + 29 * math.sin(a):.1f}" stroke="#f5b82e" stroke-width="2"/>')
    mount = "sobre el techo" if layout.mount == DrawingMount.FLUSH else "en filas inclinadas"
    n_panels = len(layout.slots)
    inverters = f" · {layout.n_inverters} inversores" if layout.n_inverters > 1 else ""
    parts.append(f'<text x="{PAD}" y="26" font-size="15" font-weight="bold" fill="#1f2937">{escape(title)}</text>')
    parts.append(
        f'<text x="{PAD}" y="45" font-size="12" fill="#475569">{num(n_panels)} paneles {mount}{inverters} · inclinación '
        f"{layout.tilt_deg:.0f}° · {escape(sun_label)} ({math.degrees(sun_el):.0f}° de altura)</text>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" '
        f'font-family="sans-serif" role="img"><title>{escape(title)}</title>{"".join(parts)}</svg>'
    )
