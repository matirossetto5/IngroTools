"""Fase S2 (PLAN_MEJORAS_SOLAR.md): inversores con varias entradas MPPT."""

import tempfile
from pathlib import Path

import pytest

from engine.catalog.browse import inverter_table
from engine.catalog.catalog import ComponentCatalog
from engine.diagrams.single_line_diagram import SingleLineDiagramData, generate_single_line_diagram_svg
from engine.electrical.system_design import design_electrical_system
from engine.models import CountryCode, InstallationType, Project, Site
from engine.regulations import DesignContext, get_regulation_package
from engine.reports.summaries import system_summary_rows
from engine.sizing import size_system
from engine.sizing.string_config import (
    StringConfiguration,
    StringLimits,
    compute_string_limits,
    pick_string_configuration,
)


def _two_mppt(sample_inverter, **kwargs):
    data = {"name": "Test 2 MPPT", "n_mppt": 2, "idc_max_a": 20.0, **kwargs}
    return sample_inverter.model_copy(update=data)


def test_cec_style_inverter_keeps_one_mppt_with_total_current(sample_inverter):
    assert sample_inverter.n_mppt == 1
    assert sample_inverter.mppt_current_limit_a == sample_inverter.idc_max_a


def test_per_mppt_current_limits_strings_per_input(sample_panel, sample_inverter):
    # Panel de 8,79 A: 16 A por MPPT admite 1 string por entrada, 2 en total.
    inverter = _two_mppt(sample_inverter, mppt_max_current_a=16.0, idc_max_a=32.0)
    limits = compute_string_limits(sample_panel, inverter)
    assert limits.n_mppt == 2
    assert limits.max_strings_per_mppt == 1
    assert limits.max_strings_per_inverter == 2


def test_without_per_mppt_data_total_current_is_split(sample_panel, sample_inverter):
    inverter = _two_mppt(sample_inverter, idc_max_a=36.0)
    assert inverter.mppt_current_limit_a == pytest.approx(18.0)
    assert compute_string_limits(sample_panel, inverter).max_strings_per_mppt == 2


def test_short_circuit_rating_takes_precedence(sample_inverter):
    inverter = _two_mppt(sample_inverter, mppt_max_current_a=13.0, mppt_max_isc_a=20.0)
    assert inverter.mppt_current_limit_a == 20.0


def test_strings_are_spread_over_the_mppt_inputs():
    limits = StringLimits(min_panels_per_string=4, max_panels_per_string=6, max_strings_per_mppt=2, n_mppt=2)
    config = pick_string_configuration(18, limits)
    assert config.strings_per_inverter == 3 and config.mppt_inputs == 2
    assert config.strings_by_mppt == [2, 1]
    assert config.max_strings_per_mppt == 2
    assert "2 MPPT (2 + 1)" in config.mppt_label


def test_too_many_strings_for_all_inputs_is_rejected():
    limits = StringLimits(min_panels_per_string=4, max_panels_per_string=6, max_strings_per_mppt=1, n_mppt=2)
    with pytest.raises(ValueError, match="MPPT"):
        pick_string_configuration(30, limits)


def test_mppt_inputs_cannot_exceed_strings():
    with pytest.raises(ValueError):
        StringConfiguration(panels_per_string=6, strings_per_inverter=1, n_panels=6, mppt_inputs=2)


def test_fuses_depend_on_strings_per_input(sample_panel, sample_inverter):
    one_input = StringConfiguration(panels_per_string=6, strings_per_inverter=4, n_panels=24)
    two_inputs = StringConfiguration(panels_per_string=6, strings_per_inverter=4, n_panels=24, mppt_inputs=2)
    names = lambda d: [p.device.name for g in d.groups for p in g.protections]  # noqa: E731
    with_fuses = design_electrical_system(sample_panel, sample_inverter, [(one_input, 1)])
    without = design_electrical_system(sample_panel, _two_mppt(sample_inverter), [(two_inputs, 1)])
    assert any(n.startswith("Fusible gPV") for n in names(with_fuses))
    assert not any(n.startswith("Fusible gPV") for n in names(without))
    assert any("2 entradas MPPT" in n for n in names(without))
    assert "en 2 MPPT" in without.groups[0].title


def _context(panel, inverter, cfg) -> DesignContext:
    site = Site(name="Sitio", latitude=-32.95, longitude=-60.64, country=CountryCode.ARGENTINA)
    project = Project(name="P", installation_type=InstallationType.RESIDENTIAL, site=site)
    return DesignContext(project=project, array_kwp=cfg.n_panels * panel.stc_power_w / 1000, panel=panel,
                         inverter=inverter, string_configuration=cfg, protections_specified=False)


def test_regulation_checks_current_per_mppt(sample_panel, sample_inverter):
    package = get_regulation_package(CountryCode.ARGENTINA)
    inverter = _two_mppt(sample_inverter, mppt_max_current_a=12.0, idc_max_a=24.0)
    spread = StringConfiguration(panels_per_string=6, strings_per_inverter=2, n_panels=12, mppt_inputs=2)
    stacked = StringConfiguration(panels_per_string=6, strings_per_inverter=2, n_panels=12, mppt_inputs=1)
    codes = lambda cfg: {i.code for i in package.check_compliance(_context(sample_panel, inverter, cfg))}  # noqa: E731
    assert "ar_dc_current_exceeds_inverter" not in codes(spread)
    assert "ar_dc_current_exceeds_inverter" in codes(stacked)


def test_sizing_uses_all_inputs_and_summary_mentions_them(representative_year_weather, sample_panel,
                                                          sample_inverter):
    inverter = _two_mppt(sample_inverter, mppt_max_current_a=10.0)
    # 10 A por MPPT con un panel de 8,79 A: un string por entrada; 9000 kWh/año pide 2 strings.
    sizing = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel, inverter, 9000)
    cfg = sizing.string_configuration
    assert (cfg.strings_per_inverter, cfg.mppt_inputs, cfg.max_strings_per_mppt) == (2, 2, 1)
    rows = system_summary_rows(sizing, sample_panel, inverter)
    assert any("en 2 MPPT" in v for v in rows.values())


def test_single_line_diagram_shows_mppt_inputs():
    data = SingleLineDiagramData(array_kwp=5.0, n_strings=3, panels_per_string=6, panel_name="P", panel_voc_v=45,
                                 panel_isc_a=9, inverter_name="I", mppt_inputs=2)
    assert "2 MPPT" in generate_single_line_diagram_svg(data)


def test_custom_inverter_with_mppt_survives_save_and_table(sample_inverter):
    catalog = ComponentCatalog()
    catalog.inverters.add_custom(_two_mppt(sample_inverter, mppt_max_current_a=16.0))
    folder = Path(tempfile.mkdtemp())
    catalog.save_custom_to(folder)
    reloaded = ComponentCatalog()
    reloaded.load_custom_from(folder)
    inverter = reloaded.inverters.get("Test 2 MPPT")
    assert (inverter.n_mppt, inverter.mppt_max_current_a, inverter.mppt_max_isc_a) == (2, 16.0, None)
    row = inverter_table(reloaded.inverters).set_index("name").loc["Test 2 MPPT"]
    assert row["n_mppt"] == 2 and row["mppt_current_a"] == 16.0
