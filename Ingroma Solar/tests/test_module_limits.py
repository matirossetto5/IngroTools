"""Fase S1 (PLAN_MEJORAS_SOLAR.md): límites de la ficha del panel —
tensión máxima del sistema (1000/1500 V) y fusible serie máximo."""

import pytest

from engine.catalog.browse import panel_table
from engine.catalog.catalog import ComponentCatalog
from engine.catalog.inverter import Inverter
from engine.catalog.panel import DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V
from engine.electrical import recommend_reference_protections, size_dc_string_fuse_a
from engine.electrical.system_design import design_electrical_system
from engine.models import CountryCode, InstallationType, Project, Site
from engine.regulations import get_regulation_package
from engine.regulations.design_context import DesignContext
from engine.sizing.compatibility import advise_panel_inverter_mismatch, compatible_inverters
from engine.sizing.string_config import (
    PanelInverterMismatchError,
    StringConfiguration,
    compute_string_limits,
    string_voltage_limit,
)


def _inverter_1500v() -> Inverter:
    return Inverter(
        name="Test Central 1500V", pac_max_w=200_000, pdc0_w=204_000, vdc0_v=1100, pso_w=200,
        c0=0.0, c1=0.0, c2=0.0, c3=0.0, pnt_w=50.0,
        vdc_max_v=1500, idc_max_a=400, mppt_low_v=500, mppt_high_v=1450, vac_nominal_v=800,
    )


def test_panel_without_data_assumes_1000_v(sample_panel):
    assert sample_panel.max_system_voltage_v is None
    assert sample_panel.max_system_voltage_assumed
    assert sample_panel.design_max_system_voltage_v == DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V == 1000.0


def test_string_is_limited_by_the_panel_on_a_1500_v_inverter(sample_panel):
    inverter = _inverter_1500v()
    voc_cold = sample_panel.v_oc_ref + sample_panel.beta_oc * (-10.0 - 25.0)

    limits_1000 = compute_string_limits(sample_panel, inverter)
    assert limits_1000.max_panels_per_string * voc_cold <= 1000.0

    panel_1500 = sample_panel.model_copy(update={"max_system_voltage_v": 1500.0})
    limits_1500 = compute_string_limits(panel_1500, inverter)
    assert limits_1500.max_panels_per_string > limits_1000.max_panels_per_string
    assert limits_1500.max_panels_per_string * voc_cold <= 1500.0

    value, text = string_voltage_limit(sample_panel, inverter)
    assert value == 1000.0 and "panel" in text and "supuesta" in text
    assert string_voltage_limit(panel_1500, inverter)[0] == 1500.0


def test_low_voltage_inverter_still_governs(sample_panel, sample_inverter):
    """Con un inversor de 550 V el panel (1000 V) no cambia nada."""
    assert string_voltage_limit(sample_panel, sample_inverter) == (550.0, "tensión máxima del inversor (550 V)")


def test_mismatch_message_names_the_panel_limit(sample_panel):
    # MPPT que pide más tensión que la que admite el panel: incompatible por el panel.
    inverter = _inverter_1500v().model_copy(update={"mppt_low_v": 1050, "mppt_high_v": 1450})
    with pytest.raises(PanelInverterMismatchError) as info:
        compute_string_limits(sample_panel, inverter)
    assert "tensión máxima del sistema del panel" in str(info.value)
    advice = advise_panel_inverter_mismatch(info.value)
    assert any("limita es el panel" in tip for tip in advice.tips)


def test_compatible_inverters_respect_panel_voltage(sample_panel):
    catalog = ComponentCatalog()
    from engine.catalog.browse import inverter_table

    table = inverter_table(catalog.inverters)
    for suggestion in compatible_inverters(sample_panel, _inverter_1500v(), table, -10.0, 70.0, limit=20):
        inverter = catalog.inverters.get(suggestion.name)
        limits = compute_string_limits(sample_panel, inverter)
        assert limits.max_panels_per_string >= limits.min_panels_per_string


def test_panel_table_has_voltage_and_fuse_columns():
    catalog = ComponentCatalog()
    table = panel_table(catalog.panels)
    assert {"max_system_v", "max_series_fuse_a"} <= set(table.columns)


def test_reference_fuse_flags_module_rating():
    ref = recommend_reference_protections(13.0, 3, 5000.0, 400.0, module_max_series_fuse_a=15.0)
    assert ref.string_fuse_a == size_dc_string_fuse_a(13.0) > 15.0
    assert ref.string_fuse_exceeds_module
    ok = recommend_reference_protections(13.0, 3, 5000.0, 400.0, module_max_series_fuse_a=30.0)
    assert not ok.string_fuse_exceeds_module
    unknown = recommend_reference_protections(13.0, 3, 5000.0, 400.0)
    assert not unknown.string_fuse_exceeds_module


def test_electrical_design_warns_when_fuse_exceeds_panel(sample_panel, sample_inverter):
    low_fuse = sample_panel.model_copy(update={"max_series_fuse_a": 10.0})
    cfg = StringConfiguration(panels_per_string=6, strings_per_inverter=3, n_panels=18)
    design = design_electrical_system(low_fuse, sample_inverter, [(cfg, 1)])
    assert any("fusible serie máximo" in w for w in design.warnings)


def _project() -> Project:
    site = Site(name="Sitio", latitude=-32.95, longitude=-60.64, country=CountryCode.ARGENTINA)
    return Project(name="Proyecto", installation_type=InstallationType.RESIDENTIAL, site=site)


def _context(panel, inverter, cfg, **kwargs) -> DesignContext:
    return DesignContext(
        project=_project(), array_kwp=cfg.n_panels * panel.stc_power_w / 1000, panel=panel, inverter=inverter,
        string_configuration=cfg, **kwargs,
    )


def test_regulation_flags_string_over_panel_voltage(sample_panel):
    inverter = _inverter_1500v()
    voc_cold = sample_panel.v_oc_ref + sample_panel.beta_oc * (-10.0 - 25.0)
    n = int(1400 // voc_cold)  # entra en el inversor, no en un panel de 1000 V
    cfg = StringConfiguration(panels_per_string=n, strings_per_inverter=1, n_panels=n)
    package = get_regulation_package(CountryCode.ARGENTINA)

    codes = {i.code for i in package.check_compliance(_context(sample_panel, inverter, cfg))}
    assert "ar_string_exceeds_module_voltage" in codes
    assert "ar_string_overvoltage" not in codes

    panel_1500 = sample_panel.model_copy(update={"max_system_voltage_v": 1500.0})
    codes = {i.code for i in package.check_compliance(_context(panel_1500, inverter, cfg))}
    assert "ar_string_exceeds_module_voltage" not in codes


def test_regulation_flags_string_fuse_over_panel_rating(sample_panel, sample_inverter):
    cfg = StringConfiguration(panels_per_string=6, strings_per_inverter=3, n_panels=18)
    package = get_regulation_package(CountryCode.ARGENTINA)
    low_fuse = sample_panel.model_copy(update={"max_series_fuse_a": 10.0})
    issues = package.check_compliance(
        _context(low_fuse, sample_inverter, cfg, protections_specified=False))
    assert "ar_string_fuse_exceeds_module_rating" in {i.code for i in issues}

    high_fuse = sample_panel.model_copy(update={"max_series_fuse_a": 30.0})
    issues = package.check_compliance(
        _context(high_fuse, sample_inverter, cfg, protections_specified=False))
    assert "ar_string_fuse_exceeds_module_rating" not in {i.code for i in issues}
