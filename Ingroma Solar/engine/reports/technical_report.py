"""Memoria técnica: junta el proyecto, el diseño, los diagramas (Etapa 9),
la producción energética (Etapa 6), el análisis económico (Etapa 7), el
cumplimiento normativo (Etapa 8) y el cómputo y presupuesto en un único
reporte HTML autocontenido (una sola página, sin dependencias externas).

El HTML se puede abrir en cualquier navegador y exportar a PDF con
"Imprimir → Guardar como PDF"; en la UI de escritorio (etapa posterior)
esto se puede automatizar con el motor de impresión de Qt."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

import pandas as pd

from engine.consumption.load_profile import EnergyBalance
from engine.financial.cash_flow import EconomicResult
from engine.models.project import Project
from engine.regulations.base import ComplianceIssue
from engine.reports.bom import BOMItem, total_bom_cost
from engine.reports.company import CompanyProfile
from engine.reports.html_builder import data_table, esc, html_document, key_value_table, section
from engine.simulation.performance import AnnualProductionSummary


@dataclass
class TechnicalReportData:
    company: CompanyProfile
    project: Project
    array_kwp: float
    n_panels: int

    panel_datasheet: OrderedDict[str, str] | None = None
    inverter_datasheet: OrderedDict[str, str] | None = None
    battery_datasheet: OrderedDict[str, str] | None = None
    structure_datasheet: OrderedDict[str, str] | None = None

    single_line_diagram_svg: str | None = None
    panel_layout_svg: str | None = None

    production_summary: AnnualProductionSummary | None = None
    multi_year_production_kwh: pd.Series | None = None

    energy_balance: EnergyBalance | None = None
    consumption_source: str = ""
    economic_result: EconomicResult | None = None
    currency_symbol: str = "$"

    compliance_issues: list[ComplianceIssue] = field(default_factory=list)
    bom_items: list[BOMItem] = field(default_factory=list)


def _project_summary_section(data: TechnicalReportData) -> str:
    project = data.project
    pairs = {
        "Proyecto": project.name,
        "Cliente": project.client_name or "—",
        "Tipo de instalación": project.installation_type.value,
        "Sitio": project.site.name,
        "Ubicación": f"{project.site.latitude:.4f}, {project.site.longitude:.4f}",
        "País": project.site.country.value,
        "Fecha": project.created_at.strftime("%Y-%m-%d"),
        "Potencia instalada": f"{data.array_kwp:.2f} kWp",
        "Cantidad de paneles": str(data.n_panels),
    }
    return section("Datos del proyecto", key_value_table(pairs))


def _datasheets_section(data: TechnicalReportData) -> str:
    blocks = []
    for title, fields in (
        ("Panel fotovoltaico", data.panel_datasheet),
        ("Inversor", data.inverter_datasheet),
        ("Batería", data.battery_datasheet),
        ("Estructura de montaje", data.structure_datasheet),
    ):
        if fields:
            blocks.append(f"<h3>{esc(title)}</h3>{key_value_table(fields)}")
    if not blocks:
        return ""
    return section("Fichas técnicas", "".join(blocks))


def _diagrams_section(data: TechnicalReportData) -> str:
    blocks = []
    if data.single_line_diagram_svg:
        blocks.append(f'<h3>Diagrama unifilar</h3><div class="diagram">{data.single_line_diagram_svg}</div>')
    if data.panel_layout_svg:
        blocks.append(f'<h3>Layout de paneles</h3><div class="diagram">{data.panel_layout_svg}</div>')
    if not blocks:
        return ""
    return section("Diagramas", "".join(blocks))


def _production_section(data: TechnicalReportData) -> str:
    if data.production_summary is None:
        return ""
    summary = data.production_summary
    pairs = {
        "Producción anual estimada (año 1)": f"{summary.total_ac_energy_kwh:,.0f} kWh",
        "Producción específica": f"{summary.specific_yield_kwh_per_kwp:,.0f} kWh/kWp",
        "Performance Ratio": f"{summary.performance_ratio * 100:.1f} %",
        "Factor de capacidad": f"{summary.capacity_factor * 100:.1f} %",
    }
    body = key_value_table(pairs)
    if data.multi_year_production_kwh is not None:
        rows = [[year, f"{value:,.0f}"] for year, value in data.multi_year_production_kwh.items()]
        body += "<h3>Producción proyectada</h3>" + data_table(["Año", "Producción (kWh)"], rows)
    return section("Producción energética", body)


_MONTHS_ES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _consumption_section(data: TechnicalReportData) -> str:
    balance = data.energy_balance
    if balance is None:
        return ""
    pairs = {
        "Consumo anual": f"{balance.consumption_kwh:,.0f} kWh",
        "Producción solar anual": f"{balance.production_kwh:,.0f} kWh",
        "Autoconsumo": f"{balance.self_consumed_kwh:,.0f} kWh ({balance.self_consumption_ratio * 100:.0f} % de lo producido)",
        "Autosuficiencia": f"{balance.self_sufficiency_ratio * 100:.0f} % del consumo cubierto por el sistema",
        "Excedente exportado": f"{balance.exported_kwh:,.0f} kWh",
        "Energía comprada a la red": f"{balance.imported_kwh:,.0f} kWh",
    }
    if data.consumption_source:
        pairs = {"Origen del consumo": data.consumption_source, **pairs}
    rows = [
        [
            _MONTHS_ES[month - 1],
            f"{row.consumption:,.0f}",
            f"{row.production:,.0f}",
            f"{row.self_consumed:,.0f}",
            f"{row.exported:,.0f}",
            f"{row.imported:,.0f}",
        ]
        for month, row in balance.monthly.iterrows()
    ]
    body = key_value_table(pairs)
    body += "<h3>Balance mensual (kWh)</h3>" + data_table(
        ["Mes", "Consumo", "Producción", "Autoconsumo", "Exportado", "Comprado"], rows
    )
    body += (
        "<p><em>El autoconsumo se estima cruzando la producción horaria simulada con una curva de "
        "carga típica construida a partir del consumo mensual; con una curva medida el resultado puede "
        "variar.</em></p>"
    )
    return section("Consumo y balance energético", body)


def _economic_section(data: TechnicalReportData) -> str:
    if data.economic_result is None:
        return ""
    result = data.economic_result
    cur = data.currency_symbol
    pairs = {
        "VAN": f"{cur} {result.npv:,.0f}",
        "TIR": f"{result.irr * 100:.1f} %" if result.irr is not None else "No se encontró (revisar flujos)",
        "Payback simple": f"{result.simple_payback_years:.1f} años" if result.simple_payback_years is not None else "No se recupera en el horizonte analizado",
        "Payback descontado": f"{result.discounted_payback_years:.1f} años" if result.discounted_payback_years is not None else "No se recupera en el horizonte analizado",
        "LCOE": f"{cur} {result.lcoe_per_kwh:,.2f} / kWh",
    }
    body = key_value_table(pairs)
    rows = [[year, f"{cur} {value:,.0f}"] for year, value in result.cash_flows.items()]
    body += "<h3>Flujo de caja</h3>" + data_table(["Año", "Flujo de caja"], rows)
    return section("Análisis económico-financiero", body)


def _compliance_section(data: TechnicalReportData) -> str:
    if not data.compliance_issues:
        return section(
            "Cumplimiento normativo",
            "<p>No se detectaron incumplimientos en las reglas evaluadas con los datos de diseño disponibles.</p>",
        )
    rows = [
        [
            issue.code,
            f'<span class="severity-{issue.severity}">{esc(issue.severity.upper())}</span>',
            issue.message,
        ]
        for issue in data.compliance_issues
    ]
    body = "<table class=\"data\"><thead><tr><th>Código</th><th>Severidad</th><th>Detalle</th></tr></thead><tbody>"
    body += "".join(
        f"<tr><td>{esc(code)}</td><td>{severity_html}</td><td>{esc(message)}</td></tr>"
        for code, severity_html, message in rows
    )
    body += "</tbody></table>"
    return section("Cumplimiento normativo", body)


def _bom_section(data: TechnicalReportData) -> str:
    if not data.bom_items:
        return ""
    cur = data.currency_symbol
    rows = [
        [
            item.category,
            item.description,
            f"{item.quantity:g}",
            item.unit,
            f"{cur} {item.unit_cost:,.2f}",
            f"{cur} {item.total_cost:,.2f}",
        ]
        for item in data.bom_items
    ]
    body = data_table(["Categoría", "Descripción", "Cantidad", "Unidad", "Costo unitario", "Costo total"], rows)
    body += f'<p><strong>Total: {cur} {total_bom_cost(data.bom_items):,.2f}</strong></p>'
    return section("Cómputo y presupuesto", body)


def _header_html(data: TechnicalReportData) -> str:
    logo = f'<img src="{esc(data.company.logo_data_uri)}" alt="logo"/>' if data.company.logo_data_uri else ""
    return (
        '<header class="report-header">'
        f"{logo}"
        f"<div><h1>{esc(data.company.name)}</h1>"
        f"<p>Memoria técnica — {esc(data.project.name)}</p></div>"
        "</header>"
    )


def _footer_html(data: TechnicalReportData) -> str:
    company = data.company
    contact = " · ".join(filter(None, [company.address, company.phone, company.email, company.website]))
    return f"<footer>{esc(contact)}</footer>" if contact else ""


def generate_technical_report_html(data: TechnicalReportData) -> str:
    body = (
        _header_html(data)
        + _project_summary_section(data)
        + _diagrams_section(data)
        + _datasheets_section(data)
        + _production_section(data)
        + _consumption_section(data)
        + _economic_section(data)
        + _compliance_section(data)
        + _bom_section(data)
        + _footer_html(data)
    )
    return html_document(f"Memoria técnica — {data.project.name}", body)
