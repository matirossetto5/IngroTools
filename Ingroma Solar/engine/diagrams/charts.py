"""Gráficos SVG (barras, líneas, mapa de calor, barra apilada, flujo de
caja) sin dependencias externas. Los mismos SVG se muestran en la
aplicación y se incrustan en la memoria técnica, así que lo que el usuario
ve en pantalla es exactamente lo que sale en el reporte."""

from __future__ import annotations

import math
from collections.abc import Sequence
from xml.sax.saxutils import escape

from engine.formatting import num

PALETTE = ["#3d5a80", "#e0a526", "#2e9e6b", "#c8553d", "#7a5195", "#5b8c99"]
_TEXT = "#212a35"
_MUTED = "#64738a"
_GRID = "#dde2e8"
MONTH_LABELS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _svg(width: int, height: int, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" '
        f'preserveAspectRatio="xMidYMid meet" font-family="sans-serif" role="img">'
        f"<title>{escape(title)}</title>{body}</svg>"
    )


def nice_range(lo_value: float, hi_value: float, max_divisions: int = 6) -> tuple[float, float, float]:
    """Rango y paso «redondos» (1, 2, 2,5 o 5 × 10^n) que incluyen el cero y
    los datos, con el paso más chico que deja a lo sumo `max_divisions`
    divisiones: las marcas del eje quedan en valores legibles (0, 5 M, 10 M)
    en vez de cuartos del máximo (2,5 M, 8,8 M...)."""
    lo_value, hi_value = min(lo_value, 0.0), max(hi_value, 0.0)
    span = hi_value - lo_value
    if span <= 0:
        return 0.0, 1.0, 0.5
    magnitude = 10 ** math.floor(math.log10(span / (max_divisions * 2)))
    for exponent in range(4):
        for m in (1, 2, 2.5, 5):
            step = m * magnitude * 10 ** exponent
            lo = math.floor(lo_value / step + 1e-9) * step
            hi = math.ceil(hi_value / step - 1e-9) * step
            if round((hi - lo) / step) <= max_divisions:
                return lo, hi, step
    return lo_value, hi_value, span / 4


def _amount(value: float, unit: str) -> str:
    """Monto con su unidad: las monedas van antes ($ 1.234), el resto después (1.234 kWh)."""
    if unit in ("$", "US$"):
        return f"{unit} {num(value)}"
    return f"{num(value)} {unit}".strip()


def _fmt(value: float) -> str:
    """Valor de eje abreviado con coma decimal (2,5 M · 750 k · 1,2 k · 0,5)."""
    def short(x: float, unit: str) -> str:
        text = f"{x:.2f}".rstrip("0").rstrip(".")
        return f"{text.replace('.', ',')}{unit}"

    if abs(value) >= 1_000_000:
        return short(value / 1_000_000, " M")
    if abs(value) >= 1000:
        return short(value / 1000, " k")
    if abs(value) >= 10 or value == 0:
        return f"{value:.0f}"
    return short(value, "")


def _legend(names: Sequence[str], x: float, y: float) -> str:
    out, cursor = [], x
    for i, name in enumerate(names):
        color = PALETTE[i % len(PALETTE)]
        out.append(f'<rect x="{cursor:.0f}" y="{y - 9:.0f}" width="11" height="11" rx="2" fill="{color}"/>')
        out.append(f'<text x="{cursor + 16:.0f}" y="{y:.0f}" font-size="12" fill="{_TEXT}">{escape(name)}</text>')
        cursor += 16 + 7 * len(name) + 18
    return "".join(out)


def _axes(left, top, plot_w, plot_h, lo, hi, unit, step=None) -> str:
    parts = []
    span = (hi - lo) or 1.0
    step = step or span / 4
    n = round(span / step)
    for i in range(n + 1):
        value = lo + step * i
        y = top + plot_h - plot_h * (value - lo) / span
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="{_GRID}"/>')
        parts.append(
            f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="{_MUTED}">'
            f"{_fmt(value)}</text>"
        )
    if unit:
        parts.append(f'<text x="4" y="14" font-size="11" fill="{_MUTED}">{escape(unit)}</text>')
    return "".join(parts)


