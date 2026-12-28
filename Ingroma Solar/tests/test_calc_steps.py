"""Paso a paso del dimensionamiento, métodos de cálculo, criterio por potencia
objetivo en residencial y modelo de cielo difuso seleccionable."""

import pytest

from engine.climate.plane_of_array import SKY_MODEL_LABELS, plane_of_array_irradiance
from engine.models import InstallationType, Project
from engine.reports.company import CompanyProfile
from engine.reports.technical_common import memoria_tecnica
from engine.reports.technical_report import (
    TechnicalReportData,
    generate_technical_report_html,
)
from engine.sizing import size_system
from engine.sizing.calc_steps import calculation_methods, sizing_calculation_steps
from engine.sizing.system import (
    CRITERION_COVERAGE,
    CRITERION_KWP,
    CRITERION_WORST_MONTH,
)


def test_residential_accepts_target_kwp(representative_year_weather, sample_panel, sample_inverter):
    by_coverage = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                              sample_inverter, 6000, 0.8)
    by_kwp = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                         sample_inverter, 6000, 0.8, target_kwp=4.0)
    assert by_coverage.sizing_criterion == CRITERION_COVERAGE
    assert by_kwp.sizing_criterion == CRITERION_KWP
    assert by_kwp.target_kwp == pytest.approx(4.0)
    assert by_kwp.array_kwp == pytest.approx(4.0, abs=2 * sample_panel.stc_power_w / 1000)
    assert by_coverage.target_kwp == pytest.approx(6000 * 0.8 / by_coverage.specific_yield_kwh_per_kwp)


def test_residential_target_kwp_without_consumption(representative_year_weather, sample_panel, sample_inverter):
    result = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                         sample_inverter, 0, 0.8, target_kwp=3.0)
    assert result.n_panels > 0
    assert result.estimated_coverage_ratio == 0.0


def test_steps_match_sizing(representative_year_weather, sample_panel, sample_inverter):
    sizing = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                         sample_inverter, 6000, 0.8)
    steps = sizing_calculation_steps(sizing, sample_panel, sample_inverter, 6000, 0.8)
    titles = [s.title for s in steps]
    for expected in ("Potencia necesaria", "Largo mínimo del string", "Largo máximo del string",
                     "Cantidad de inversores", "Verificación: Voc del string en frío", "Potencia instalada"):
        assert expected in titles
    assert all(s.result != "NO CUMPLE" for s in steps)
    installed = next(s for s in steps if s.title == "Potencia instalada")
    assert installed.substitution.startswith(f"{sizing.n_panels} ×")


def test_off_grid_steps_use_worst_month(representative_year_weather, sample_panel, sample_inverter, sample_battery):
    sizing = size_system(InstallationType.OFF_GRID, representative_year_weather, sample_panel, sample_inverter,
                         3650, battery=sample_battery, autonomy_days=2)
    assert sizing.sizing_criterion == CRITERION_WORST_MONTH
    assert sizing.worst_month_yield_kwh_per_kwp_day > 0
    steps = sizing_calculation_steps(sizing, sample_panel, sample_inverter, 3650, battery=sample_battery,
                                     autonomy_days=2)
    power = next(s for s in steps if s.title == "Potencia necesaria")
    assert "Ye_mes_peor" in power.formula
    assert any(s.title == "Cantidad de baterías" for s in steps)


def test_methods_list_names_sky_model(representative_year_weather, sample_panel, sample_inverter):
    sizing = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                         sample_inverter, 6000, 0.8)
    methods = calculation_methods(sizing, sky_model="perez")
    texts = {m.aspect: m.method for m in methods}
    assert texts["Irradiancia sobre el plano (simulación)"] == SKY_MODEL_LABELS["perez"]
    assert "Criterio de dimensionamiento" in texts


def test_sky_models_differ_and_are_positive(representative_year_weather):
    totals = {
        model: plane_of_array_irradiance(representative_year_weather, 30, 0, sky_model=model)["poa_global"].sum()
        for model in SKY_MODEL_LABELS
    }
    assert all(v > 0 for v in totals.values())
    assert totals["isotropic"] < totals["perez"]
    with pytest.raises(ValueError):
        plane_of_array_irradiance(representative_year_weather, 30, 0, sky_model="nada")


def test_report_includes_calculation_section(representative_year_weather, sample_panel, sample_inverter,
                                             site_rosario):
    sizing = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel,
                         sample_inverter, 6000, 0.8)
    data = TechnicalReportData(
        company=CompanyProfile(name="Empresa"), project=Project(name="P", installation_type=InstallationType.RESIDENTIAL,
                                                  site=site_rosario),
        array_kwp=sizing.array_kwp, n_panels=sizing.n_panels,
        calc_methods=calculation_methods(sizing),
        calc_steps=sizing_calculation_steps(sizing, sample_panel, sample_inverter, 6000, 0.8),
    )
    html = generate_technical_report_html(data)
    assert "Bases y procedimiento de cálculo" in html
    assert "Largo máximo del string" in html
    memoria = memoria_tecnica(data)
    assert any("Bases y procedimiento de cálculo" in b.texto for b in memoria.bloques if b.tipo == "seccion")
