import xml.etree.ElementTree as ET

import pytest

from engine.diagrams import (
    SingleLineDiagramData,
    build_battery_datasheet,
    build_inverter_datasheet,
    build_pv_module_datasheet,
    build_structure_datasheet,
    generate_panel_layout_svg,
    generate_single_line_diagram_svg,
    render_datasheet_text,
)

SVG_NS = "{http://www.w3.org/2000/svg}"


def _parse_svg(svg: str) -> ET.Element:
    return ET.fromstring(svg)


# --- diagrama unifilar --------------------------------------------------


def _sample_diagram_data(**overrides) -> SingleLineDiagramData:
    defaults = {
        "array_kwp": 5.0,
        "n_strings": 2,
        "panels_per_string": 8,
        "panel_name": "Advance_Power_API_M310",
        "panel_voc_v": 45.0,
        "panel_isc_a": 8.79,
        "inverter_name": "Test String Inverter 5kW",
        "n_inverters": 1,
        "dc_fuse_rating_a": 15,
        "ac_breaker_rating_a": 20,
    }
    defaults.update(overrides)
    return SingleLineDiagramData(**defaults)


def test_single_line_diagram_is_well_formed_svg():
    svg = generate_single_line_diagram_svg(_sample_diagram_data())
    root = _parse_svg(svg)
    assert root.tag == f"{SVG_NS}svg"


def test_single_line_diagram_includes_key_values():
    svg = generate_single_line_diagram_svg(_sample_diagram_data())
    assert "Generador FV" in svg
    assert "2 strings x 8 paneles" in svg
    assert "15 A por string" in svg
    assert "20 A" in svg
    assert "Test String Inverter 5kW" in svg


def test_single_line_diagram_optional_blocks_are_skipped():
    data = _sample_diagram_data(
        dc_fuse_rating_a=None, ac_breaker_rating_a=None, has_disconnect_switch=False
    )
    svg = generate_single_line_diagram_svg(data)
    assert "Fusibles DC" not in svg
    assert "Seccionador AC" not in svg


def test_single_line_diagram_shows_multiple_inverters():
    svg = generate_single_line_diagram_svg(_sample_diagram_data(n_inverters=3))
    assert "x3" in svg


def test_single_line_diagram_grows_wider_with_more_blocks():
    minimal = generate_single_line_diagram_svg(
        _sample_diagram_data(dc_fuse_rating_a=None, ac_breaker_rating_a=None, has_disconnect_switch=False)
    )
    full = generate_single_line_diagram_svg(
        _sample_diagram_data(has_disconnect_switch=True, has_surge_protection=True)
    )
    minimal_width = float(_parse_svg(minimal).get("width"))
    full_width = float(_parse_svg(full).get("width"))
    assert full_width > minimal_width


# --- layout de paneles -----------------------------------------------


def test_panel_layout_is_well_formed_svg():
    svg = generate_panel_layout_svg(
        n_strings=3, panels_per_string=10, panel_length_m=1.7, panel_width_m=1.0
    )
    root = _parse_svg(svg)
    assert root.tag == f"{SVG_NS}svg"


def test_panel_layout_has_one_rect_per_panel():
    n_strings, panels_per_string = 3, 10
    svg = generate_panel_layout_svg(
        n_strings=n_strings, panels_per_string=panels_per_string, panel_length_m=1.7, panel_width_m=1.0
    )
    root = _parse_svg(svg)
    rects = root.findall(f".//{SVG_NS}rect")
    assert len(rects) == n_strings * panels_per_string


def test_panel_layout_labels_each_string():
    svg = generate_panel_layout_svg(
        n_strings=2, panels_per_string=5, panel_length_m=1.7, panel_width_m=1.0
    )
    assert "String 1" in svg
    assert "String 2" in svg


def test_panel_layout_rejects_invalid_orientation():
    with pytest.raises(ValueError):
        generate_panel_layout_svg(
            n_strings=1, panels_per_string=1, panel_length_m=1.7, panel_width_m=1.0,
            orientation="diagonal",
        )


def test_panel_layout_rejects_non_positive_counts():
    with pytest.raises(ValueError):
        generate_panel_layout_svg(n_strings=0, panels_per_string=5, panel_length_m=1.7, panel_width_m=1.0)


def test_panel_layout_landscape_swaps_dimensions():
    portrait_svg = generate_panel_layout_svg(
        n_strings=1, panels_per_string=1, panel_length_m=1.7, panel_width_m=1.0, orientation="portrait"
    )
    landscape_svg = generate_panel_layout_svg(
        n_strings=1, panels_per_string=1, panel_length_m=1.7, panel_width_m=1.0, orientation="landscape"
    )
    portrait_rect = _parse_svg(portrait_svg).find(f".//{SVG_NS}rect")
    landscape_rect = _parse_svg(landscape_svg).find(f".//{SVG_NS}rect")
    assert float(portrait_rect.get("width")) < float(portrait_rect.get("height"))
    assert float(landscape_rect.get("width")) > float(landscape_rect.get("height"))


# --- fichas tecnicas ----------------------------------------------------


def test_pv_module_datasheet_has_expected_fields(sample_panel):
    fields = build_pv_module_datasheet(sample_panel)
    assert fields["Modelo"] == sample_panel.name
    assert "W" in fields["Potencia STC"]
    assert "V" in fields["Tensión de circuito abierto (Voc)"]


def test_inverter_datasheet_has_expected_fields(sample_inverter):
    fields = build_inverter_datasheet(sample_inverter)
    assert fields["Modelo"] == sample_inverter.name
    assert "W" in fields["Potencia AC nominal (Paco)"]


def test_battery_datasheet_reports_usable_capacity(sample_battery):
    fields = build_battery_datasheet(sample_battery)
    assert "kWh" in fields["Capacidad útil"]


def test_structure_datasheet_has_no_wind_or_snow_rows():
    """Viento y nieve no se consideran (la app es solo para el diseño eléctrico)."""
    from engine.catalog.structure import MountingStructure, MountingType

    structure = MountingStructure(name="Estructura", mounting_type=MountingType.GROUND_FIXED)
    fields = build_structure_datasheet(structure)
    assert not any("viento" in k.lower() or "nieve" in k.lower() for k in fields)


def test_structure_with_old_wind_and_snow_columns_still_loads():
    """Catálogos propios guardados antes tienen columnas de viento y nieve: se ignoran."""
    from engine.catalog.structure import MountingStructure

    structure = MountingStructure.model_validate(
        {"name": "Vieja", "mounting_type": "roof_flat", "max_wind_speed_kmh": 150, "max_snow_load_kg_m2": 50})
    assert structure.name == "Vieja"


def test_render_datasheet_text_includes_title_and_fields(sample_panel):
    fields = build_pv_module_datasheet(sample_panel)
    text = render_datasheet_text("Panel FV", fields)
    assert text.startswith("Panel FV")
    assert "Modelo: " in text
