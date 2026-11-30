"""Plano, vista 3D y unifilar de la instalación."""

import math
import xml.etree.ElementTree as ET

import pytest

from engine.diagrams.array_geometry import DrawingMount, build_array_layout, rack_row_pitch_m
from engine.diagrams.array_plan import array_plan_svg
from engine.diagrams.installation_3d import installation_3d_svg
from engine.diagrams.single_line_diagram import SingleLineDiagramData, generate_single_line_diagram_svg


def test_rack_pitch_avoids_winter_noon_shading():
    # Rosario: sol del 21/6 al mediodía a 90 - 32,9 - 23,45 ≈ 33,6°.
    pitch = rack_row_pitch_m(1.96, 30, -32.9)
    h = math.radians(90 - 32.9 - 23.45)
    shadow = 1.96 * math.sin(math.radians(30)) / math.tan(h)
    assert pitch == pytest.approx(1.96 * math.cos(math.radians(30)) + shadow)
    assert rack_row_pitch_m(1.96, 30, -45) > pitch  # más al sur, sol más bajo: más separación


def test_layout_places_every_panel_once_in_zigzag():
    layout = build_array_layout(3, 10, 1.96, 0.99, 30, 0, -33, panels_per_row=15)
    assert (layout.rows, layout.cols) == (2, 15)
    assert len({(s.row, s.col) for s in layout.slots}) == 30
    first_row_end = [s for s in layout.slots if s.row == 0 and s.col == 14][0]
    second_row_start = [s for s in layout.slots if s.row == 1 and s.col == 14][0]
    # el string 2 sigue en la fila de arriba desde la misma punta (zigzag)
    assert (first_row_end.string_index, second_row_start.string_index) == (1, 1)
    flush = build_array_layout(1, 8, 1.96, 0.99, 30, 0, -33)
    assert flush.free_gap_m == 0 and flush.rows == 1


@pytest.mark.parametrize("mount", list(DrawingMount))
def test_plan_and_3d_views_are_valid_svg(mount):
    layout = build_array_layout(2, 8, 1.96, 0.99, 25, 20, -33, mount=mount)
    for svg in (array_plan_svg(layout), installation_3d_svg(layout)):
        ET.fromstring(svg)
    plan = array_plan_svg(layout)
    assert "String 2" in plan and ">N<" in plan
    assert ("pasillo" in plan) == (mount == DrawingMount.RACKS and layout.rows > 1)
    view = installation_3d_svg(layout)
    assert "16 paneles" in view and ">N<" in view
    assert ("sobre el techo" in view) == (mount == DrawingMount.FLUSH)


def test_big_arrays_skip_cell_detail():
    small = installation_3d_svg(build_array_layout(1, 10, 1.96, 0.99, 25, 0, -33))
    big = installation_3d_svg(build_array_layout(20, 12, 1.96, 0.99, 25, 0, -33, mount=DrawingMount.RACKS))
    assert small.count("<line") / 10 > big.count("<line") / 240


def test_full_single_line_diagram_shows_protections_cables_and_earth():
    svg = generate_single_line_diagram_svg(SingleLineDiagramData(
        array_kwp=12.4, n_strings=5, panels_per_string=10, panel_name="Panel_X", panel_voc_v=45, panel_isc_a=9,
        inverter_name="Inversor 10 kW", dc_fuse_rating_a=16, ac_breaker_rating_a=25, has_surge_protection=True,
        rcd_text="25 A 30 mA tipo A", dc_switch_text="50 A · 510 V", dc_cable_text="Cable solar 4 mm² · 20 m",
        ac_cable_text="4 × 6 mm² · 15 m", pe_text="6 mm²",
    ))
    ET.fromstring(svg)
    for text in ("Fusibles DC", "Seccionador DC", "DPS DC", "Diferencial", "DPS AC", "Medidor", "kWh",
                 "Cable solar 4 mm²", "4 × 6 mm²", "Puesta a tierra (PE) · 6 mm²", "LADO DC", "LADO AC",
                 "y 2 strings más"):
        assert text in svg, text
