"""Propuesta comercial para el cliente final: qué sistema se instala, cuánto
cuesta, cuánto ahorra, qué garantías tiene y en qué condiciones se vende.

A diferencia de la memoria técnica (para el profesional y la distribuidora),
acá el cliente ve el PRECIO DE VENTA (costo × (1 + margen)), nunca el
desglose de costos internos, y el recupero se calcula con ese precio."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.diagrams.charts import cashflow_chart_svg
from engine.financial.cash_flow import EconomicResult
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.models.project import Project
from engine.reports.company import CompanyProfile
from engine.reports.html_builder import esc
from engine.sizing.system import SystemSizing

GRID_EMISSION_FACTOR_KG_PER_KWH = 0.40
"""Emisiones evitadas por kWh generado: orden de magnitud del factor de
emisión de la red eléctrica argentina (~0,4 tCO₂/MWh)."""
CO2_PER_TREE_KG_YEAR = 22.0
"""CO₂ que absorbe un árbol adulto por año (valor de divulgación habitual)."""
CO2_PER_CAR_KM_KG = 0.12
"""Emisiones de un auto mediano a nafta por km recorrido."""

DEFAULT_INCLUDES = (
    "Paneles, inversor y estructura de montaje",
    "Cableado, protecciones y tablero",
    "Mano de obra de instalación y puesta en marcha",
    "Ingeniería y memoria técnica",
)
DEFAULT_EXCLUDES = (
    "Trámite y medidor bidireccional ante la distribuidora (se cotiza aparte)",
    "Refuerzos estructurales del techo, si hicieran falta",
)


def default_terms(installation_type: InstallationType) -> tuple[list[str], list[str]]:
    """(qué incluye, qué no incluye) para empezar: con baterías si las lleva, y sin trámites ante la
    distribuidora en un sistema aislado."""
    includes, excludes = list(DEFAULT_INCLUDES), list(DEFAULT_EXCLUDES)
    if installation_type in (InstallationType.OFF_GRID, InstallationType.HYBRID):
        includes[0] = "Paneles, inversor, baterías y estructura de montaje"
    if installation_type == InstallationType.OFF_GRID:
        del excludes[0]
    return includes, excludes


@dataclass
class ProposalTerms:
    margin: float = 0.25
    """Margen sobre el costo: precio = costo × (1 + margen)."""
    validity_days: int = 15
    payment_terms: str = "50 % de anticipo y 50 % al finalizar la instalación"
    installation_time: str = "15 días hábiles desde el anticipo"
    includes: list[str] = field(default_factory=lambda: list(DEFAULT_INCLUDES))
    excludes: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDES))
    warranty_panel_product_years: int = 12
    warranty_panel_performance_years: int = 25
    warranty_inverter_years: int = 5
    warranty_battery_years: int = 10
    warranty_installation_years: int = 1


@dataclass
class ProposalData:
    company: CompanyProfile
    project: Project
    client_name: str
    sizing: SystemSizing
    panel: PVModule
    inverter: Inverter
    annual_production_kwh: float
    """Producción del primer año (simulación horaria)."""
    lifetime_production_kwh: float
    """Producción total en la vida útil analizada (con degradación)."""
    price_local: float
    """Precio de venta en pesos (costo × (1 + margen))."""
    exchange_rate: float
    """Pesos por dólar, para mostrar el precio en US$."""
    economics: EconomicResult
    """Economía con el precio de venta y compra al contado."""
    terms: ProposalTerms
    annual_consumption_kwh: float | None = None
    """Consumo anual del cliente, para decir qué parte genera el sistema."""
    self_sufficiency: float | None = None
    """Parte del consumo que cubre el sistema hora a hora (0 a 1); en un aislado es la que vale."""
    battery: Battery | None = None
    issue_date: dt.date = field(default_factory=dt.date.today)
    climate_is_estimate: bool = False
    installation_svg: str | None = None
    """Vista 3D de la instalación (engine.diagrams.installation_3d)."""

    @property
    def number(self) -> str:
        return f"{self.issue_date:%Y%m%d}-{self.project.id.hex[:4].upper()}"

    @property
    def price_usd(self) -> float:
        return self.price_local / self.exchange_rate if self.exchange_rate > 0 else 0.0

    @property
    def lifetime_years(self) -> int:
        return max(0, len(self.economics.cash_flows) - 1)

    @property
    def first_year_benefit(self) -> float:
        flows = self.economics.cash_flows
        return float(flows.iloc[1]) if len(flows) > 1 else 0.0

    @property
    def lifetime_benefit(self) -> float:
        return float(self.economics.cash_flows.iloc[1:].sum())


def _pretty(name: str) -> str:
    return name.replace("_", " ").strip()


def _years(n: int) -> str:
    return f"{n} año" if n == 1 else f"{n} años"


_STYLE = """
:root { --ink:#1c2733; --muted:#5d6b78; --line:#dde3e8; --navy:#2f4a6b; --sun:#d98a1c; --soft:#f4f6f8; --ok:#2c7a4b; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, Helvetica, sans-serif; color: var(--ink); margin: 0; line-height: 1.45; font-size: 14px; }
.page { max-width: 820px; margin: 0 auto; padding: 32px 36px; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; border-bottom: 4px solid var(--sun); padding-bottom: 16px; }
header img { height: 52px; width: auto; max-width: 260px; object-fit: contain; }
.company { font-size: 12px; color: var(--muted); text-align: right; }
.company b { color: var(--ink); font-size: 14px; }
.title { margin: 28px 0 6px; }
.title h1 { font-size: 26px; margin: 0; color: var(--navy); }
.meta { display: flex; flex-wrap: wrap; gap: 6px 22px; color: var(--muted); font-size: 13px; }
.meta b { color: var(--ink); font-weight: 600; }
h2 { font-size: 17px; color: var(--navy); margin: 30px 0 10px; padding-bottom: 4px; border-bottom: 1px solid var(--line); }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 18px; }
.tile { background: var(--soft); border-radius: 8px; padding: 12px 14px; }
.tile .v { font-size: 22px; font-weight: 700; color: var(--navy); }
.tile .l { font-size: 12px; color: var(--muted); }
.price { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 18px; background: var(--navy); color: #fff; border-radius: 10px; padding: 18px 22px; }
.price .usd { font-size: 30px; font-weight: 700; }
.price .ars { font-size: 15px; opacity: .9; }
.price .note { flex-basis: 100%; font-size: 12px; opacity: .85; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 24px; }
.kv { display: flex; justify-content: space-between; gap: 12px; border-bottom: 1px dotted var(--line); padding: 5px 0; }
.kv span:last-child { font-weight: 600; text-align: right; }
.good { color: var(--ok); }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--line); font-size: 13px; vertical-align: top; }
th { font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
td.n { text-align: right; white-space: nowrap; }
.chart svg, .view svg { width: 100%; height: auto; }
.view svg { border-radius: 10px; }
ul { margin: 4px 0; padding-left: 18px; }
.small { font-size: 12px; color: var(--muted); }
.warn { border-left: 3px solid var(--sun); background: #fdf3e4; padding: 8px 12px; font-size: 12px; margin-top: 12px; }
footer { margin-top: 32px; padding-top: 12px; border-top: 1px solid var(--line); font-size: 11px; color: var(--muted); display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
section, .tiles, .price, table, .chart { page-break-inside: avoid; break-inside: avoid; }
h2 { page-break-after: avoid; break-after: avoid; }
@page { size: A4; margin: 12mm; }
@media print { .page { padding: 0; } }
"""


def _header(data: ProposalData) -> str:
    c = data.company
    logo = f'<img src="{esc(c.logo_data_uri)}" alt="{esc(c.name)}"/>' if c.logo_data_uri else f"<b>{esc(c.name)}</b>"
    lines = [f"<b>{esc(c.name)}</b>"] + [esc(x) for x in (c.address, c.phone, c.email, c.website) if x]
    return f'<header><div>{logo}</div><div class="company">{"<br>".join(lines)}</div></header>'


def _title(data: ProposalData) -> str:
    valid_until = data.issue_date + dt.timedelta(days=data.terms.validity_days)
    client = data.client_name or data.project.client_name or "—"
    return (
        '<div class="title"><h1>Propuesta de instalación solar</h1></div>'
        '<div class="meta">'
        f"<span>Cliente: <b>{esc(client)}</b></span>"
        f"<span>Ubicación: <b>{esc(data.project.site.name)}</b></span>"
        f"<span>Propuesta N.º <b>{esc(data.number)}</b></span>"
        f"<span>Fecha: <b>{data.issue_date:%d/%m/%Y}</b></span>"
        f"<span>Válida hasta: <b>{valid_until:%d/%m/%Y}</b></span>"
        "</div>"
    )


def _tiles(data: ProposalData) -> str:
    payback = data.economics.simple_payback_years
    tiles = [
        (f"{num(data.sizing.array_kwp, 2)} kWp", f"{data.sizing.n_panels} paneles solares"),
        (f"{num(data.annual_production_kwh)} kWh", "energía generada por año"),
    ]
    if data.project.installation_type == InstallationType.OFF_GRID and data.self_sufficiency is not None:
        tiles.append((f"{num(data.self_sufficiency * 100)} %", "de tu consumo anual, abastecido por el sistema"))
    elif data.annual_consumption_kwh:
        share = min(1.0, data.annual_production_kwh / data.annual_consumption_kwh)
        tiles.append((f"{num(share * 100)} %", "de tu consumo anual, generado por el sol"))
    else:
        tiles.append((f"{num(data.annual_production_kwh / 12)} kWh", "por mes, en promedio"))
    tiles.append((
        f"{num(payback, 1)} años" if payback is not None else "—",
        "para recuperar la inversión" if payback is not None else "no se recupera en el período analizado",
    ))
    body = "".join(f'<div class="tile"><div class="v">{esc(v)}</div><div class="l">{esc(lbl)}</div></div>' for v, lbl in tiles)
    return f'<div class="tiles">{body}</div>'


def _installation(data: ProposalData) -> str:
    if not data.installation_svg:
        return ""
    return f'<section><h2>Así va a quedar</h2><div class="view">{data.installation_svg}</div></section>'


def _price(data: ProposalData) -> str:
    return (
        "<section><h2>Inversión</h2>"
        '<div class="price">'
        f'<span class="usd">US$ {num(data.price_usd)}</span>'
        f'<span class="ars">≈ $ {num(data.price_local)}</span>'
        f'<span class="note">Precio final de la instalación llave en mano. Equivalente en pesos al tipo de cambio de '
        f"$ {num(data.exchange_rate)} por dólar del {data.issue_date:%d/%m/%Y}.</span>"
        "</div></section>"
    )


def _savings_note(data: ProposalData) -> str:
    if data.project.installation_type == InstallationType.OFF_GRID:
        saving = "El ahorro es lo que dejás de gastar en generar esa energía de otra forma"
    else:
        saving = (
            "El ahorro es lo que dejás de pagar en la factura de luz (y lo que te paguen por la energía que inyectes, "
            "si corresponde)"
        )
    return (
        f"{saving}, menos el mantenimiento. Se calcula con el precio actual de la energía y su actualización anual "
        "estimada, para una compra al contado."
    )


def _savings(data: ProposalData) -> str:
    econ = data.economics
    years = [int(y) for y in econ.cash_flows.index]
    flows = [float(v) for v in econ.cash_flows.to_list()]
    cumulative, acc = [], 0.0
    for v in flows:
        acc += v
        cumulative.append(acc)
    payback = econ.simple_payback_years
    rows = [
        ("Ahorro neto el primer año", f"$ {num(data.first_year_benefit)}"),
        ("Por mes, en promedio", f"$ {num(data.first_year_benefit / 12)}"),
        (f"Ahorro neto en {_years(data.lifetime_years)}", f"$ {num(data.lifetime_benefit)}"),
        ("Recupero de la inversión", f"{num(payback, 1)} años" if payback is not None else "no se recupera"),
    ]
    kv = "".join(f'<div class="kv"><span>{esc(a)}</span><span class="good">{esc(b)}</span></div>' for a, b in rows)
    if payback is None:
        kv = kv.replace('<span class="good">no se recupera', "<span>no se recupera")
    chart = cashflow_chart_svg(years, flows, cumulative, title="Ahorro acumulado (la línea cruza el cero al recuperar la inversión)")
    return (
        "<section><h2>Tu ahorro</h2>"
        f'<div class="two"><div>{kv}</div><div class="small">{_savings_note(data)}</div></div>'
        f'<div class="chart">{chart}</div></section>'
    )


def _equipment(data: ProposalData) -> str:
    t = data.terms
    panel_warranty = (
        f"{_years(t.warranty_panel_product_years)} de producto · "
        f"{_years(t.warranty_panel_performance_years)} de rendimiento"
    )
    rows = [
        ("Paneles solares", _pretty(data.panel.manufacturer + " " + data.panel.name),
         f"{data.sizing.n_panels} × {num(data.panel.stc_power_w)} W", panel_warranty),
        ("Inversor", _pretty(data.inverter.manufacturer + " " + data.inverter.name),
         f"{data.sizing.n_inverters} × {num(data.inverter.pac_max_w / 1000, 1)} kW", _years(t.warranty_inverter_years)),
    ]
    if data.battery is not None and data.sizing.n_batteries:
        rows.append(("Baterías", _pretty(data.battery.manufacturer + " " + data.battery.name),
                     f"{data.sizing.n_batteries} × {num(data.battery.nominal_capacity_kwh, 1)} kWh",
                     _years(t.warranty_battery_years)))
    rows.append(("Instalación", "Mano de obra, estructura, cableado y protecciones", "—",
                 _years(t.warranty_installation_years)))
    body = "".join(
        f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td class='n'>{esc(c)}</td><td>{esc(d)}</td></tr>" for a, b, c, d in rows
    )
    return (
        "<section><h2>Equipos y garantías</h2><table><thead><tr><th>Componente</th><th>Marca y modelo</th>"
        f"<th>Cantidad</th><th>Garantía</th></tr></thead><tbody>{body}</tbody></table></section>"
    )


def _environment(data: ProposalData) -> str:
    co2_year_kg = data.annual_production_kwh * GRID_EMISSION_FACTOR_KG_PER_KWH
    co2_life_t = data.lifetime_production_kwh * GRID_EMISSION_FACTOR_KG_PER_KWH / 1000
    rows = [
        ("CO₂ evitado por año", f"{num(co2_year_kg / 1000, 1)} t"),
        (f"CO₂ evitado en {_years(data.lifetime_years)}", f"{num(co2_life_t)} t"),
        ("Equivale a plantar", f"{num(co2_year_kg / CO2_PER_TREE_KG_YEAR)} árboles"),
        ("O a dejar de recorrer en auto", f"{num(co2_year_kg / CO2_PER_CAR_KM_KG)} km por año"),
    ]
    kv = "".join(f'<div class="kv"><span>{esc(a)}</span><span>{esc(b)}</span></div>' for a, b in rows)
    return (
        f'<section><h2>Impacto ambiental</h2><div class="two">{kv}</div>'
        f'<p class="small">Estimado con un factor de emisión de la red de {num(GRID_EMISSION_FACTOR_KG_PER_KWH, 1)} kg '
        f"de CO₂ por kWh, {num(CO2_PER_TREE_KG_YEAR)} kg de CO₂ por árbol por año y {num(CO2_PER_CAR_KM_KG, 2)} kg por "
        "km en auto. Valores orientativos.</p></section>"
    )


def _conditions(data: ProposalData) -> str:
    t = data.terms
    includes = "".join(f"<li>{esc(x)}</li>" for x in t.includes if x.strip())
    excludes = "".join(f"<li>{esc(x)}</li>" for x in t.excludes if x.strip())
    rows = [
        ("Validez de la oferta", f"{t.validity_days} días"),
        ("Forma de pago", t.payment_terms),
        ("Plazo de instalación", t.installation_time),
    ]
    kv = "".join(f'<div class="kv"><span>{esc(a)}</span><span>{esc(b)}</span></div>' for a, b in rows if b)
    lists = ""
    if includes or excludes:
        lists = (
            '<div class="two" style="margin-top:10px">'
            + (f"<div><b>Incluye</b><ul>{includes}</ul></div>" if includes else "<div></div>")
            + (f"<div><b>No incluye</b><ul>{excludes}</ul></div>" if excludes else "")
            + "</div>"
        )
    return f"<section><h2>Condiciones comerciales</h2>{kv}{lists}</section>"


def _footer(data: ProposalData) -> str:
    c = data.company
    left = " · ".join(filter(None, [c.name, f"CUIT {c.tax_id}" if c.tax_id else ""]))
    right = c.professional or ""
    note = (
        "La producción y el ahorro son estimaciones con datos climáticos de un año típico del sitio; los valores "
        "reales dependen del clima de cada año, de las sombras y de cómo se use la energía."
    )
    warn = (
        '<div class="warn">Atención: esta propuesta se calculó con un clima estimado (sin datos satelitales del '
        "sitio). Revisá la producción antes de enviarla.</div>"
        if data.climate_is_estimate else ""
    )
    return f'{warn}<p class="small">{esc(note)}</p><footer><span>{esc(left)}</span><span>{esc(right)}</span></footer>'


def generate_proposal_html(data: ProposalData) -> str:
    body = (
        '<div class="page">'
        + _header(data) + _title(data) + _tiles(data) + _installation(data) + _price(data) + _savings(data)
        + _equipment(data) + _environment(data) + _conditions(data) + _footer(data)
        + "</div>"
    )
    return (
        "<!DOCTYPE html>"
        f'<html lang="es"><head><meta charset="utf-8"><title>Propuesta {esc(data.number)} — {esc(data.project.name)}</title>'
        f"<style>{_STYLE}</style></head><body>{body}</body></html>"
    )
