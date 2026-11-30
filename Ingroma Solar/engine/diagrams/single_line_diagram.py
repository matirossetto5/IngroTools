"""Esquema unifilar con símbolos eléctricos: generador FV (strings), fusibles
gPV, seccionador DC, DPS, inversor, termomagnética, diferencial, medidor
bidireccional y red, con las secciones de cable, los calibres y la puesta a
tierra. El lado DC va en naranja y el AC en azul.

No reemplaza el plano eléctrico definitivo firmado por un profesional
matriculado: documenta la topología y los valores calculados de forma
consistente con el dimensionamiento y el cálculo de cables y protecciones."""

from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import escape

from engine.formatting import num

DC = "#d9480f"
AC = "#1d4ed8"
INK = "#1f2937"
MUTED = "#475569"
EARTH = "#15803d"
HEIGHT = 380
BUS_Y = 170
EARTH_Y = 330
MAX_CHARS = 24


@dataclass
class SingleLineDiagramData:
    array_kwp: float
    n_strings: int
    panels_per_string: int
    panel_name: str
    panel_voc_v: float
    panel_isc_a: float
    inverter_name: str
    n_inverters: int = 1
    dc_fuse_rating_a: float | None = None
    ac_breaker_rating_a: float | None = None
    has_disconnect_switch: bool = True
    has_surge_protection: bool = False
    # Detalle del cálculo de cables y protecciones (opcional).
    panel_power_w: float | None = None
    inverter_power_kw: float | None = None
    string_voc_cold_v: float | None = None
    dc_switch_text: str | None = None
    rcd_text: str | None = None
    spd_dc_text: str | None = None
    spd_ac_text: str | None = None
    dc_cable_text: str | None = None
    ac_cable_text: str | None = None
    pe_text: str | None = None
    grid_text: str = "Red de distribución"


def _wrap(text: str, width: int = MAX_CHARS) -> list[str]:
    words, lines, current = text.replace("_", " ").split(), [], ""
    for word in words:
        while len(word) > width:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:width])
            word = word[width:]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _text(x: float, y: float, text: str, size: float = 11, color: str = INK, anchor: str = "middle",
          weight: str = "normal") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{color}" '
            f'font-weight="{weight}">{escape(text)}</text>')


def _label(x: float, y: float, lines: list[str], color: str = INK, first_bold: bool = True,
           anchor: str = "middle") -> str:
    out = []
    for i, line in enumerate(lines):
        out.append(_text(x, y + i * 13, line, 11 if i else 11.5, color if i == 0 else MUTED, anchor,
                         weight="bold" if (i == 0 and first_bold) else "normal"))
    return "".join(out)


def _line(x1, y1, x2, y2, color=INK, width=2.0, dash="") -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{d}/>')


def _ground(x: float, y: float) -> str:
    return (_line(x, y, x, y + 8, EARTH, 1.6) + _line(x - 10, y + 8, x + 10, y + 8, EARTH, 1.8)
            + _line(x - 6, y + 12, x + 6, y + 12, EARTH, 1.6) + _line(x - 2.5, y + 16, x + 2.5, y + 16, EARTH, 1.4))


def _pv_module(x: float, y: float, color: str) -> str:
    """Símbolo de módulo FV: cuadrado con diagonal y flechas de luz."""
    s = 26
    out = [f'<rect x="{x:.1f}" y="{y - s / 2:.1f}" width="{s}" height="{s}" fill="#ffffff" stroke="{color}" stroke-width="1.8" rx="2"/>',
           _line(x, y + s / 2, x + s, y - s / 2, color, 1.4)]
    for k in (0, 7):
        out.append(_line(x - 10 + k, y - s / 2 - 12, x - 2 + k, y - s / 2 - 4, "#f59e0b", 1.3))
        out.append(f'<polygon points="{x - 2 + k:.1f},{y - s / 2 - 4:.1f} {x - 7 + k:.1f},{y - s / 2 - 5:.1f} '
                   f'{x - 3 + k:.1f},{y - s / 2 - 9:.1f}" fill="#f59e0b"/>')
    return "".join(out)


