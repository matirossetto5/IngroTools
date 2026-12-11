"""Propuesta para el cliente armada con el asistente rápido: una página clara
con la opción elegida (potencia, inversión, ahorro y repago), la comparación
con las otras dos opciones y las condiciones comerciales.

Comparte estilo y condiciones con la propuesta comercial completa
(`engine.reports.proposal`), pero no necesita equipos de catálogo: es una
estimación previa a la visita técnica y así lo dice el documento."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from engine.diagrams.charts import MONTH_LABELS, cashflow_chart_svg, line_chart_svg
from engine.formatting import num
from engine.quick.quote import QuickOffer, QuickQuote
from engine.reports.company import CompanyProfile
from engine.reports.html_builder import esc
from engine.reports.proposal import (
    _STYLE,
    CO2_PER_CAR_KM_KG,
    CO2_PER_TREE_KG_YEAR,
    GRID_EMISSION_FACTOR_KG_PER_KWH,
    ProposalTerms,
    _dec,
    _money,
    _years,
)

VISIT_NOTE = (
    "Estimación preliminar con datos del sitio y de tu factura. El diseño y el precio finales se confirman "
    "después de una visita técnica al lugar."
)


@dataclass
class QuickProposalData:
    company: CompanyProfile
    quote: QuickQuote
    offer: QuickOffer
    client_name: str
    site_name: str
    terms: ProposalTerms = field(default_factory=ProposalTerms)
    issue_date: dt.date = field(default_factory=dt.date.today)
    number_suffix: str = "0001"

    @property
    def number(self) -> str:
        return f"{self.issue_date:%Y%m%d}-{self.number_suffix}"

    @property
    def lifetime_years(self) -> int:
        return max(0, len(self.offer.cash_flows) - 1)


def _header(d: QuickProposalData) -> str:
    c = d.company
    logo = f'<img src="{esc(c.logo_data_uri)}" alt="{esc(c.name)}"/>' if c.logo_data_uri else f"<b>{esc(c.name)}</b>"
    lines = [f"<b>{esc(c.name)}</b>"] + [esc(x) for x in (c.address, c.phone, c.email, c.website) if x]
    return f'<header><div>{logo}</div><div class="company">{"<br>".join(lines)}</div></header>'


def _title(d: QuickProposalData) -> str:
    valid_until = d.issue_date + dt.timedelta(days=d.terms.validity_days)
    return (
        '<div class="title"><h1>Propuesta de energía solar</h1></div><div class="meta">'
        f"<span>Cliente: <b>{esc(d.client_name or '—')}</b></span>"
        f"<span>Ubicación: <b>{esc(d.site_name)}</b></span>"
        f"<span>Propuesta N.º <b>{esc(d.number)}</b></span>"
        f"<span>Fecha: <b>{d.issue_date:%d/%m/%Y}</b></span>"
        f"<span>Válida hasta: <b>{valid_until:%d/%m/%Y}</b></span></div>"
    )


def _tiles(d: QuickProposalData) -> str:
    o = d.offer
    tiles = [
        (f"{_dec(o.array_kwp, 2)} kWp", f"{o.n_panels} paneles solares"),
        (f"{_money(o.annual_production_kwh)} kWh", "energía generada por año"),
        (f"{num(o.coverage * 100)} %", "de tu consumo anual, generado por el sol"),
        (
            f"{_dec(o.payback_years, 1)} años" if o.payback_years is not None else "—",
            "para recuperar la inversión" if o.payback_years is not None else "no se recupera en 25 años",
        ),
    ]
    body = "".join(f'<div class="tile"><div class="v">{esc(v)}</div><div class="l">{esc(t)}</div></div>' for v, t in tiles)
    return f'<div class="tiles">{body}</div>'


def _price(d: QuickProposalData) -> str:
    o, a = d.offer, d.quote.assumptions
    return (
        "<section><h2>Inversión estimada</h2>"
        f'<div class="price"><span class="usd">US$ {_money(o.capex_usd)}</span>'
        f'<span class="ars">≈ $ {_money(o.capex_ars)}</span>'
        f'<span class="note">Instalación llave en mano, estimada al dólar de $ {_money(a.usd_rate)} del '
        f"{d.issue_date:%d/%m/%Y}. El precio final se confirma tras la visita técnica.</span></div></section>"
    )


def _savings(d: QuickProposalData) -> str:
    o = d.offer
    flows = o.cash_flows
    years = list(range(len(flows)))
    cumulative, acc = [], 0.0
    for v in flows:
        acc += v
        cumulative.append(acc)
    rows = [
        ("Ahorro el primer año", f"$ {_money(o.annual_saving_ars)}"),
        ("Por mes, en promedio", f"$ {_money(o.monthly_saving_ars)}"),
        (f"Ahorro neto en {_years(d.lifetime_years)}", f"$ {_money(o.saving_over_life_ars)}"),
        ("Recupero de la inversión", f"{_dec(o.payback_years, 1)} años" if o.payback_years is not None else "no se recupera"),
    ]
    kv = "".join(f'<div class="kv"><span>{esc(a)}</span><span class="good">{esc(b)}</span></div>' for a, b in rows)
    chart = (
        cashflow_chart_svg(years, flows, cumulative, title="Ahorro acumulado (cruza el cero al recuperar la inversión)")
        if len(flows) > 1 else ""
    )
    return (
        "<section><h2>Tu ahorro</h2>"
        f'<div class="two"><div>{kv}</div><div class="small">Es lo que dejás de pagar en la factura de luz (y lo '
        "que te reconozcan por la energía que inyectes), menos el mantenimiento. Está calculado con la tarifa de hoy, "
        "sin aumentos ni inflación, para una compra al contado.</div></div>"
        f'<div class="chart">{chart}</div></section>'
    )


def _monthly(d: QuickProposalData) -> str:
    quote, offer = d.quote, d.offer
    if not offer.monthly_production_kwh or not quote.monthly_consumption_kwh:
        return ""
    chart = line_chart_svg(
        MONTH_LABELS,
        [("Tu consumo", quote.monthly_consumption_kwh), ("Lo que generan los paneles", offer.monthly_production_kwh)],
        title="Consumo y generación, mes a mes", unit="kWh",
    )
    note = (
        "Los paneles generan más en verano y menos en invierno. El consumo mostrado sale de tus facturas."
        if quote.seasonal else
        "Los paneles generan más en verano y menos en invierno. El consumo se repartió parejo a lo largo del año."
    )
    return f'<section><h2>Mes a mes</h2><div class="chart">{chart}</div><p class="small">{esc(note)}</p></section>'


def _options(d: QuickProposalData) -> str:
    rows = []
    for o in d.quote.offers:
        chosen = o.name == d.offer.name
        payback = f"{_dec(o.payback_years, 1)} años" if o.payback_years is not None else "—"
        mark = " ✔ elegida" if chosen else ""
        style = ' style="background:#f4f6f8;font-weight:600"' if chosen else ""
        rows.append(
            f"<tr{style}><td>{esc(o.name + mark)}</td><td class='n'>{o.n_panels} ({_dec(o.array_kwp, 1)} kWp)</td>"
            f"<td class='n'>{num(o.coverage * 100)} %</td><td class='n'>US$ {_money(o.capex_usd)}</td>"
            f"<td class='n'>$ {_money(o.monthly_saving_ars)}</td><td class='n'>{payback}</td></tr>"
        )
    return (
        "<section><h2>Comparación de opciones</h2><table><thead><tr><th>Opción</th><th>Paneles</th>"
        "<th>Genera</th><th>Inversión</th><th>Ahorro por mes</th><th>Se paga en</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def _environment(d: QuickProposalData) -> str:
    kg = d.offer.annual_production_kwh * GRID_EMISSION_FACTOR_KG_PER_KWH
    rows = [
        ("CO₂ evitado por año", f"{_dec(kg / 1000, 1)} t"),
        ("Equivale a plantar", f"{_money(kg / CO2_PER_TREE_KG_YEAR)} árboles"),
        ("O a dejar de recorrer en auto", f"{_money(kg / CO2_PER_CAR_KM_KG)} km por año"),
    ]
    kv = "".join(f'<div class="kv"><span>{esc(a)}</span><span>{esc(b)}</span></div>' for a, b in rows)
    return f'<section><h2>Impacto ambiental</h2><div class="two">{kv}</div></section>'


def _conditions(d: QuickProposalData) -> str:
    t = d.terms
    kv = "".join(
        f'<div class="kv"><span>{esc(a)}</span><span>{esc(b)}</span></div>'
        for a, b in (
            ("Validez de la oferta", f"{t.validity_days} días"),
            ("Forma de pago", t.payment_terms),
            ("Plazo de instalación", t.installation_time),
        ) if b
    )
    inc = "".join(f"<li>{esc(x)}</li>" for x in t.includes if x.strip())
    exc = "".join(f"<li>{esc(x)}</li>" for x in t.excludes if x.strip())
    lists = (
        '<div class="two" style="margin-top:10px">'
        + (f"<div><b>Incluye</b><ul>{inc}</ul></div>" if inc else "<div></div>")
        + (f"<div><b>No incluye</b><ul>{exc}</ul></div>" if exc else "")
        + "</div>"
    ) if inc or exc else ""
    return f"<section><h2>Condiciones comerciales</h2>{kv}{lists}</section>"


def _footer(d: QuickProposalData) -> str:
    c = d.company
    left = " · ".join(filter(None, [c.name, f"CUIT {c.tax_id}" if c.tax_id else ""]))
    warn = "".join(f'<div class="warn">{esc(n)}</div>' for n in d.quote.warnings)
    note = (
        "La producción y el ahorro son estimaciones con un año climático típico; los valores reales dependen del "
        "clima de cada año, de las sombras y de cómo uses la energía. " + VISIT_NOTE
    )
    return f'{warn}<p class="small">{esc(note)}</p><footer><span>{esc(left)}</span><span>{esc(c.professional)}</span></footer>'


def generate_quick_proposal_html(data: QuickProposalData) -> str:
    body = (
        '<div class="page">'
        + _header(data) + _title(data) + _tiles(data) + _price(data) + _savings(data) + _monthly(data) + _options(data)
        + _environment(data) + _conditions(data) + _footer(data) + "</div>"
    )
    return (
        "<!DOCTYPE html>"
        f'<html lang="es"><head><meta charset="utf-8"><title>Propuesta {esc(data.number)} — {esc(data.client_name)}</title>'
        f"<style>{_STYLE}</style></head><body>{body}</body></html>"
    )