def bar_chart_svg(
    categories: Sequence[str], series: Sequence[tuple[str, Sequence[float]]], title: str = "",
    unit: str = "", width: int = 720, height: int = 300, stacked: bool = False,
) -> str:
    """Barras agrupadas (o apiladas) por categoría. Los valores pueden ser negativos."""
    left, right, top, bottom = 56, 12, 34, 30
    plot_w, plot_h = width - left - right, height - top - bottom
    totals_pos = [0.0] * len(categories)
    totals_neg = [0.0] * len(categories)
    for _, values in series:
        for i, v in enumerate(values):
            if stacked:
                (totals_pos if v >= 0 else totals_neg)[i] += v
            else:
                totals_pos[i] = max(totals_pos[i], v)
                totals_neg[i] = min(totals_neg[i], v)
    lo, hi, step = nice_range(min(totals_neg + [0.0]), max(totals_pos + [0.0]))
    span = (hi - lo) or 1.0
    y_of = lambda v: top + plot_h - (v - lo) / span * plot_h

    body = [_axes(left, top, plot_w, plot_h, lo, hi, unit, step)]
    if lo < 0:
        body.append(f'<line x1="{left}" y1="{y_of(0):.1f}" x2="{left + plot_w}" y2="{y_of(0):.1f}" stroke="{_MUTED}"/>')
    group_w = plot_w / max(len(categories), 1)
    n = len(series)
    bar_w = group_w * 0.78 / (1 if stacked else max(n, 1))
    for ci, cat in enumerate(categories):
        x0 = left + ci * group_w + group_w * 0.11
        pos_acc = neg_acc = 0.0
        for si, (name, values) in enumerate(series):
            v = values[ci]
            color = PALETTE[si % len(PALETTE)]
            if stacked:
                base = pos_acc if v >= 0 else neg_acc
                y1, y2 = y_of(base + v), y_of(base)
                x = x0
                if v >= 0:
                    pos_acc += v
                else:
                    neg_acc += v
            else:
                y1, y2 = y_of(max(v, 0)), y_of(min(v, 0))
                x = x0 + si * bar_w
            body.append(
                f'<rect x="{x:.1f}" y="{min(y1, y2):.1f}" width="{max(bar_w - 1, 1):.1f}" '
                f'height="{abs(y2 - y1):.1f}" fill="{color}"><title>{escape(name)} — {escape(cat)}: {num(v, 1)}</title></rect>'
            )
        body.append(
            f'<text x="{left + ci * group_w + group_w / 2:.1f}" y="{height - 10}" font-size="11" '
            f'text-anchor="middle" fill="{_MUTED}">{escape(str(cat))}</text>'
        )
    body.append(_legend([name for name, _ in series], left, 14))
    return _svg(width, height, "".join(body), title or "Gráfico de barras")


def line_chart_svg(
    x_labels: Sequence[str], series: Sequence[tuple[str, Sequence[float]]], title: str = "",
    unit: str = "", width: int = 720, height: int = 280, label_every: int = 1,
) -> str:
    left, right, top, bottom = 56, 14, 34, 30
    plot_w, plot_h = width - left - right, height - top - bottom
    all_values = [v for _, vals in series for v in vals]
    lo, hi, step = nice_range(min(all_values + [0.0]), max(all_values + [0.0]))
    span = (hi - lo) or 1.0
    n = max(len(x_labels), 2)
    x_of = lambda i: left + plot_w * i / (n - 1)
    y_of = lambda v: top + plot_h - (v - lo) / span * plot_h

    body = [_axes(left, top, plot_w, plot_h, lo, hi, unit, step)]
    for i, label in enumerate(x_labels):
        if i % label_every == 0:
            body.append(
                f'<text x="{x_of(i):.1f}" y="{height - 10}" font-size="11" text-anchor="middle" fill="{_MUTED}">'
                f"{escape(str(label))}</text>"
            )
    for si, (_, values) in enumerate(series):
        color = PALETTE[si % len(PALETTE)]
        points = " ".join(f"{x_of(i):.1f},{y_of(v):.1f}" for i, v in enumerate(values))
        body.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>')
    body.append(_legend([name for name, _ in series], left, 14))
    return _svg(width, height, "".join(body), title or "Gráfico de líneas")


