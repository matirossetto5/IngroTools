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


def test_system_layout_draws_every_inverter_as_a_block():
    from engine.diagrams.array_geometry import build_system_layout

    layout = build_system_layout([(2, 10, 3), (1, 8, 1)], 1.96, 0.99, 25, 0, -33, mount=DrawingMount.RACKS)
    assert layout.n_inverters == 4 and layout.n_panels == 3 * 20 + 8 and layout.n_strings == 7
    assert len({(s.row, s.col) for s in layout.slots}) == layout.n_panels
    # los bloques no se pisan: hay una fila o columna libre entre ellos
    cells = {b.number: {(s.row, s.col) for s in layout.slots if s.inverter_index == b.number - 1} for b in layout.blocks}
    for a in cells:
        for b in cells:
            if a < b:
                near = {(r + dr, c + dc) for r, c in cells[a] for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
                assert not near & cells[b]
    plan = array_plan_svg(layout)
    assert "Inversor 4" in plan and "4 inversores" in plan
    view = installation_3d_svg(layout)
    assert "Inv. 3" in view and "4 inversores" in view


def test_big_plant_uses_strips_and_stays_light():
    from engine.diagrams.array_geometry import build_system_layout

    layout = build_system_layout([(10, 20, 12)], 2.2, 1.1, 25, 0, -30, mount=DrawingMount.RACKS)
    view = installation_3d_svg(layout)
    assert "2.400 paneles" in view
    assert view.count("<polygon") < 600          # tiras, no 2.400 paneles sueltos (más sus sombras)
    assert len(view) < 1_000_000


def test_multi_inverter_single_line_has_one_branch_per_inverter():
    from engine.diagrams.single_line_diagram import InverterLane

    lane = InverterLane(n_strings=4, panels_per_string=20, count=6, ac_breaker_rating_a=80, rcd_text="80 A 300 mA tipo A")
    data = SingleLineDiagramData(array_kwp=297.6, n_strings=24, panels_per_string=20, panel_name="P", panel_voc_v=45,
                                 panel_isc_a=9, inverter_name="Inv", n_inverters=6, has_surge_protection=True,
                                 lanes=[lane])
    svg = generate_single_line_diagram_svg(data)
    ET.fromstring(svg)
    for text in ("Inversor 1", "Inversor 2", "Inversor 6", "3 inversores más", "Tablero general", "TM 80 A"):
        assert text in svg, text
    assert "Inversor 3" not in svg
    two = generate_single_line_diagram_svg(SingleLineDiagramData(
        array_kwp=6, n_strings=2, panels_per_string=10, panel_name="P", panel_voc_v=45, panel_isc_a=9,
        inverter_name="Inv", n_inverters=2, lanes=[InverterLane(n_strings=1, panels_per_string=10, count=2)]))
    assert "Inversor 2" in two and "más" not in two