def _fuse(x: float, y: float, color: str) -> str:
    return (f'<rect x="{x:.1f}" y="{y - 5:.1f}" width="22" height="10" fill="#ffffff" stroke="{color}" stroke-width="1.6"/>'
            + _line(x - 2, y, x + 24, y, color, 1.4))


def _switch(x: float, y: float, color: str, breaker: bool = False, rcd: bool = False) -> str:
    """Contacto abierto (seccionador). `breaker`: con cruz de interruptor; `rcd`: con
    el toroide del diferencial."""
    out = [_line(x, y, x + 10, y, color), f'<circle cx="{x + 10:.1f}" cy="{y:.1f}" r="2" fill="{color}"/>',
           _line(x + 10, y, x + 34, y - 13, color), _line(x + 36, y, x + 46, y, color),
           f'<circle cx="{x + 36:.1f}" cy="{y:.1f}" r="2" fill="{color}"/>']
    if breaker:
        out += [_line(x + 31, y - 5, x + 39, y + 3, color, 1.4), _line(x + 31, y + 3, x + 39, y - 5, color, 1.4)]
    if rcd:
        out.append(f'<ellipse cx="{x + 23:.1f}" cy="{y + 11:.1f}" rx="9" ry="5" fill="none" stroke="{color}" stroke-width="1.4"/>')
        out.append(_line(x + 23, y + 6, x + 23, y + 16, color, 1.0, "2 2"))
    return "".join(out)


def _spd(x: float, y_bus: float, color: str, text_lines: list[str]) -> str:
    """Derivación a tierra con el DPS (varistor)."""
    top, box = y_bus, y_bus + 42
    out = [f'<circle cx="{x:.1f}" cy="{top:.1f}" r="3" fill="{color}"/>', _line(x, top, x, box, color, 1.6),
           f'<rect x="{x - 8:.1f}" y="{box:.1f}" width="16" height="28" fill="#ffffff" stroke="{color}" stroke-width="1.6"/>',
           _line(x - 8, box + 22, x + 8, box + 6, color, 1.4),
           _line(x, box + 28, x, EARTH_Y - 16, EARTH, 1.4), _ground(x, EARTH_Y - 16)]
    out.append(_label(x + 14, box + 12, text_lines, color, anchor="start"))
    return "".join(out)


