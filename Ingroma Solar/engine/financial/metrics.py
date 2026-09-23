"""Métricas financieras estándar: VAN, TIR, payback simple/descontado y LCOE."""

from __future__ import annotations

from collections.abc import Sequence

from scipy.optimize import brentq

DEFAULT_IRR_SEARCH_BOUNDS = (-0.99, 10.0)


def compute_npv(cash_flows: Sequence[float], discount_rate: float) -> float:
    """Valor Actual Neto de una serie de flujos de caja, `cash_flows[0]`
    es el flujo del año 0 (típicamente la inversión inicial, negativa)."""
    if discount_rate <= -1:
        raise ValueError("discount_rate debe ser mayor a -1")
    return sum(cf / (1 + discount_rate) ** t for t, cf in enumerate(cash_flows))


def compute_irr(
    cash_flows: Sequence[float],
    search_bounds: tuple[float, float] = DEFAULT_IRR_SEARCH_BOUNDS,
) -> float:
    """Tasa Interna de Retorno: la tasa para la cual el VAN es cero, buscada
    por bisección en `search_bounds`. Lanza `ValueError` si no hay cambio de
    signo en el VAN dentro del rango (flujos sin una TIR real en ese rango,
    p.ej. todos positivos o todos negativos)."""
    low, high = search_bounds

    def npv_at(rate: float) -> float:
        return compute_npv(cash_flows, rate)

    npv_low, npv_high = npv_at(low), npv_at(high)
    if npv_low == 0:
        return low
    if npv_high == 0:
        return high
    if npv_low * npv_high > 0:
        raise ValueError(
            "No se encontró una TIR dentro del rango de búsqueda; revisar los flujos de caja"
        )
    return brentq(npv_at, low, high)


def compute_simple_payback_years(cash_flows: Sequence[float]) -> float | None:
    """Años hasta que el flujo de caja acumulado (sin descontar) se vuelve
    no negativo, interpolando dentro del año en que ocurre. `None` si nunca
    se recupera la inversión dentro del horizonte dado."""
    cumulative = cash_flows[0]
    if cumulative >= 0:
        return 0.0
    for year in range(1, len(cash_flows)):
        previous_cumulative = cumulative
        cumulative += cash_flows[year]
        if cumulative >= 0:
            # `previous_cumulative` es siempre negativo acá (si no, ya se
            # habría retornado en una iteración anterior o antes del loop),
            # así que `cash_flows[year]` no puede ser 0 en esta rama.
            return (year - 1) + (-previous_cumulative / cash_flows[year])
    return None


def compute_discounted_payback_years(
    cash_flows: Sequence[float], discount_rate: float
) -> float | None:
    """Igual que `compute_simple_payback_years` pero sobre los flujos
    descontados a `discount_rate`."""
    discounted = [cf / (1 + discount_rate) ** t for t, cf in enumerate(cash_flows)]
    return compute_simple_payback_years(discounted)


def compute_lcoe(
    capex: float,
    opex_by_year: Sequence[float],
    production_by_year_kwh: Sequence[float],
    discount_rate: float,
) -> float:
    """Costo Nivelado de Energía [moneda/kWh]: VAN de los costos (CAPEX en
    el año 0 + OPEX años 1..N) dividido el VAN de la energía producida
    (años 1..N), ambos descontados a `discount_rate`. `opex_by_year` y
    `production_by_year_kwh` deben tener la misma longitud (años 1..N)."""
    if len(opex_by_year) != len(production_by_year_kwh):
        raise ValueError("opex_by_year y production_by_year_kwh deben tener la misma longitud")

    npv_costs = capex + sum(
        opex / (1 + discount_rate) ** (year) for year, opex in enumerate(opex_by_year, start=1)
    )
    npv_energy = sum(
        production / (1 + discount_rate) ** (year)
        for year, production in enumerate(production_by_year_kwh, start=1)
    )
    if npv_energy <= 0:
        raise ValueError("La energía producida (VAN) debe ser positiva para calcular el LCOE")
    return npv_costs / npv_energy
