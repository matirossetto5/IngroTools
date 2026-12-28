import xml.etree.ElementTree as ET

from engine.diagrams import (
    InverterLane,
    SingleLineDiagramData,
    build_battery_datasheet,
    build_inverter_datasheet,
    build_pv_module_datasheet,
    build_structure_datasheet,
    generate_single_line_diagram_svg,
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
    assert "2 strings × 8 paneles" in svg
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
    assert "×3" in svg


def test_unifilar_de_un_aislado_lleva_baterias_y_no_dibuja_red():
    lanes = [InverterLane(n_strings=1, panels_per_string=8, count=2)]
    for extra in ({}, {"lanes": lanes, "n_inverters": 2}):  # un inversor, o una rama por inversor
        aislado = generate_single_line_diagram_svg(
            _sample_diagram_data(has_grid=False, battery_text="2 × LFP 5 (9,0 kWh útiles)", grid_text="Monofásico 230 V",
                                 **extra))
        _parse_svg(aislado)
        assert "Banco de baterías" in aislado and "2 × LFP 5 (9,0 kWh útiles)" in aislado
        assert "Tablero de consumos" in aislado and "Medidor" not in aislado and ">Red<" not in aislado
        con_red = generate_single_line_diagram_svg(_sample_diagram_data(**extra))
        assert "Medidor" in con_red and "baterías" not in con_red and "Tablero de consumos" not in con_red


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
