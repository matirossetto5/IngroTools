"""Pruebas de integración de punta a punta para los tipos de instalación
que la UI de escritorio todavía no tiene como pantalla propia (Etapa 12):
comercial/industrial, utility-scale y aislado/off-grid.

El caso residencial ya se ejercita de punta a punta en
`tests/test_ui_smoke.py::test_design_page_full_pipeline`; estos tests
cubren que el resto del motor (Etapas 3, 6, 7, 8, 9, 10) también se puede
encadenar sin fricción para los demás modos de dimensionamiento."""

import pytest

from engine.catalog.battery import Battery
from engine.catalog.structure import MountingType
from engine.diagrams import (
    SingleLineDiagramData,
    build_pv_module_datasheet,
    generate_single_line_diagram_svg,
)
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)
from engine.models import CountryCode, InstallationType, Project
from engine.regulations import DesignContext, get_regulation_package
from engine.reports import CompanyProfile, TechnicalReportData, generate_technical_report_html
from engine.simulation import (
    project_multi_year_production,
    run_hourly_simulation,
    summarize_annual_production,
)
from engine.sizing import (
    size_commercial_industrial,
    size_off_grid,
    size_utility_scale,
)


def _project(site, installation_type, name) -> Project:
    return Project(name=name, installation_type=installation_type, site=site)


# --- comercial / industrial ------------------------------------------


def test_commercial_industrial_end_to_end(
    site_rosario, representative_year_weather, sample_panel, sample_inverter
):
    sizing = size_commercial_industrial(
        target_kwp=50, weather=representative_year_weather, panel=sample_panel,
        inverter=sample_inverter,
    )
    assert sizing.n_inverters > 1

    total_ac_kwh = 0.0
    for group in sizing.inverter_groups:
        result = run_hourly_simulation(
            weather=representative_year_weather, tilt_deg=sizing.tilt_deg,
            azimuth_deg=sizing.azimuth_deg, panel=sample_panel, inverter=sample_inverter,
            string_configuration=group.string_configuration, n_inverters=1,
        )
        total_ac_kwh += summarize_annual_production(result).total_ac_energy_kwh
    assert total_ac_kwh > 0

    capex = CapexBreakdown(
        modules=sizing.n_panels * 180, inverters=sizing.n_inverters * 4000,
        structure=sizing.n_panels * 35, electrical_bos=3000, installation_labor=6000,
    )
    opex = OpexParameters(annual_om_cost=capex.total * 0.01)
    tariff = ElectricityTariff(
        energy_price_per_kwh=110, annual_escalation=0.02,
        compensation_scheme=CompensationScheme.NET_BILLING, export_price_per_kwh=45,
    )
    production = project_multi_year_production(total_ac_kwh, annual_degradation=0.005, years=25)
    econ = evaluate_project_economics(
        capex=capex, production_by_year_kwh=production, annual_consumption_kwh=90_000,
        tariff=tariff, opex=opex, discount_rate=0.10,
    )
    assert econ.lcoe_per_kwh > 0

    project = _project(site_rosario, InstallationType.COMMERCIAL_INDUSTRIAL, "Planta CI de prueba")
    context = DesignContext(project=project, array_kwp=sizing.array_kwp)
    issues = get_regulation_package(CountryCode.ARGENTINA).check_compliance(context)
    assert isinstance(issues, list)

    first_group = sizing.inverter_groups[0]
    diagram = generate_single_line_diagram_svg(
        SingleLineDiagramData(
            array_kwp=sizing.array_kwp, n_strings=first_group.string_configuration.strings_per_inverter,
            panels_per_string=first_group.string_configuration.panels_per_string,
            panel_name=sample_panel.name, panel_voc_v=sample_panel.v_oc_ref,
            panel_isc_a=sample_panel.i_sc_ref, inverter_name=sample_inverter.name,
            n_inverters=sizing.n_inverters,
        )
    )
    report_data = TechnicalReportData(
        company=CompanyProfile(name="Ingroma Solar"), project=project, array_kwp=sizing.array_kwp,
        n_panels=sizing.n_panels, panel_datasheet=build_pv_module_datasheet(sample_panel),
        single_line_diagram_svg=diagram, economic_result=econ, compliance_issues=issues,
    )
    html = generate_technical_report_html(report_data)
    assert "<!DOCTYPE html>" in html
    assert project.name in html


# --- utility-scale --------------------------------------------------------


