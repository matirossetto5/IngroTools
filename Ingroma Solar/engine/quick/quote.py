"""Cotización rápida para el asistente: a partir del consumo, el precio de
la energía y (opcionalmente) la superficie del techo arma tres propuestas
—básica, recomendada y máxima— con potencia, producción, inversión, ahorro
y repago, en lenguaje que un cliente entienda.

Es una estimación comercial: usa un panel genérico, costos de referencia y un
porcentaje de autoconsumo supuesto. Todos esos supuestos están en
`QuickAssumptions`, se muestran y se pueden editar; el diseño detallado
(modo experto) los reemplaza por cálculo horario con equipos reales."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple

from engine.climate.weather import WeatherSeries
from engine.consumption.bills import BillsAnalysis, ElectricBill, analyze_bills
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)
from engine.financial.tariff import compute_annual_energy_value
from engine.simulation import project_multi_year_production
from engine.sizing.preliminary import (
    DEFAULT_COST_PER_WP,
    DEFAULT_GENERIC_PANEL_AREA_M2,
    DEFAULT_GENERIC_PANEL_WP,
    quick_preliminary_sizing,
)

OFFER_PLAN = (("Ahorro básico", 0.5), ("Recomendada", 0.8), ("Máxima producción", 1.0))
RECOMMENDED = "Recomendada"
ROOF_USABLE_FRACTION = 0.7
"""Fracción del techo que realmente se puede cubrir (separaciones, chimeneas, sombras, bordes)."""


@dataclass
class QuickAssumptions:
    """Supuestos de la cotización rápida; todos editables por el usuario."""

    cost_per_wp_usd: float = DEFAULT_COST_PER_WP
    """Costo llave en mano por Wp instalado, en dólares."""
    usd_rate: float = 1450.0
    """Pesos por dólar para pasar la inversión a pesos."""
    self_consumption_ratio: float = 0.55
    """Parte del consumo de la casa que ocurre mientras hay sol (sin baterías). Lo que
    los paneles generan por encima de eso se inyecta a la red."""
    export_price_fraction: float = 0.5
    """Lo que paga la distribuidora por la energía inyectada, como fracción del precio de compra."""
    tariff_escalation: float = 0.0
    """Aumento anual de la tarifa por encima de la inflación (0 = valores de hoy)."""
    degradation: float = 0.005
    years: int = 25
    om_fraction_of_capex: float = 0.01
    discount_rate: float = 0.08
    panel_wp: float = DEFAULT_GENERIC_PANEL_WP
    panel_area_m2: float = DEFAULT_GENERIC_PANEL_AREA_M2


@dataclass
class QuickOffer:
    name: str
    target_coverage: float
    n_panels: int
    array_kwp: float
    annual_production_kwh: float
    coverage: float
    """Parte del consumo anual que cubre la generación (0-1)."""
    area_m2: float
    capex_ars: float
    capex_usd: float
    annual_saving_ars: float
    monthly_saving_ars: float
    payback_years: float | None
    saving_over_life_ars: float
    """Ahorro acumulado neto de la inversión durante la vida útil (valores de hoy)."""
    limited_by_roof: bool = False
    recommended: bool = False
    cash_flows: list[float] = field(default_factory=list)
    """Flujo de caja neto de cada año (el año 0 es la inversión), en valores de hoy."""

    @property
    def headline(self) -> str:
        return f"{self.n_panels} paneles ({self.array_kwp:.1f} kWp)"


@dataclass
class QuickQuote:
    annual_consumption_kwh: float
    price_per_kwh: float
    tilt_deg: float
    azimuth_deg: float
    specific_yield_kwh_per_kwp: float
    offers: list[QuickOffer]
    assumptions: QuickAssumptions
    warnings: list[str] = field(default_factory=list)

    @property
    def recommended(self) -> QuickOffer:
        return next((o for o in self.offers if o.recommended), self.offers[-1])


def annual_kwh_from_bill(kwh: float, bill_days: int) -> float:
    """Consumo anual estimado a partir de una factura (kWh y días que cubre)."""
    if kwh <= 0 or bill_days <= 0:
        raise ValueError("Ingresá los kWh y el período de la factura")
    return kwh / bill_days * 365


class _Evaluation(NamedTuple):
    array_kwp: float
    production: float
    capex_usd: float
    capex_ars: float
    payback: float | None
    first_year_saving: float
    life_saving: float
    cash_flows: list[float]


@dataclass
class BillsConsumption:
    annual_kwh: float
    price_per_kwh: float | None
    """Importe ÷ kWh de las facturas con importe; `None` si ninguna lo trae."""
    analysis: BillsAnalysis
    warnings: list[str]


def consumption_from_bills(bills: list[ElectricBill]) -> BillsConsumption:
    """Consumo anual y precio medio a partir de una o más facturas (de cualquier período).
    Con menos de un año de facturas, los meses sin dato se completan con el consumo diario medio."""
    analysis = analyze_bills(bills)
    warnings = list(analysis.warnings)
    if not analysis.complete_year:
        warnings.append(
            f"Las facturas cubren {len(analysis.measured_months)} de los 12 meses: el resto se estimó con el "
            "consumo diario medio. Con más facturas la estimación mejora."
        )
    return BillsConsumption(analysis.annual_kwh, analysis.avg_price_per_kwh, analysis, warnings)


def _evaluate(
    n_panels: int, specific_yield: float, annual_kwh: float, price: float, a: QuickAssumptions
) -> _Evaluation:
    array_kwp = n_panels * a.panel_wp / 1000
    production = array_kwp * specific_yield
    capex_usd = array_kwp * 1000 * a.cost_per_wp_usd
    capex_ars = capex_usd * a.usd_rate
    tariff = ElectricityTariff(
        energy_price_per_kwh=price,
        export_price_per_kwh=price * a.export_price_fraction,
        annual_escalation=a.tariff_escalation,
        compensation_scheme=CompensationScheme.NET_BILLING,
    )
    # Cuanto más grande el sistema, menor la parte de lo generado que se usa en el momento:
    # solo se autoconsume lo que la casa gasta durante las horas de sol.
    used_ratio = min(1.0, a.self_consumption_ratio * annual_kwh / production) if production > 0 else 0.0
    first_year = compute_annual_energy_value(production, annual_kwh, tariff, 1, used_ratio)
    econ = evaluate_project_economics(
        capex=CapexBreakdown(other=capex_ars),
        production_by_year_kwh=project_multi_year_production(production, a.degradation, a.years),
        annual_consumption_kwh=annual_kwh,
        tariff=tariff,
        opex=OpexParameters(annual_om_cost=capex_ars * a.om_fraction_of_capex),
        discount_rate=a.discount_rate,
        self_consumption_ratio=used_ratio,
    )
    life_saving = float(econ.cash_flows.sum())
    return _Evaluation(
        array_kwp, production, capex_usd, capex_ars, econ.simple_payback_years, first_year, life_saving,
        [float(v) for v in econ.cash_flows],
    )


def build_quick_quote(
    weather: WeatherSeries,
    annual_consumption_kwh: float,
    price_per_kwh: float,
    roof_area_m2: float | None = None,
    assumptions: QuickAssumptions | None = None,
) -> QuickQuote:
    """Arma las tres propuestas. `roof_area_m2` limita la cantidad de paneles
    a lo que entra en el techo (se usa `ROOF_USABLE_FRACTION` de la superficie)."""
    a = assumptions or QuickAssumptions()
    if annual_consumption_kwh <= 0:
        raise ValueError("El consumo anual debe ser mayor a cero")
    if price_per_kwh <= 0:
        raise ValueError("El precio del kWh debe ser mayor a cero")

    max_panels = None
    if roof_area_m2 is not None and roof_area_m2 > 0:
        max_panels = math.floor(roof_area_m2 * ROOF_USABLE_FRACTION / a.panel_area_m2)
        if max_panels < 1:
            raise ValueError("El techo es muy chico para instalar un panel")

    offers: list[QuickOffer] = []
    warnings: list[str] = []
    seen_panels: set[int] = set()
    base = None
    for name, coverage in OFFER_PLAN:
        prelim = quick_preliminary_sizing(
            weather, annual_consumption_kwh, target_coverage=coverage, generic_panel_wp=a.panel_wp,
            generic_panel_area_m2=a.panel_area_m2, cost_per_wp=a.cost_per_wp_usd,
        )
        base = prelim
        n_panels = prelim.n_panels_estimate
        limited = False
        if max_panels is not None and n_panels > max_panels:
            n_panels, limited = max_panels, True
        if n_panels in seen_panels:
            continue  # el techo ya limitó una propuesta a esta misma cantidad
        seen_panels.add(n_panels)
        ev = _evaluate(n_panels, prelim.specific_yield_kwh_per_kwp, annual_consumption_kwh, price_per_kwh, a)
        offers.append(
            QuickOffer(
                name=name, target_coverage=coverage, n_panels=n_panels, array_kwp=ev.array_kwp,
                annual_production_kwh=ev.production, coverage=min(1.0, ev.production / annual_consumption_kwh),
                area_m2=n_panels * a.panel_area_m2, capex_ars=ev.capex_ars, capex_usd=ev.capex_usd,
                annual_saving_ars=ev.first_year_saving, monthly_saving_ars=ev.first_year_saving / 12,
                payback_years=ev.payback, saving_over_life_ars=ev.life_saving, limited_by_roof=limited,
                cash_flows=ev.cash_flows,
            )
        )
    assert base is not None
    if any(o.limited_by_roof for o in offers):
        warnings.append(
            f"El techo limita la instalación a {max_panels} paneles: algunas propuestas no llegan a la cobertura buscada."
        )
    if weather.is_fallback:
        warnings.append("Sin conexión a PVGIS: se usó una estimación de cielo despejado, que sobrestima la producción.")
    rec = next((o for o in offers if o.name == RECOMMENDED), None) or offers[-1]
    rec.recommended = True
    return QuickQuote(
        annual_consumption_kwh=annual_consumption_kwh, price_per_kwh=price_per_kwh, tilt_deg=base.tilt_deg,
        azimuth_deg=base.azimuth_deg, specific_yield_kwh_per_kwp=base.specific_yield_kwh_per_kwp,
        offers=offers, assumptions=a, warnings=warnings,
    )
