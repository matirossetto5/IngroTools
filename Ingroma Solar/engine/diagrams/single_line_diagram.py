"""Diagrama unifilar eléctrico simplificado: cadena de bloques desde el
generador FV hasta el punto de conexión a red, con los valores de diseño
relevantes en cada etapa. No reemplaza el plano eléctrico definitivo firmado
por un profesional matriculado, pero documenta la topología y los valores
de forma consistente con lo calculado en las etapas anteriores."""

from __future__ import annotations

from dataclasses import dataclass

from engine.diagrams.svg_primitives import (
    svg_arrow_marker_defs,
    svg_document,
    svg_line,
    svg_rect,
    svg_text,
)
from engine.formatting import num

BOX_WIDTH = 180
MIN_BOX_HEIGHT = 70
LINE_HEIGHT = 16
GAP = 50
MARGIN = 30
MAX_CHARS = 26
"""Caracteres por renglón que entran en la caja a 11 px: los nombres largos
de equipos (p. ej. «Advance_Power_API_M310») se parten en renglones en vez de
salirse de la caja."""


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


def _wrap(text: str, width: int = MAX_CHARS) -> list[str]:
    words = text.replace("_", " ").split()
    lines: list[str] = []
    current = ""
    for word in words:
        while len(word) > width:  # palabra sola más larga que el renglón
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


def _block(data_lines: list[str]) -> list[str]:
    """Título en el primer renglón; el resto, partido para que entre en la caja."""
    lines = [line for line in data_lines if line]
    if not lines:
        return []
    return [lines[0]] + [part for line in lines[1:] for part in _wrap(line)]


def generate_single_line_diagram_svg(data: SingleLineDiagramData) -> str:
    """Genera el SVG del diagrama unifilar: Generador FV -> [Fusibles DC] ->
    [DPS] -> Inversor -> [Seccionador] -> Protección AC -> Red."""
    blocks: list[list[str]] = [
        _block([
            "Generador FV",
            f"{data.n_strings} {'string' if data.n_strings == 1 else 'strings'} x {data.panels_per_string} paneles",
            f"{data.panel_name}",
            f"Voc≈{data.panel_voc_v:.0f} V  Isc≈{num(data.panel_isc_a, 1)} A",
        ])
    ]
    if data.dc_fuse_rating_a is not None:
        blocks.append(_block(["Fusibles DC", f"{data.dc_fuse_rating_a:.0f} A por string"]))
    if data.has_surge_protection:
        blocks.append(_block(["DPS DC"]))
    blocks.append(_block([
        "Inversor",
        data.inverter_name,
        f"x{data.n_inverters}" if data.n_inverters > 1 else "",
    ]))
    if data.has_disconnect_switch:
        blocks.append(_block(["Seccionador AC"]))
    if data.ac_breaker_rating_a is not None:
        blocks.append(_block(["Protección AC", f"{data.ac_breaker_rating_a:.0f} A"]))
    blocks.append(_block(["Red / Medidor", f"{num(data.array_kwp, 1)} kWp instalados"]))

    n = len(blocks)
    width = MARGIN * 2 + n * BOX_WIDTH + (n - 1) * GAP
    box_height = max(MIN_BOX_HEIGHT, (max(len(b) for b in blocks) + 1) * LINE_HEIGHT)
    height = MARGIN * 2 + box_height

    body_parts = [svg_arrow_marker_defs()]
    y = MARGIN
    for i, block_lines in enumerate(blocks):
        x = MARGIN + i * (BOX_WIDTH + GAP)
        body_parts.append(svg_rect(x, y, BOX_WIDTH, box_height))
        top = y + (box_height - (len(block_lines) - 1) * LINE_HEIGHT) / 2 + 4
        for j, line in enumerate(block_lines, start=1):
            weight = "bold" if j == 1 else "normal"
            size = 13 if j == 1 else 11
            body_parts.append(
                svg_text(x + BOX_WIDTH / 2, top + (j - 1) * LINE_HEIGHT, line, size=size, weight=weight)
            )
        if i < n - 1:
            x2 = x + BOX_WIDTH
            x3 = x2 + GAP
            body_parts.append(
                svg_line(x2, y + box_height / 2, x3, y + box_height / 2, marker_end="arrow")
            )

    return svg_document(width, height, "".join(body_parts), title="Diagrama unifilar")
