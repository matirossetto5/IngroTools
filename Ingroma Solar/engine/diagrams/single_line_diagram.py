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

BOX_WIDTH = 150
BOX_HEIGHT = 70
GAP = 60
MARGIN = 40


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


def _block(data_lines: list[str]) -> list[str]:
    return [line for line in data_lines if line]


def generate_single_line_diagram_svg(data: SingleLineDiagramData) -> str:
    """Genera el SVG del diagrama unifilar: Generador FV -> [Fusibles DC] ->
    [DPS] -> Inversor -> [Seccionador] -> Protección AC -> Red."""
    blocks: list[list[str]] = [
        _block([
            "Generador FV",
            f"{data.n_strings} strings x {data.panels_per_string} paneles",
            f"{data.panel_name}",
            f"Voc≈{data.panel_voc_v:.0f} V  Isc≈{data.panel_isc_a:.1f} A",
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
    blocks.append(_block(["Red / Medidor", f"{data.array_kwp:.1f} kWp instalados"]))

    n = len(blocks)
    width = MARGIN * 2 + n * BOX_WIDTH + (n - 1) * GAP
    height = MARGIN * 2 + BOX_HEIGHT

    body_parts = [svg_arrow_marker_defs()]
    y = MARGIN
    for i, block_lines in enumerate(blocks):
        x = MARGIN + i * (BOX_WIDTH + GAP)
        body_parts.append(svg_rect(x, y, BOX_WIDTH, BOX_HEIGHT))
        line_height = BOX_HEIGHT / (len(block_lines) + 1)
        for j, line in enumerate(block_lines, start=1):
            weight = "bold" if j == 1 else "normal"
            size = 13 if j == 1 else 11
            body_parts.append(
                svg_text(x + BOX_WIDTH / 2, y + j * line_height, line, size=size, weight=weight)
            )
        if i < n - 1:
            x2 = x + BOX_WIDTH
            x3 = x2 + GAP
            body_parts.append(
                svg_line(x2, y + BOX_HEIGHT / 2, x3, y + BOX_HEIGHT / 2, marker_end="arrow")
            )

    return svg_document(width, height, "".join(body_parts), title="Diagrama unifilar")
