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
from datetime import date

import pandas as pd

from engine.consumption.load_profile import EnergyBalance
from engine.diagrams.charts import (
    MONTH_LABELS,
    bar_chart_svg,
    cashflow_chart_svg,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.financial.cash_flow import EconomicResult
from engine.financial.costs import CapexBreakdown
from engine.formatting import num
from engine.models.project import Project
from engine.regulations.base import ComplianceIssue
from engine.reports.bom import BOMItem, total_bom_cost
from engine.reports.company import CompanyProfile
from engine.reports.html_builder import data_table, esc, html_document, key_value_table, section
from engine.reports.summaries import CABLE_HEADERS, INSTALLATION_LABELS, PROTECTION_HEADERS
from engine.simulation.performance import AnnualProductionSummary
from engine.sizing.calc_steps import CalcMethod, CalcStep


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
    installation_3d_svg: str | None = None

    production_summary: AnnualProductionSummary | None = None
    multi_year_production_kwh: pd.Series | None = None

    energy_balance: EnergyBalance | None = None
    consumption_source: str = ""
    economic_result: EconomicResult | None = None
    currency_symbol: str = "$"

    compliance_issues: list[ComplianceIssue] = field(default_factory=list)
    bom_items: list[BOMItem] = field(default_factory=list)

    system_rows: dict[str, str] | None = None
    """Resumen del sistema (tipo, inversores, baterías, relación DC/AC, notas)."""
    daily_profile_kw: dict[str, list[float]] | None = None
    """Día típico: serie -> 24 valores horarios [kW] (p. ej. consumo, producción)."""
    production_heatmap_kwh: list[list[float]] | None = None
    """Producción AC 12 meses x 24 horas [kWh por hora de un día típico]."""
    capex: CapexBreakdown | None = None
    tariff_rows: dict[str, str] | None = None
    economic_assumptions: dict[str, str] | None = None
    cable_rows: list[list[str]] | None = None
    protection_rows: list[list[str]] | None = None
    electrical_inputs: dict[str, str] | None = None
    electrical_warnings: list[str] = field(default_factory=list)
    loss_rows: list[list[str]] | None = None
    sun_path_svg: str | None = None
    """Recorrido del sol con los obstáculos cercanos (solo si se cargaron obstáculos)."""
    weather_source: str = ""
    """Origen de los datos climáticos de la simulación (p. ej. PVGIS TMY)."""
    weather_warning: str = ""
    """Advertencia si el clima es una estimación de respaldo (sin conexión)."""
    report_date: date | None = None
    """Fecha de emisión de la memoria (por defecto, hoy)."""
    calc_methods: list[CalcMethod] = field(default_factory=list)
    """Métodos y criterios de cálculo usados (ver `engine.sizing.calc_steps`)."""
    calc_steps: list[CalcStep] = field(default_factory=list)
    """Dimensionamiento paso a paso: fórmula, valores y resultado."""


CALC_STEP_HEADERS = ["Paso", "Fórmula", "Valores", "Resultado"]
CALC_METHOD_HEADERS = ["Aspecto", "Método o criterio", "Detalle"]


def calc_step_rows(steps: list[CalcStep]) -> list[list[str]]:
    """Filas de la tabla del paso a paso (la nota, si hay, va debajo del título)."""
    return [
        [f"{i}. {s.title}" + (f" ({s.note})" if s.note else ""), s.formula, s.substitution, s.result]
        for i, s in enumerate(steps, start=1)
    ]


def calc_method_rows(methods: list[CalcMethod]) -> list[list[str]]:
    return [[m.aspect, m.method, m.detail] for m in methods]


def _project_summary_section(data: TechnicalReportData) -> str:
    project = data.project
    pairs = {
        "Proyecto": project.name,
        "Cliente": project.client_name or "—",
        "Tipo de instalación": INSTALLATION_LABELS.get(project.installation_type, project.installation_type.value),
        "Sitio": project.site.name,
        "Ubicación": f"{project.site.latitude:.4f}, {project.site.longitude:.4f}",
        "País": project.site.country.value,
        "Fecha de emisión": (data.report_date or date.today()).strftime("%d/%m/%Y"),  # noqa: DTZ011
        "Proyecto creado el": project.created_at.strftime("%d/%m/%Y"),
        "Potencia instalada": f"{num(data.array_kwp, 2)} kWp",
        "Cantidad de paneles": str(data.n_panels),
    }
    return section("Datos del proyecto", key_value_table(pairs))


def _chart(svg: str, caption: str = "") -> str:
    cap = f'<p class="note">{esc(caption)}</p>' if caption else ""
    return f'<div class="chart">{svg}{cap}</div>'


def _system_section(data: TechnicalReportData) -> str:
    if not data.system_rows:
        return ""
    return section("Resumen del sistema", key_value_table(data.system_rows))


def _calculation_section(data: TechnicalReportData) -> str:
    blocks = []
    if data.calc_methods:
        blocks.append("<h3>Métodos y criterios de cálculo</h3>"
                      + data_table(CALC_METHOD_HEADERS, calc_method_rows(data.calc_methods)))
    if data.calc_steps:
        blocks.append("<h3>Dimensionamiento paso a paso</h3>"
                      + data_table(CALC_STEP_HEADERS, calc_step_rows(data.calc_steps)))
    if not blocks:
        return ""
    return section("Bases y procedimiento de cálculo", "".join(blocks))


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
    if data.installation_3d_svg:
        blocks.append(f'<h3>Vista de la instalación</h3><div class="diagram">{data.installation_3d_svg}</div>')
    if data.panel_layout_svg:
        blocks.append(f'<h3>Plano del arreglo</h3><div class="diagram">{data.panel_layout_svg}</div>')
    if data.single_line_diagram_svg:
        blocks.append(f'<h3>Diagrama unifilar</h3><div class="diagram">{data.single_line_diagram_svg}</div>')
    if not blocks:
        return ""
    return section("Diagramas", "".join(blocks))


def _production_section(data: TechnicalReportData) -> str:
    if data.production_summary is None:
        return ""
    summary = data.production_summary
    pairs = {
        "Datos climáticos": data.weather_source or "—",
        "Producción anual estimada (año 1)": f"{num(summary.total_ac_energy_kwh)} kWh",
        "Producción específica": f"{num(summary.specific_yield_kwh_per_kwp)} kWh/kWp",
        "Performance Ratio": f"{num(summary.performance_ratio * 100, 1)} %",
        "Factor de capacidad": f"{num(summary.capacity_factor * 100, 1)} %",
    }
    body = key_value_table(pairs)
    if data.weather_warning:
        body += f'<p class="severity-warning">{esc(data.weather_warning)}</p>'
    if data.energy_balance is not None:
        monthly = data.energy_balance.monthly["production"].round(0).tolist()
        body += "<h3>Producción mensual</h3>" + _chart(
            bar_chart_svg(MONTH_LABELS, [("Producción solar", monthly)], unit="kWh")
        )
    if data.production_heatmap_kwh:
        body += "<h3>Producción por mes y hora del día</h3>" + _chart(
            heatmap_svg(data.production_heatmap_kwh, MONTH_LABELS, [f"{h} h" for h in range(24)], unit="kWh/h"),
            "Energía AC producida en cada hora de un día típico de cada mes (hora local).",
        )
    if data.loss_rows:
        body += "<h3>Pérdidas consideradas</h3>" + data_table(["Concepto", "Valor", "Efecto"], data.loss_rows)
    if data.sun_path_svg:
        body += "<h3>Recorrido del sol y obstáculos cercanos</h3>" + _chart(
            data.sun_path_svg, "Donde una curva pasa por detrás de un obstáculo, ese día y a esa hora el sol queda tapado."
        )
    if data.multi_year_production_kwh is not None:
        years = [int(y) for y in data.multi_year_production_kwh.index]
        values = [float(v) for v in data.multi_year_production_kwh.to_list()]
        body += "<h3>Producción proyectada</h3>" + _chart(
            line_chart_svg([str(y) for y in years], [("Producción anual", values)], unit="kWh", label_every=max(1, len(years) // 12))
        )
        rows = [[year, f"{num(value)}"] for year, value in zip(years, values, strict=True)]
        body += data_table(["Año", "Producción (kWh)"], rows)
    return section("Producción energética", body)


_MONTHS_ES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _consumption_section(data: TechnicalReportData) -> str:
    balance = data.energy_balance
    if balance is None:
        return ""
    pairs = {
        "Consumo anual": f"{num(balance.consumption_kwh)} kWh",
        "Producción solar anual": f"{num(balance.production_kwh)} kWh",
        "Autoconsumo": f"{num(balance.self_consumed_kwh)} kWh ({num(balance.self_consumption_ratio * 100)} % de lo producido)",
        "Autosuficiencia": f"{num(balance.self_sufficiency_ratio * 100)} % del consumo cubierto por el sistema",
        "Excedente exportado": f"{num(balance.exported_kwh)} kWh",
        "Energía comprada a la red": f"{num(balance.imported_kwh)} kWh",
    }
    if data.consumption_source:
        pairs = {"Origen del consumo": data.consumption_source, **pairs}
    rows = [
        [
            _MONTHS_ES[month - 1],
            f"{num(row.consumption)}",
            f"{num(row.production)}",
            f"{num(row.self_consumed)}",
            f"{num(row.exported)}",
            f"{num(row.imported)}",
        ]
        for month, row in balance.monthly.iterrows()
    ]
    body = key_value_table(pairs)
    body += "<h3>Consumo y producción por mes</h3>" + _chart(
        bar_chart_svg(
            MONTH_LABELS,
            [("Consumo", balance.monthly["consumption"].round(0).tolist()),
             ("Producción solar", balance.monthly["production"].round(0).tolist())],
            unit="kWh",
        )
    )
    body += "<h3>Destino de la energía solar y origen del consumo</h3>" + _chart(
        stacked_bar_svg([("Autoconsumo", balance.self_consumed_kwh), ("Excedente", balance.exported_kwh)], unit="kWh"),
    ) + _chart(
        stacked_bar_svg([("Cubierto por solar", balance.self_consumed_kwh), ("Comprado a la red", balance.imported_kwh)], unit="kWh"),
    )
    if data.daily_profile_kw:
        body += "<h3>Día típico</h3>" + _chart(
            line_chart_svg(
                [f"{h} h" for h in range(24)], list(data.daily_profile_kw.items()), unit="kW", label_every=3
            ),
            "Promedio anual por hora del día (hora local).",
        )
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
        "VAN": f"{cur} {num(result.npv)}",
        "TIR": f"{num(result.irr * 100, 1)} %" if result.irr is not None else "No se encontró (revisar flujos)",
        "Payback simple": f"{num(result.simple_payback_years, 1)} años" if result.simple_payback_years is not None else "No se recupera en el horizonte analizado",
        "Payback descontado": f"{num(result.discounted_payback_years, 1)} años" if result.discounted_payback_years is not None else "No se recupera en el horizonte analizado",
        "LCOE": f"{cur} {num(result.lcoe_per_kwh, 2)} / kWh",
    }
    body = ""
    if data.economic_assumptions:
        body += "<h3>Supuestos</h3>" + key_value_table(data.economic_assumptions)
    if data.tariff_rows:
        body += "<h3>Tarifa</h3>" + key_value_table(data.tariff_rows)
    if data.capex is not None and data.capex.total > 0:
        from dataclasses import fields

        labels = {
            "modules": "Módulos", "inverters": "Inversores", "batteries": "Baterías", "structure": "Estructura", "electrical_bos": "BOS eléctrico",
            "installation_labor": "Mano de obra", "engineering": "Ingeniería", "other": "Otros",
        }
        parts = [(labels.get(f.name, f.name), getattr(data.capex, f.name)) for f in fields(data.capex) if getattr(data.capex, f.name) > 0]
        body += "<h3>Inversión (CAPEX)</h3>" + _chart(stacked_bar_svg(parts, unit=cur)) + data_table(
            ["Rubro", "Monto", "%"],
            [[n, f"{cur} {num(v)}", f"{num(v / data.capex.total * 100)} %"] for n, v in parts]
            + [["Total", f"{cur} {num(data.capex.total)}", "100 %"]],
        )
    body += "<h3>Indicadores</h3>" + key_value_table(pairs)
    years = [int(y) for y in result.cash_flows.index]
    flows = [float(v) for v in result.cash_flows.to_list()]
    cumulative, acc = [], 0.0
    for v in flows:
        acc += v
        cumulative.append(acc)
    body += "<h3>Flujo de caja</h3>" + _chart(cashflow_chart_svg(years, flows, cumulative, currency=cur))
    rows = [[y, f"{cur} {num(v)}", f"{cur} {num(c)}"] for y, v, c in zip(years, flows, cumulative, strict=True)]
    body += data_table(["Año", "Flujo de caja", "Acumulado"], rows)
    return section("Análisis económico-financiero", body)


def _electrical_section(data: TechnicalReportData) -> str:
    if not data.cable_rows:
        return ""
    body = ""
    if data.electrical_inputs:
        body += key_value_table(data.electrical_inputs)
    body += "<h3>Cables</h3>" + data_table(CABLE_HEADERS, data.cable_rows)
    if data.protection_rows:
        body += "<h3>Protecciones</h3>" + data_table(PROTECTION_HEADERS, data.protection_rows)
    for warning in data.electrical_warnings:
        body += f'<p class="severity-warning">{esc(warning)}</p>'
    body += (
        '<p class="note">Predimensionado según IEC 62548 / IEC 60364-7-712 (AEA 90364-7-712): cable DC a 1,25 × Isc '
        "y caída a Imp; cable AC con Ib ≤ In ≤ Iz (IEC 60364-5-52, método B1). El plano eléctrico definitivo lo "
        "firma un profesional matriculado con los recorridos y la canalización reales.</p>"
    )
    return section("Cables y protecciones", body)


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
            f"{cur} {num(item.unit_cost, 2)}",
            f"{cur} {num(item.total_cost, 2)}",
        ]
        for item in data.bom_items
    ]
    body = data_table(["Categoría", "Descripción", "Cantidad", "Unidad", "Costo unitario", "Costo total"], rows)
    body += f'<p><strong>Total: {cur} {num(total_bom_cost(data.bom_items), 2)}</strong></p>'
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
        + _system_section(data)
        + _calculation_section(data)
        + _diagrams_section(data)
        + _datasheets_section(data)
        + _production_section(data)
        + _consumption_section(data)
        + _economic_section(data)
        + _electrical_section(data)
        + _compliance_section(data)
        + _bom_section(data)
        + _footer_html(data)
    )
    return html_document(f"Memoria técnica — {data.project.name}", body)
