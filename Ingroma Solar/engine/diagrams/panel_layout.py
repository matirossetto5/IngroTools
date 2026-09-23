"""Plano esquemático del layout de paneles: una fila por string, coloreada
por string, a escala. Es un layout esquemático (no ajusta la disposición
real a un techo o terreno irregular, eso requiere un relevamiento del sitio);
sirve para visualizar rápidamente la cantidad de paneles por string y su
disposición general."""

from __future__ import annotations

from itertools import cycle

from engine.diagrams.svg_primitives import svg_document, svg_rect, svg_text

STRING_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#65a30d", "#be185d"]

MAX_CANVAS_WIDTH = 900
MAX_CANVAS_HEIGHT = 550
MARGIN = 50
LABEL_WIDTH = 90


def generate_panel_layout_svg(
    n_strings: int,
    panels_per_string: int,
    panel_length_m: float,
    panel_width_m: float,
    orientation: str = "portrait",
    panel_gap_m: float = 0.02,
    row_gap_m: float = 0.3,
) -> str:
    if n_strings <= 0 or panels_per_string <= 0:
        raise ValueError("n_strings y panels_per_string deben ser positivos")
    if orientation not in ("portrait", "landscape"):
        raise ValueError("orientation debe ser 'portrait' o 'landscape'")

    panel_w_m, panel_h_m = (
        (panel_width_m, panel_length_m) if orientation == "portrait" else (panel_length_m, panel_width_m)
    )

    total_width_m = panels_per_string * panel_w_m + (panels_per_string - 1) * panel_gap_m
    total_height_m = n_strings * panel_h_m + (n_strings - 1) * row_gap_m

    available_width = MAX_CANVAS_WIDTH - 2 * MARGIN - LABEL_WIDTH
    available_height = MAX_CANVAS_HEIGHT - 2 * MARGIN
    scale = min(available_width / total_width_m, available_height / total_height_m)

    canvas_width = total_width_m * scale + 2 * MARGIN + LABEL_WIDTH
    canvas_height = total_height_m * scale + 2 * MARGIN

    body_parts: list[str] = []
    colors = cycle(STRING_COLORS)
    for string_idx in range(n_strings):
        color = next(colors)
        y = MARGIN + string_idx * (panel_h_m + row_gap_m) * scale
        body_parts.append(
            svg_text(
                MARGIN + LABEL_WIDTH - 10, y + (panel_h_m * scale) / 2 + 4,
                f"String {string_idx + 1}", size=12, anchor="end",
            )
        )
        for panel_idx in range(panels_per_string):
            x = MARGIN + LABEL_WIDTH + panel_idx * (panel_w_m + panel_gap_m) * scale
            body_parts.append(
                svg_rect(
                    x, y, panel_w_m * scale, panel_h_m * scale,
                    fill=color, stroke="#1f2937", stroke_width=1, rx=2,
                )
            )

    return svg_document(canvas_width, canvas_height, "".join(body_parts), title="Layout de paneles")