def heatmap_svg(
    matrix: Sequence[Sequence[float]], row_labels: Sequence[str], col_labels: Sequence[str],
    title: str = "", unit: str = "", width: int = 720, height: int = 300,
) -> str:
    """Mapa de calor filas x columnas (p. ej. mes x hora del día)."""
    left, right, top, bottom = 46, 70, 26, 24
    plot_w, plot_h = width - left - right, height - top - bottom
    rows, cols = len(matrix), len(matrix[0]) if matrix else 0
    peak = max((v for row in matrix for v in row), default=0.0) or 1.0
    cell_w, cell_h = plot_w / max(cols, 1), plot_h / max(rows, 1)
    body = []
    for r, row in enumerate(matrix):
        for c, v in enumerate(row):
            t = max(0.0, min(1.0, v / peak))
            red, green, blue = (round(238 + (61 - 238) * t), round(241 + (90 - 241) * t), round(245 + (128 - 245) * t))
            body.append(
                f'<rect x="{left + c * cell_w:.1f}" y="{top + r * cell_h:.1f}" width="{cell_w + 0.5:.1f}" '
                f'height="{cell_h + 0.5:.1f}" fill="rgb({red},{green},{blue})">'
                f"<title>{escape(str(row_labels[r]))} {escape(str(col_labels[c]))}: {num(v, 2)}</title></rect>"
            )
    for r, label in enumerate(row_labels):
        body.append(
            f'<text x="{left - 6}" y="{top + r * cell_h + cell_h / 2 + 4:.1f}" font-size="11" text-anchor="end" '
            f'fill="{_MUTED}">{escape(str(label))}</text>'
        )
    for c, label in enumerate(col_labels):
        if c % 3 == 0:
            body.append(
                f'<text x="{left + c * cell_w + cell_w / 2:.1f}" y="{height - 8}" font-size="11" '
                f'text-anchor="middle" fill="{_MUTED}">{escape(str(label))}</text>'
            )
    # escala de color
    for i in range(10):
        t = i / 9
        red, green, blue = (round(238 + (61 - 238) * t), round(241 + (90 - 241) * t), round(245 + (128 - 245) * t))
        y = top + plot_h - (i + 1) * plot_h / 10
        body.append(f'<rect x="{width - 58}" y="{y:.1f}" width="14" height="{plot_h / 10 + 0.5:.1f}" fill="rgb({red},{green},{blue})"/>')
    body.append(f'<text x="{width - 40}" y="{top + 8}" font-size="11" fill="{_MUTED}">{num(peak, 1)}</text>')
    body.append(f'<text x="{width - 40}" y="{top + plot_h}" font-size="11" fill="{_MUTED}">0</text>')
    if unit:
        body.append(f'<text x="{width - 58}" y="14" font-size="11" fill="{_MUTED}">{escape(unit)}</text>')
    return _svg(width, height, "".join(body), title or "Mapa de calor")


