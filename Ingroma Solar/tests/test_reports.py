import pandas as pd
import pytest

from engine.diagrams import (
    SingleLineDiagramData,
    build_pv_module_datasheet,
    generate_panel_layout_svg,
    generate_single_line_diagram_svg,
)
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)
from engine.formatting import num
from engine.models import InstallationType, Project
from engine.regulations.base import ComplianceIssue
from engine.reports import (
    BOMItem,
    CompanyProfile,
    TechnicalReportData,
    generate_technical_report_html,
    total_bom_cost,
)
from engine.simulation.performance import AnnualProductionSummary

# --- BOM ------------------------------------------------------------------


def test_bom_item_total_cost():
    item = BOMItem(category="Paneles", description="Panel 310W", quantity=20, unit="u", unit_cost=150)
    assert item.total_cost == pytest.approx(3000)


def test_bom_item_rejects_negative_quantity():
    with pytest.raises(ValueError):
        BOMItem(category="x", description="y", quantity=-1, unit="u")


def test_total_bom_cost_sums_all_items():
    items = [
        BOMItem(category="Paneles", description="Panel 310W", quantity=20, unit="u", unit_cost=150),
        BOMItem(category="Inversor", description="Inversor 5kW", quantity=1, unit="u", unit_cost=800),
    ]
    assert total_bom_cost(items) == pytest.approx(20 * 150 + 800)


# --- reporte ----------------------------------------------------------


@pytest.fixture
def sample_project(site_rosario) -> Project:
    return Project(
        name="Planta Rosario 1",
        client_name="Cliente de prueba",
        installation_type=InstallationType.RESIDENTIAL,
        site=site_rosario,
    )


@pytest.fixture
def minimal_report_data(sample_project) -> TechnicalReportData:
    return TechnicalReportData(
        company=CompanyProfile(name="Ingroma Solar"),
        project=sample_project,
        array_kwp=5.0,
        n_panels=16,
    )


def test_minimal_report_renders_without_optional_sections(minimal_report_data):
    html = generate_technical_report_html(minimal_report_data)
    assert "<!DOCTYPE html>" in html
    assert "Ingroma Solar" in html
    assert "Planta Rosario 1" in html
    assert "Diagramas" not in html
    assert "Fichas técnicas" not in html


def test_report_includes_diagrams_when_provided(minimal_report_data):
    diagram_data = SingleLineDiagramData(
        array_kwp=5.0, n_strings=2, panels_per_string=8, panel_name="Panel X",
        panel_voc_v=45, panel_isc_a=8.7, inverter_name="Inversor X",
    )
    minimal_report_data.single_line_diagram_svg = generate_single_line_diagram_svg(diagram_data)
    minimal_report_data.panel_layout_svg = generate_panel_layout_svg(
        n_strings=2, panels_per_string=8, panel_length_m=1.96, panel_width_m=1.0
    )
    html = generate_technical_report_html(minimal_report_data)
    assert "Diagrama unifilar" in html
    assert "Layout de paneles" in html
    assert "<svg" in html


def test_report_includes_datasheet_when_provided(minimal_report_data, sample_panel):
    minimal_report_data.panel_datasheet = build_pv_module_datasheet(sample_panel)
    html = generate_technical_report_html(minimal_report_data)
    assert "Fichas técnicas" in html
    assert sample_panel.name in html


def test_report_includes_production_summary(minimal_report_data):
    minimal_report_data.production_summary = AnnualProductionSummary(
        total_ac_energy_kwh=7500,
        total_dc_energy_kwh=7800,
        specific_yield_kwh_per_kwp=1500,
        performance_ratio=0.83,
        capacity_factor=0.17,
    )
    minimal_report_data.multi_year_production_kwh = pd.Series([7500, 7462, 7425], index=[1, 2, 3])
    html = generate_technical_report_html(minimal_report_data)
    assert "Producción energética" in html
    assert "83,0" in html
    assert "Producción proyectada" in html


def test_report_includes_economic_summary(minimal_report_data):
    capex = CapexBreakdown(modules=8000, inverters=2000, installation_labor=1000)
    tariff = ElectricityTariff(energy_price_per_kwh=100, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY)
    opex = OpexParameters(annual_om_cost=50)
    production = pd.Series([3000.0] * 5, index=range(1, 6))

    result = evaluate_project_economics(
        capex=capex, production_by_year_kwh=production, annual_consumption_kwh=3500,
        tariff=tariff, opex=opex, discount_rate=0.08,
    )
    minimal_report_data.economic_result = result
    html = generate_technical_report_html(minimal_report_data)
    assert "Análisis económico-financiero" in html
    assert "VAN" in html
    assert "LCOE" in html
    assert "Flujo de caja" in html


def test_report_compliance_section_when_clean(minimal_report_data):
    html = generate_technical_report_html(minimal_report_data)
    assert "No se detectaron incumplimientos" in html


def test_report_compliance_section_lists_issues(minimal_report_data):
    minimal_report_data.compliance_issues = [
        ComplianceIssue(code="ar_missing_disconnect_switch", message="Falta seccionador", severity="error"),
        ComplianceIssue(code="ar_missing_surge_protection", message="Se recomienda DPS", severity="warning"),
    ]
    html = generate_technical_report_html(minimal_report_data)
    assert "ar_missing_disconnect_switch" in html
    assert "Falta seccionador" in html
    assert 'severity-error' in html
    assert 'severity-warning' in html


def test_report_includes_bom_and_total(minimal_report_data):
    minimal_report_data.bom_items = [
        BOMItem(category="Paneles", description="Panel 310W", quantity=16, unit="u", unit_cost=150),
        BOMItem(category="Inversor", description="Inversor 5kW", quantity=1, unit="u", unit_cost=800),
    ]
    html = generate_technical_report_html(minimal_report_data)
    assert "Cómputo y presupuesto" in html
    expected_total = 16 * 150 + 800
    assert num(expected_total, 2) in html


def test_report_footer_includes_contact_info(minimal_report_data):
    minimal_report_data.company = CompanyProfile(
        name="Ingroma Solar", address="Rosario, Santa Fe", email="info@ingroma.com"
    )
    html = generate_technical_report_html(minimal_report_data)
    assert "info@ingroma.com" in html
    assert "Rosario, Santa Fe" in html