def generate_single_line_diagram_svg(data: SingleLineDiagramData) -> str:
    parts: list[str] = []
    x = 30.0

    # --- generador FV: hasta 3 strings dibujados ---------------------------
    n = data.n_strings
    drawn = list(range(n)) if n <= 3 else [0, 1, n - 1]
    ys = [BUS_Y - 70 + i * 70 for i in range(len(drawn))] if len(drawn) > 1 else [BUS_Y]
    power = f" × {num(data.panel_power_w)} W" if data.panel_power_w else ""
    parts.append(_text(x, 30, "Generador FV", 13, INK, "start", "bold"))
    parts.append(_text(x, 46, f"{n} {'string' if n == 1 else 'strings'} x {data.panels_per_string} paneles{power} · "
                              f"{num(data.array_kwp, 2)} kWp", 11, MUTED, "start"))
    string_end = x + 150
    fuse_x = string_end + 10
    comb_x = fuse_x + (70 if data.dc_fuse_rating_a is not None else 20)
    for idx, y in zip(drawn, ys, strict=True):
        parts.append(_pv_module(x, y, DC))
        parts.append(_line(x + 26, y, x + 40, y, DC, 1.6))
        parts.append(_text(x + 56, y + 4, "· · ·", 12, DC))
        parts.append(_line(x + 70, y, x + 84, y, DC, 1.6))
        parts.append(_pv_module(x + 84, y, DC))
        parts.append(_text(x + 55, y + 26, f"String {idx + 1}", 10, MUTED))
        parts.append(_line(x + 110, y, fuse_x, y, DC))
        if data.dc_fuse_rating_a is not None:
            parts.append(_fuse(fuse_x + 14, y, DC))
            parts.append(_line(fuse_x + 38, y, comb_x, y, DC))
        else:
            parts.append(_line(fuse_x, y, comb_x, y, DC))
    if n > 3:
        extra = n - 3
        parts.append(_text(x + 150, (ys[1] + ys[2]) / 2 + 4,
                           f"⋮ y {extra} string{'s' if extra != 1 else ''} más", 11, MUTED))
    if data.dc_fuse_rating_a is not None:
        parts.append(_text(fuse_x + 25, ys[0] - 14, "Fusibles DC", 10.5, INK, weight="bold"))
        parts.append(_text(fuse_x + 25, ys[0] - 2 if len(ys) == 1 else ys[-1] + 22,
                           f"gPV {num(data.dc_fuse_rating_a)} A por string", 10, MUTED))
    if len(ys) > 1:
        parts.append(_line(comb_x, ys[0], comb_x, ys[-1], DC, 2.4))
    x = comb_x

    # --- tramo DC hasta el inversor -----------------------------------------
    dc_items: list[str] = []
    if data.has_disconnect_switch:
        dc_items.append("switch")
    if data.has_surge_protection:
        dc_items.append("spd")
    seg = 120
    end_dc = x + 40 + seg * len(dc_items) + 40
    parts.append(_line(x, BUS_Y, end_dc, BUS_Y, DC, 2.4))
    if data.dc_cable_text:
        parts.append(_text(x + 8, BUS_Y - 30, data.dc_cable_text, 10, DC, "start"))
    cx = x + 40
    for item in dc_items:
        if item == "switch":
            parts.append(f'<rect x="{cx + 10:.1f}" y="{BUS_Y - 4:.1f}" width="66" height="8" fill="#ffffff"/>')
            parts.append(_switch(cx + 20, BUS_Y, DC))
            parts.append(_label(cx + 43, BUS_Y + 30, ["Seccionador DC"] + _wrap(data.dc_switch_text or "bajo carga"), DC))
        else:
            parts.append(_spd(cx + 45, BUS_Y, DC, ["DPS DC"] + _wrap(data.spd_dc_text or "tipo 2", 16)))
        cx += seg

    # --- inversor -----------------------------------------------------------
    inv_x, size = end_dc, 84
    parts.append(f'<rect x="{inv_x:.1f}" y="{BUS_Y - size / 2:.1f}" width="{size}" height="{size}" rx="6" '
                 f'fill="#f8fafc" stroke="{INK}" stroke-width="2"/>')
    parts.append(_line(inv_x, BUS_Y + size / 2, inv_x + size, BUS_Y - size / 2, INK, 1.4))
    parts.append(_text(inv_x + 22, BUS_Y - 14, "=", 22, DC, weight="bold"))
    parts.append(_text(inv_x + size - 22, BUS_Y + 30, "~", 24, AC, weight="bold"))
    inv_title = "Inversor" + (f" {num(data.inverter_power_kw, 1)} kW" if data.inverter_power_kw else "")
    parts.append(_label(inv_x + size / 2, BUS_Y + size / 2 + 18, [inv_title] + _wrap(data.inverter_name)))
    if data.n_inverters > 1:
        parts.append(f'<circle cx="{inv_x + size:.1f}" cy="{BUS_Y - size / 2:.1f}" r="15" fill="{INK}"/>')
        parts.append(_text(inv_x + size, BUS_Y - size / 2 + 4, f"x{data.n_inverters}", 11, "#ffffff", weight="bold"))
    x = inv_x + size

    # --- tramo AC hasta la red ----------------------------------------------
    ac_items = ["breaker"] if data.ac_breaker_rating_a is not None else []
    if data.rcd_text:
        ac_items.append("rcd")
    if data.has_surge_protection:
        ac_items.append("spd")
    if data.has_disconnect_switch and data.ac_breaker_rating_a is None:
        ac_items.append("ac_switch")
    ac_items.append("meter")
    end_ac = x + 40 + seg * len(ac_items)
    parts.append(_line(x, BUS_Y, end_ac, BUS_Y, AC, 2.4))
    if data.ac_cable_text:
        parts.append(_text(x + 8, BUS_Y - 30, data.ac_cable_text, 10, AC, "start"))
    cx = x + 40
    for item in ac_items:
        if item in ("breaker", "rcd", "ac_switch"):
            parts.append(f'<rect x="{cx + 10:.1f}" y="{BUS_Y - 4:.1f}" width="66" height="8" fill="#ffffff"/>')
            parts.append(_switch(cx + 20, BUS_Y, AC, breaker=item == "breaker", rcd=item == "rcd"))
            if item == "breaker":
                lines = ["Protección AC", f"Termomagnética {num(data.ac_breaker_rating_a)} A"]
            elif item == "rcd":
                lines = ["Diferencial"] + _wrap(data.rcd_text or "", 20)
            else:
                lines = ["Seccionador AC"]
            parts.append(_label(cx + 43, BUS_Y + 32, lines, AC))
        elif item == "spd":
            parts.append(_spd(cx + 45, BUS_Y, AC, ["DPS AC"] + _wrap(data.spd_ac_text or "tipo 2", 16)))
        else:
            mx = cx + 45
            parts.append(f'<rect x="{mx - 24:.1f}" y="{BUS_Y - 4:.1f}" width="48" height="8" fill="#ffffff"/>')
            parts.append(f'<circle cx="{mx:.1f}" cy="{BUS_Y:.1f}" r="22" fill="#ffffff" stroke="{AC}" stroke-width="2"/>')
            parts.append(_text(mx, BUS_Y + 1, "kWh", 11, AC, weight="bold"))
            parts.append(_text(mx, BUS_Y + 13, "⇄", 11, AC))
            parts.append(_label(mx, BUS_Y + 38, ["Medidor", "bidireccional"], AC))
        cx += seg

    # --- red ---------------------------------------------------------------
    gx = end_ac + 24
    parts.append(_line(end_ac, BUS_Y, gx, BUS_Y, AC, 2.4))
    parts.append(_line(gx, BUS_Y - 30, gx, BUS_Y + 30, INK, 3))
    for k in range(3):
        parts.append(_line(gx + 6, BUS_Y - 18 + k * 18, gx + 30, BUS_Y - 18 + k * 18, INK, 1.6))
    parts.append(_label(gx + 18, BUS_Y + 50, ["Red / Medidor"] + _wrap(data.grid_text, 16) +
                        [f"{num(data.array_kwp, 1)} kWp instalados"]))
    width = gx + 110

    # --- puesta a tierra -----------------------------------------------------
    parts.append(_line(30, EARTH_Y, width - 30, EARTH_Y, EARTH, 1.6, "6 4"))
    parts.append(_text(34, EARTH_Y + 18, "Puesta a tierra (PE)" + (f" · {data.pe_text}" if data.pe_text else ""),
                       10.5, EARTH, "start"))

    # --- zonas DC / AC ------------------------------------------------------
    zones = (
        f'<rect x="12" y="60" width="{inv_x + size / 2 - 12:.1f}" height="{EARTH_Y - 70}" rx="10" fill="#fff4ec"/>'
        f'<rect x="{inv_x + size / 2:.1f}" y="60" width="{width - inv_x - size / 2 - 12:.1f}" height="{EARTH_Y - 70}" '
        f'rx="10" fill="#eef4ff"/>'
        + _text(24, EARTH_Y - 18, "LADO DC", 10, DC, "start", "bold")
        + _text(width - 24, EARTH_Y - 18, "LADO AC", 10, AC, "end", "bold")
    )
    voc = (f" · Voc del string en frío {num(data.string_voc_cold_v)} V" if data.string_voc_cold_v else "")
    footer = _text(width - 20, HEIGHT - 10, f"Esquema unifilar (predimensionado){voc}", 10, MUTED, "end")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.1f} {HEIGHT}" width="{width:.1f}" '
        f'height="{HEIGHT}" font-family="sans-serif" role="img"><title>Diagrama unifilar</title>'
        f'<rect x="0" y="0" width="{width:.1f}" height="{HEIGHT}" fill="#ffffff"/>{zones}{"".join(parts)}{footer}</svg>'
    )