def stacked_bar_svg(
    parts: Sequence[tuple[str, float]], title: str = "", unit: str = "kWh", width: int = 720, height: int = 92,
) -> str:
    """Una barra horizontal dividida en partes proporcionales (con leyenda y valores)."""
    total = sum(v for _, v in parts) or 1.0
    left, bar_w, y = 8, width - 16, 10
    body, x = [], float(left)
    for i, (name, value) in enumerate(parts):
        w = bar_w * value / total
        color = PALETTE[i % len(PALETTE)]
        body.append(
            f'<rect x="{x:.1f}" y="{y}" width="{max(w, 0):.1f}" height="26" fill="{color}">'
            f"<title>{escape(name)}: {escape(_amount(value, unit))} ({value / total * 100:.0f} %)</title></rect>"
        )
        if w > 38:
            body.append(
                f'<text x="{x + w / 2:.1f}" y="{y + 17}" font-size="12" text-anchor="middle" fill="white" '
                f'font-weight="bold">{value / total * 100:.0f} %</text>'
            )
        x += w
    cursor, row_y = float(left), 65
    for i, (name, value) in enumerate(parts):
        label = f"{name}: {_amount(value, unit)}"
        item_w = 16 + 7 * len(label) + 18
        if cursor + item_w > width and cursor > left:
            cursor, row_y = float(left), row_y + 20
        color = PALETTE[i % len(PALETTE)]
        body.append(f'<rect x="{cursor:.0f}" y="{row_y - 10}" width="11" height="11" rx="2" fill="{color}"/>')
        body.append(f'<text x="{cursor + 16:.0f}" y="{row_y}" font-size="12" fill="{_TEXT}">{escape(label)}</text>')
        cursor += item_w
    height = max(height, row_y + 12)
    return _svg(width, height, "".join(body), title or "Distribución")


def cashflow_chart_svg(
    years: Sequence[int], annual: Sequence[float], cumulative: Sequence[float], title: str = "",
    currency: str = "$", width: int = 720, height: int = 300,
) -> str:
    """Barras de flujo de caja anual y línea del acumulado (recupero de la inversión)."""
    left, right, top, bottom = 62, 14, 34, 30
    plot_w, plot_h = width - left - right, height - top - bottom
    values = list(annual) + list(cumulative)
    lo, hi, step = nice_range(min(values + [0.0]), max(values + [0.0]))
    span = (hi - lo) or 1.0
    y_of = lambda v: top + plot_h - (v - lo) / span * plot_h
    n = max(len(years), 1)
    group_w = plot_w / n
    x_center = lambda i: left + group_w * i + group_w / 2

    body = [_axes(left, top, plot_w, plot_h, lo, hi, currency, step), f'<line x1="{left}" y1="{y_of(0):.1f}" x2="{left + plot_w}" y2="{y_of(0):.1f}" stroke="{_MUTED}"/>']
    for i, v in enumerate(annual):
        y1, y2 = y_of(max(v, 0)), y_of(min(v, 0))
        color = PALETTE[2] if v >= 0 else PALETTE[3]
        body.append(
            f'<rect x="{x_center(i) - group_w * 0.35:.1f}" y="{y1:.1f}" width="{group_w * 0.7:.1f}" height="{abs(y2 - y1):.1f}" '
            f'fill="{color}" opacity="0.75"><title>Año {years[i]}: {escape(_amount(v, currency))}</title></rect>'
        )
    points = " ".join(f"{x_center(i):.1f},{y_of(v):.1f}" for i, v in enumerate(cumulative))
    body.append(f'<polyline points="{points}" fill="none" stroke="{PALETTE[0]}" stroke-width="2.5"/>')
    for i, year in enumerate(years):
        if i % max(1, n // 12) == 0:
            body.append(f'<text x="{x_center(i):.1f}" y="{height - 10}" font-size="11" text-anchor="middle" fill="{_MUTED}">{year}</text>')
    body.append(f'<rect x="{left}" y="5" width="11" height="11" fill="{PALETTE[2]}" opacity="0.75"/><text x="{left + 16}" y="14" font-size="12" fill="{_TEXT}">Flujo anual</text>')
    body.append(f'<rect x="{left + 110}" y="5" width="11" height="11" fill="{PALETTE[0]}"/><text x="{left + 126}" y="14" font-size="12" fill="{_TEXT}">Acumulado</text>')
    return _svg(width, height, "".join(body), title or "Flujo de caja")