def test_utility_scale_end_to_end(site_rosario, representative_year_weather, sample_panel):
    sizing = size_utility_scale(
        target_kwp=1000, weather=representative_year_weather, panel=sample_panel,
        panels_per_table=28, table_length_m=20.0, table_width_m=4.0, tables_per_row=12,
        mounting_type=MountingType.TRACKER_1AXIS,
    )
    assert sizing.n_tables > 0
    assert sizing.land_area_m2 > 0
    assert sizing.estimated_annual_production_kwh > 0

    capex = CapexBreakdown(
        modules=sizing.n_panels * 150, inverters=sizing.array_kwp * 60,
        structure=sizing.n_panels * 50, electrical_bos=sizing.array_kwp * 30,
        installation_labor=sizing.array_kwp * 40, engineering=sizing.array_kwp * 10,
    )
    opex = OpexParameters(annual_om_cost=capex.total * 0.012)
    tariff = ElectricityTariff(
        energy_price_per_kwh=35, compensation_scheme=CompensationScheme.NET_METERING,
    )
    production = project_multi_year_production(
        sizing.estimated_annual_production_kwh, annual_degradation=0.005, years=25
    )
    econ = evaluate_project_economics(
        capex=capex, production_by_year_kwh=production,
        annual_consumption_kwh=sizing.estimated_annual_production_kwh * 1.2,
        tariff=tariff, opex=opex, discount_rate=0.11,
    )
    assert econ.lcoe_per_kwh > 0
    assert econ.cash_flows.loc[0] == pytest.approx(-capex.total)

    project = _project(site_rosario, InstallationType.UTILITY_SCALE, "Parque solar de prueba")
    context = DesignContext(project=project, array_kwp=sizing.array_kwp)
    issues = get_regulation_package(CountryCode.ARGENTINA).check_compliance(context)
    assert any(issue.code == "ar_exceeds_simplified_regime" for issue in issues)

    report_data = TechnicalReportData(
        company=CompanyProfile(name="Ingroma Solar"), project=project, array_kwp=sizing.array_kwp,
        n_panels=sizing.n_panels, panel_datasheet=build_pv_module_datasheet(sample_panel),
        economic_result=econ, compliance_issues=issues,
    )
    html = generate_technical_report_html(report_data)
    assert "<!DOCTYPE html>" in html
    assert "ar_exceeds_simplified_regime" in html


# --- aislado / off-grid ----------------------------------------------------


def test_off_grid_end_to_end(site_rosario, representative_year_weather, sample_panel):
    battery = Battery(
        name="Banco LFP 20kWh", nominal_capacity_kwh=20, nominal_voltage_v=48,
        max_dod=0.9, max_charge_power_kw=8, max_discharge_power_kw=8,
    )
    sizing = size_off_grid(
        daily_consumption_kwh=15, autonomy_days=2, weather=representative_year_weather,
        panel=sample_panel, battery=battery,
    )
    assert sizing.n_panels > 0
    assert sizing.n_batteries >= 1
    assert sizing.battery_bank_usable_kwh >= 15 * 2

    annual_production_estimate = sizing.array_kwp * sizing.worst_month_specific_yield_kwh_per_kwp_day * 365
    capex = CapexBreakdown(
        modules=sizing.n_panels * 180, structure=sizing.n_panels * 35,
        electrical_bos=2000, installation_labor=2500,
        other=sizing.n_batteries * battery.nominal_capacity_kwh * 300,
    )
    opex = OpexParameters(annual_om_cost=capex.total * 0.015)
    tariff = ElectricityTariff(
        energy_price_per_kwh=250,  # equivalente al costo evitado de generador diesel
        compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY,
    )
    production = project_multi_year_production(
        annual_production_estimate, annual_degradation=0.005, years=20
    )
    econ = evaluate_project_economics(
        capex=capex, production_by_year_kwh=production, annual_consumption_kwh=15 * 365,
        tariff=tariff, opex=opex, discount_rate=0.12,
    )
    assert econ.lcoe_per_kwh > 0

    project = _project(site_rosario, InstallationType.OFF_GRID, "Puesto rural de prueba")
    context = DesignContext(project=project, array_kwp=sizing.array_kwp, battery=battery)
    issues = get_regulation_package(CountryCode.ARGENTINA).check_compliance(context)
    assert isinstance(issues, list)

    report_data = TechnicalReportData(
        company=CompanyProfile(name="Ingroma Solar"), project=project, array_kwp=sizing.array_kwp,
        n_panels=sizing.n_panels, panel_datasheet=build_pv_module_datasheet(sample_panel),
        economic_result=econ, compliance_issues=issues,
    )
    html = generate_technical_report_html(report_data)
    assert "<!DOCTYPE html>" in html
    assert project.name in html


# --- consistencia general entre tipos de instalación -----------------------


def test_all_installation_types_produce_serializable_project(site_rosario):
    """Un Project de cada tipo se puede guardar y recuperar tal cual (Etapa 11)."""
    from engine.storage import ProjectRepository

    with ProjectRepository(":memory:") as repo:
        for installation_type in InstallationType:
            project = _project(site_rosario, installation_type, f"Proyecto {installation_type.value}")
            repo.save_project(project)
            record = repo.get_project(project.id)
            assert record.project.installation_type == installation_type


def test_financial_metrics_stay_consistent_across_currencies_scale():
    """Sanity check: escalar CAPEX y produccion por el mismo factor no
    deberia cambiar la TIR ni el LCOE (son metricas intensivas)."""
    from engine.financial import compute_irr, compute_lcoe

    base_flows = [-1000, 300, 300, 300, 300, 300]
    scaled_flows = [f * 10 for f in base_flows]
    assert compute_irr(base_flows) == pytest.approx(compute_irr(scaled_flows), abs=1e-6)

    base_lcoe = compute_lcoe(1000, [50, 50, 50], [1000, 950, 900], 0.08)
    scaled_lcoe = compute_lcoe(10000, [500, 500, 500], [10000, 9500, 9000], 0.08)
    assert base_lcoe == pytest.approx(scaled_lcoe)
