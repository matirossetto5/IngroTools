"""Plano en planta del arreglo, técnico: cada panel con el color de su string
y su número de orden, el recorrido del cableado de cada string con sus bornes
+ y −, cotas en metros, separación entre filas y flecha del norte.

En montaje paralelo al techo las medidas son sobre el plano de la cubierta;
en filas inclinadas, la planta horizontal (con el pasillo entre filas)."""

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

STRING_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#65a30d", "#be185d"]
WIDTH = 760
MAX_PLOT_H = 420
PAD_L, PAD_R, PAD_T, PAD_B = 64, 120, 62, 52
ROOF_MARGIN_M = 0.4


def _tint(hex_color: str, amount: float) -> str:
    """Mezcla el color con blanco (`amount` 0 = igual, 1 = blanco)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (round(c + (255 - c) * amount) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def array_plan_svg(layout: ArrayLayout, title: str = "Plano del arreglo") -> str:
    flush = layout.mount == DrawingMount.FLUSH
    along, up = layout.panel_along_row_m, layout.panel_up_slope_m
    row_step = up + FLUSH_ROW_GAP_M if flush else layout.row_pitch_m
    panel_depth = up if flush else layout.row_depth_m
    total_w = layout.row_length_m
    total_h = (layout.rows - 1) * row_step + panel_depth
    m = ROOF_MARGIN_M if flush else 0.0
    pad_t = PAD_T + (18 if layout.n_inverters > 1 else 0)  # lugar para el rótulo del inversor de arriba
    scale = min((WIDTH - PAD_L - PAD_R) / (total_w + 2 * m), MAX_PLOT_H / (total_h + 2 * m))
    height = int(pad_t + (total_h + 2 * m) * scale + PAD_B)

    def x(s: float) -> float:
        return PAD_L + (s + m) * scale

    def y(q: float) -> float:  # la fila 0 (la más baja de la pendiente) abajo
        return pad_t + (total_h + m - q) * scale

    parts: list[str] = [
        (
            '<defs><marker id="tick" markerWidth="10" markerHeight="2" refX="5" refY="1" orient="auto">'
            '<rect width="10" height="2" fill="#b45309"/></marker></defs>'
        ),
        f'<rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#ffffff"/>',
    ]
    if flush:
        parts.append(
            f'<rect x="{x(-m):.1f}" y="{y(total_h + m):.1f}" width="{(total_w + 2 * m) * scale:.1f}" '
            f'height="{(total_h + 2 * m) * scale:.1f}" fill="#f6ece9" stroke="#c98b7b" stroke-dasharray="5 4" rx="3"/>'
        )

    centers: dict[tuple[int, int], tuple[float, float]] = {}
    show_numbers = along * scale >= 22
    for slot in layout.slots:
        s0 = slot.col * (along + PANEL_GAP_M)
        q0 = slot.row * row_step
        color = STRING_COLORS[slot.string_index % len(STRING_COLORS)]
        px, py, pw, ph = x(s0), y(q0 + panel_depth), along * scale, panel_depth * scale
        parts.append(
            f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="{_tint(color, 0.78)}" '
            f'stroke="{color}" stroke-width="1.4" rx="1.5"><title>String {slot.string_index + 1}, panel '
            f"{slot.position_in_string + 1}</title></rect>"
        )
        cx, cy = px + pw / 2, py + ph / 2
        # el cableado pasa por el tercio inferior; el número de orden va arriba
        centers[(slot.string_index, slot.position_in_string)] = (cx, py + ph * 0.72)
        if show_numbers:
            parts.append(f'<text x="{cx:.1f}" y="{py + ph * 0.38 + 4:.1f}" font-size="10" text-anchor="middle" '
                         f'fill="{color}">{slot.position_in_string + 1}</text>')

    # recorrido del cableado de cada string (+ en el primer panel, − en el último);
    # con paneles diminutos (plantas grandes) se omite: sería una mancha
    show_wiring = along * scale >= 9
    for k in range(layout.n_strings if show_wiring else 0):
        color = STRING_COLORS[k % len(STRING_COLORS)]
        pts = [centers[(k, i)] for i in range(layout.panels_per_string) if (k, i) in centers]
        if not pts:
            continue
        if len(pts) > 1:
            path = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
            parts.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.6" '
                         'stroke-dasharray="4 3" opacity="0.85"/>')
        for (px, py), sign in ((pts[0], "+"), (pts[-1], "−")):
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.5" fill="{color}" stroke="#ffffff"/>')
            parts.append(f'<text x="{px:.1f}" y="{py + 3.5:.1f}" font-size="10" font-weight="bold" '
                         f'text-anchor="middle" fill="#ffffff">{sign}</text>')

    # un recuadro por inversor
    multi = layout.n_inverters > 1
    for block in layout.blocks if multi else []:
        s0 = block.col0 * (along + PANEL_GAP_M) - 0.25
        s1 = (block.col0 + block.cols) * (along + PANEL_GAP_M) + 0.25
        q0 = block.row0 * row_step - 0.25
        q1 = (block.row0 + block.rows - 1) * row_step + panel_depth + 0.25
        parts.append(f'<rect x="{x(s0):.1f}" y="{y(q1):.1f}" width="{(s1 - s0) * scale:.1f}" '
                     f'height="{(q1 - q0) * scale:.1f}" fill="none" stroke="#334155" stroke-width="1.2" '
                     'stroke-dasharray="6 3" rx="4"/>')
        label = f"Inversor {block.number}" if (s1 - s0) * scale >= 70 else str(block.number)
        parts.append(f'<rect x="{x(s0):.1f}" y="{y(q1) - 15:.1f}" width="{len(label) * 6.6 + 10:.1f}" height="14" '
                     'rx="3" fill="#334155"/>')
        parts.append(f'<text x="{x(s0) + 5:.1f}" y="{y(q1) - 4.5:.1f}" font-size="10.5" font-weight="bold" '
                     f'fill="#ffffff">{escape(label)}</text>')

    # cotas
    dim = "#475569"
    yb = y(-m) + 20
    parts.append(f'<line x1="{x(0):.1f}" y1="{yb:.1f}" x2="{x(total_w):.1f}" y2="{yb:.1f}" stroke="{dim}"/>')
    for xx in (x(0), x(total_w)):
        parts.append(f'<line x1="{xx:.1f}" y1="{yb - 5:.1f}" x2="{xx:.1f}" y2="{yb + 5:.1f}" stroke="{dim}"/>')
    parts.append(f'<text x="{(x(0) + x(total_w)) / 2:.1f}" y="{yb + 16:.1f}" font-size="12" text-anchor="middle" '
                 f'fill="{dim}">{num(total_w, 2)} m</text>')
    xl = x(-m) - 20
    parts.append(f'<line x1="{xl:.1f}" y1="{y(0):.1f}" x2="{xl:.1f}" y2="{y(total_h):.1f}" stroke="{dim}"/>')
    for yy in (y(0), y(total_h)):
        parts.append(f'<line x1="{xl - 5:.1f}" y1="{yy:.1f}" x2="{xl + 5:.1f}" y2="{yy:.1f}" stroke="{dim}"/>')
    ym = (y(0) + y(total_h)) / 2
    parts.append(f'<text x="{xl - 8:.1f}" y="{ym:.1f}" font-size="12" text-anchor="middle" fill="{dim}" '
                 f'transform="rotate(-90 {xl - 8:.1f} {ym:.1f})">{num(total_h, 2)} m</text>')
    if not flush and layout.rows > 1:
        # pasillo entre la primera y la segunda fila, rotulado dentro del pasillo
        q_gap0, q_gap1 = panel_depth, row_step
        first = layout.blocks[0] if layout.blocks else None
        cols0 = first.cols if first is not None else layout.cols
        xm = x(cols0 * (along + PANEL_GAP_M) * 0.5)
        parts.append(f'<line x1="{xm:.1f}" y1="{y(q_gap0):.1f}" x2="{xm:.1f}" y2="{y(q_gap1):.1f}" stroke="#b45309" '
                     'marker-start="url(#tick)" marker-end="url(#tick)"/>')
        parts.append(f'<text x="{xm + 6:.1f}" y="{(y(q_gap0) + y(q_gap1)) / 2 + 4:.1f}" font-size="11" '
                     f'fill="#b45309">pasillo {num(layout.free_gap_m, 2)} m</text>')

    # flecha del norte: en planta, «arriba» es hacia donde sube la pendiente (opuesto a donde miran los paneles)
    angle = math.radians(layout.azimuth_deg + 180.0)  # ángulo del norte medido desde «arriba», horario
    cx, cy, r = WIDTH - 52, PAD_T + 30, 22
    tipx, tipy = cx + r * math.sin(-angle), cy - r * math.cos(-angle)
    tailx, taily = cx - r * math.sin(-angle), cy + r * math.cos(-angle)
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r + 6}" fill="#f8fafc" stroke="#cbd5e1"/>')
    parts.append(f'<line x1="{tailx:.1f}" y1="{taily:.1f}" x2="{tipx:.1f}" y2="{tipy:.1f}" stroke="#1f2937" stroke-width="2.2"/>')
    head = math.atan2(tipy - taily, tipx - tailx)
    tri = [(tipx, tipy), (tipx - 10 * math.cos(head - 0.45), tipy - 10 * math.sin(head - 0.45)),
           (tipx - 10 * math.cos(head + 0.45), tipy - 10 * math.sin(head + 0.45))]
    parts.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in tri)}" fill="#1f2937"/>')
    lx, ly = cx + (r + 16) * math.sin(-angle), cy - (r + 16) * math.cos(-angle) + 4
    parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="13" font-weight="bold" text-anchor="middle" fill="#1f2937">N</text>')

    # leyenda de strings
    ly0 = PAD_T + 112
    if multi:
        for i, line in enumerate((f"{layout.n_inverters} inversores", f"{layout.n_strings} strings",
                                  "un color por string,", "un recuadro por", "inversor")):
            parts.append(f'<text x="{WIDTH - 104}" y="{ly0 + i * 16}" font-size="11" '
                         f'fill="{"#1f2937" if i < 2 else "#475569"}">{escape(line)}</text>')
    for k in range(0 if multi else min(layout.n_strings, 8)):
        color = STRING_COLORS[k % len(STRING_COLORS)]
        yy = ly0 + k * 18
        parts.append(f'<rect x="{WIDTH - 104}" y="{yy - 10}" width="12" height="12" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{WIDTH - 86}" y="{yy}" font-size="11" fill="#1f2937">String {k + 1}</text>')
    if layout.n_strings > 8 and not multi:
        parts.append(f'<text x="{WIDTH - 104}" y="{ly0 + 8 * 18}" font-size="11" fill="#475569">'
                     f"y {layout.n_strings - 8} más</text>")

    where = "medidas sobre el plano del techo" if flush else "planta horizontal"
    parts.append(f'<text x="{PAD_L - 40}" y="22" font-size="15" font-weight="bold" fill="#1f2937">{escape(title)}</text>')
    if multi:
        summary = (f"{layout.n_inverters} inversores · {layout.n_strings} strings · {layout.n_panels} paneles · "
                   f"{where}")
    else:
        summary = (f"{layout.n_strings} string{'s' if layout.n_strings != 1 else ''} × {layout.panels_per_string} "
                   f"paneles · {layout.rows} fila{'s' if layout.rows != 1 else ''} de {layout.cols} · {where}")
    if not flush and layout.rows > 1:
        summary += f" · pasillo entre filas {num(layout.free_gap_m, 2)} m, sin sombra el 21/6 al mediodía"
    parts.append(f'<text x="{PAD_L - 40}" y="40" font-size="12" fill="#475569">{escape(summary)}</text>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
        f'font-family="sans-serif" role="img"><title>{escape(title)}</title>{"".join(parts)}</svg>'
    )
