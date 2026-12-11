"""Arma el flujo de caja completo del proyecto (CAPEX, ahorro/venta de
energía, OPEX y servicio de deuda si corresponde) y calcula las métricas
financieras sobre él."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from engine.financial.costs import CapexBreakdown, OpexParameters
from engine.financial.currency import CurrencyModel
from engine.financial.financing import build_debt_service_schedule
from engine.financial.metrics import (
    compute_discounted_payback_years,
    compute_irr,
    compute_lcoe,
    compute_npv,
    compute_simple_payback_years,
)
from engine.financial.tariff import ElectricityTariff, compute_annual_energy_value


@dataclass
class EconomicResult:
    cash_flows: pd.Series
    """Flujo de caja anual, índice 0..N (año 0 = desembolso inicial)."""
    npv: float
    irr: float | None
    simple_payback_years: float | None
    discounted_payback_years: float | None
    lcoe_per_kwh: float
    currency: str = "ARS"
    """Moneda en la que están expresados los flujos y las métricas."""


def build_project_cash_flows(
    capex_total: float,
    production_by_year_kwh: pd.Series,
    annual_consumption_kwh: float,
    tariff: ElectricityTariff,
    opex: OpexParameters,
    self_consumption_ratio: float | None = None,
    consumption_growth_rate: float = 0.0,
    down_payment_fraction: float = 1.0,
    loan_interest_rate: float = 0.0,
    loan_term_years: int = 0,
    annual_value_fn: Callable[[int, float], float] | None = None,
) -> pd.Series:
    """Flujo de caja anual del proyecto, índice 0..N. `production_by_year_kwh`
    (típicamente la salida de `engine.simulation.project_multi_year_production`)
    define el horizonte N. Con `down_payment_fraction < 1` se financia el
    resto del CAPEX con un crédito a `loan_interest_rate`/`loan_term_years`.
    Con `annual_value_fn(año, producción_kWh)` el valor anual de la energía
    sale de ese cálculo (p. ej. tarifa mensual con tramos) en vez del
    balance anual simple."""
    if not 0 <= down_payment_fraction <= 1:
        raise ValueError("down_payment_fraction debe estar en el rango [0, 1]")

    lifetime_years = len(production_by_year_kwh)
    financed_amount = capex_total * (1 - down_payment_fraction)
    upfront_payment = capex_total * down_payment_fraction

    debt_service = (
        build_debt_service_schedule(
            financed_amount, loan_interest_rate, loan_term_years, lifetime_years
        )
        if financed_amount > 0
        else pd.Series(0.0, index=range(1, lifetime_years + 1))
    )

    cash_flows = pd.Series(0.0, index=range(lifetime_years + 1))
    cash_flows.loc[0] = -upfront_payment

    for year in production_by_year_kwh.index:
        production_kwh = float(production_by_year_kwh.loc[year])
        consumption_kwh = annual_consumption_kwh * (1 + consumption_growth_rate) ** (year - 1)
        if annual_value_fn is not None:
            energy_value = annual_value_fn(int(year), production_kwh)
        else:
            energy_value = compute_annual_energy_value(
                production_kwh, consumption_kwh, tariff, year, self_consumption_ratio
            )
        opex_cost = opex.annual_cost(capex_total, year)
        cash_flows.loc[year] = energy_value - opex_cost - debt_service.loc[year]

    return cash_flows


def evaluate_project_economics(
    capex: CapexBreakdown,
    production_by_year_kwh: pd.Series,
    annual_consumption_kwh: float,
    tariff: ElectricityTariff,
    opex: OpexParameters,
    discount_rate: float,
    self_consumption_ratio: float | None = None,
    consumption_growth_rate: float = 0.0,
    down_payment_fraction: float = 1.0,
    loan_interest_rate: float = 0.0,
    loan_term_years: int = 0,
    annual_value_fn: Callable[[int, float], float] | None = None,
    currency: CurrencyModel | None = None,
) -> EconomicResult:
    """Arma el flujo de caja del proyecto y calcula VAN, TIR, payback
    simple/descontado y LCOE en un solo paso.

    Todos los importes de entrada están en pesos (nominales). Con `currency` en dólares,
    el flujo, el CAPEX y el OPEX de cada año se pasan a dólares con el tipo de cambio de
    ese año antes de calcular las métricas; `discount_rate` es entonces una tasa en
    dólares. Los costos dolarizados se devalúan con `OpexParameters.local_currency_drift`."""
    cash_flows = build_project_cash_flows(
        capex.total,
        production_by_year_kwh,
        annual_consumption_kwh,
        tariff,
        opex,
        self_consumption_ratio,
        consumption_growth_rate,
        down_payment_fraction,
        loan_interest_rate,
        loan_term_years,
        annual_value_fn,
    )

    capex_total = capex.total
    opex_by_year = [opex.annual_cost(capex.total, year) for year in production_by_year_kwh.index]
    if currency is not None and currency.in_usd:
        cash_flows = pd.Series(
            [currency.to_analysis(float(v), int(y)) for y, v in cash_flows.items()], index=cash_flows.index
        )
        capex_total = currency.to_analysis(capex_total, 0)
        opex_by_year = [currency.to_analysis(v, int(y)) for y, v in zip(production_by_year_kwh.index, opex_by_year, strict=True)]

    npv = compute_npv(cash_flows.to_list(), discount_rate)
    try:
        irr = compute_irr(cash_flows.to_list())
    except ValueError:
        irr = None

    lcoe = compute_lcoe(
        capex_total, opex_by_year, production_by_year_kwh.to_list(), discount_rate
    )

    return EconomicResult(
        cash_flows=cash_flows,
        npv=npv,
        irr=irr,
        simple_payback_years=compute_simple_payback_years(cash_flows.to_list()),
        discounted_payback_years=compute_discounted_payback_years(
            cash_flows.to_list(), discount_rate
        ),
        lcoe_per_kwh=lcoe,
        currency=currency.analysis_currency if currency is not None else "ARS",
    )
