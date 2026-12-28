import pytest

from engine.catalog import (
    Battery,
    ComponentCatalog,
    Inverter,
    MountingStructure,
    MountingType,
    PVModule,
)

KNOWN_PANEL = "A10Green_Technology_A10J_S72_175"
KNOWN_INVERTER_QUERY = "ABB"


# --- paneles ----------------------------------------------------------------


def test_panel_catalog_get_known_cec_module():
    catalog = ComponentCatalog().panels
    module = catalog.get(KNOWN_PANEL)
    assert isinstance(module, PVModule)
    assert module.stc_power_w == pytest.approx(175.09, abs=0.1)
    assert module.cells_in_series == 72


def test_panel_catalog_search_is_case_insensitive():
    catalog = ComponentCatalog().panels
    results = catalog.search("a10green")
    assert KNOWN_PANEL in results


def test_panel_catalog_unknown_name_raises():
    catalog = ComponentCatalog().panels
    with pytest.raises(KeyError):
        catalog.get("Panel_Que_No_Existe_123")


def test_panel_catalog_add_custom_overrides_search():
    catalog = ComponentCatalog().panels
    custom = PVModule(
        name="Ingroma_Custom_450",
        stc_power_w=450,
        v_oc_ref=49.5,
        i_sc_ref=11.6,
        v_mp_ref=41.2,
        i_mp_ref=10.9,
        cells_in_series=144,
        alpha_sc=0.005,
        beta_oc=-0.13,
        gamma_r=-0.35,
        a_ref=1.8,
        i_l_ref=11.6,
        i_o_ref=1e-10,
        r_s=0.3,
        r_sh_ref=300,
    )
    catalog.custom.add(custom)
    assert catalog.get("Ingroma_Custom_450") is custom
    assert "Ingroma_Custom_450" in catalog.search("ingroma")


def test_pv_module_iv_curve_at_stc_matches_datasheet():
    catalog = ComponentCatalog().panels
    module = catalog.get(KNOWN_PANEL)
    result = module.iv_curve(effective_irradiance=1000, temp_cell=25)
    assert result["p_mp"] == pytest.approx(module.stc_power_w, rel=0.01)
    assert result["v_oc"] == pytest.approx(module.v_oc_ref, rel=0.01)


def test_pv_module_power_drops_with_lower_irradiance():
    catalog = ComponentCatalog().panels
    module = catalog.get(KNOWN_PANEL)
    full_sun = module.iv_curve(1000, 25)
    low_sun = module.iv_curve(200, 25)
    assert low_sun["p_mp"] < full_sun["p_mp"]


# --- inversores ---------------------------------------------------------


def test_inverter_catalog_search_and_get():
    catalog = ComponentCatalog().inverters
    names = catalog.search(KNOWN_INVERTER_QUERY, limit=5)
    assert names, "Se esperaban resultados de inversores ABB en la base CEC"
    inverter = catalog.get(names[0])
    assert isinstance(inverter, Inverter)
    assert inverter.pac_max_w > 0


def test_inverter_ac_power_is_bounded_by_pac_max():
    catalog = ComponentCatalog().inverters
    inverter = catalog.get(catalog.search(KNOWN_INVERTER_QUERY, limit=1)[0])
    ac_power = inverter.ac_power(v_dc=inverter.vdc0_v, p_dc=inverter.pdc0_w)
    assert 0 <= ac_power <= inverter.pac_max_w * 1.02


# --- baterías, estructuras, cableado (catálogos custom) -------------------


def test_battery_usable_capacity():
    battery = Battery(
        name="LFP 10kWh",
        nominal_capacity_kwh=10,
        nominal_voltage_v=51.2,
        max_dod=0.9,
        max_charge_power_kw=5,
        max_discharge_power_kw=5,
    )
    assert battery.usable_capacity_kwh == pytest.approx(9.0)


def test_component_catalog_battery_roundtrip():
    catalog = ComponentCatalog()
    battery = Battery(
        name="LFP 10kWh",
        nominal_capacity_kwh=10,
        nominal_voltage_v=51.2,
        max_charge_power_kw=5,
        max_discharge_power_kw=5,
    )
    catalog.batteries.add(battery)
    assert catalog.batteries.get("LFP 10kWh") is battery
    assert catalog.batteries.list_names() == ["LFP 10kWh"]


def test_structure_tracker_flag():
    structure = MountingStructure(
        name="Tracker 1 eje",
        mounting_type=MountingType.TRACKER_1AXIS,
    )
    assert structure.mounting_type.is_tracker


def test_custom_catalog_survives_names_that_look_like_numbers_or_blanks(tmp_path):
    source = ComponentCatalog()
    for name in ("5000", "NA", "None", "1e3", "007"):
        source.batteries.add(Battery(name=name, nominal_capacity_kwh=5.125, nominal_voltage_v=48,
                                     max_charge_power_kw=2, max_discharge_power_kw=2,
                                     cycle_life=6000 if name == "5000" else None))
    source.save_custom_to(tmp_path)
    target = ComponentCatalog()
    target.load_custom_from(tmp_path)
    assert target.batteries.all() == source.batteries.all()


def test_load_csv_saved_by_excel_in_spanish(tmp_path):
    path = tmp_path / "baterias.csv"
    path.write_bytes(
        "name;manufacturer;nominal_capacity_kwh;nominal_voltage_v;max_charge_power_kw;max_discharge_power_kw\r\n"
        "Batería A;Ñandú, SA;5,12;48;2,5;2,5\r\n".encode("cp1252"))
    battery, = ComponentCatalog().batteries.load_csv(path)
    assert (battery.name, battery.manufacturer) == ("Batería A", "Ñandú, SA")
    assert (battery.nominal_capacity_kwh, battery.max_charge_power_kw) == (5.12, 2.5)


def test_load_csv_for_custom_catalog(tmp_path):
    csv_path = tmp_path / "batteries.csv"
    csv_path.write_text(
        "name,nominal_capacity_kwh,nominal_voltage_v,max_charge_power_kw,max_discharge_power_kw\n"
        "Banco A,20,48,10,10\n"
        "Banco B,40,48,15,15\n"
    )
    catalog = ComponentCatalog()
    loaded = catalog.batteries.load_csv(csv_path)
    assert len(loaded) == 2
    assert catalog.batteries.get("Banco B").nominal_capacity_kwh == 40
