"""Esquemas de financiamiento: al contado, con crédito (sistema francés,
cuota constante) o leasing (pago anual fijo, sin dimensionar la opción de
compra al final del contrato)."""

from __future__ import annotations

import pandas as pd


def compute_loan_annual_payment(
    principal: float,
    annual_interest_rate: float,
    term_years: int,
) -> float:
    """Cuota anual constante (sistema francés) que amortiza `principal` en
    `term_years` a la tasa `annual_interest_rate`."""
    if principal < 0:
        raise ValueError("principal no puede ser negativo")
    if annual_interest_rate < 0:
        raise ValueError("annual_interest_rate no puede ser negativo")
    if term_years <= 0:
        raise ValueError("term_years debe ser positivo")

    if annual_interest_rate == 0:
        return principal / term_years
    r = annual_interest_rate
    return principal * r / (1 - (1 + r) ** (-term_years))


def build_debt_service_schedule(
    principal: float,
    annual_interest_rate: float,
    term_years: int,
    lifetime_years: int,
) -> pd.Series:
    """Servicio de deuda anual [moneda] para cada año 1..`lifetime_years`
    (cuota constante durante `term_years`, cero después de cancelado)."""
    if lifetime_years < term_years:
        raise ValueError("lifetime_years no puede ser menor que term_years")

    schedule = pd.Series(0.0, index=range(1, lifetime_years + 1))
    if principal <= 0:
        return schedule

    payment = compute_loan_annual_payment(principal, annual_interest_rate, term_years)
    schedule.loc[1:term_years] = payment
    return schedule


def build_lease_payment_schedule(
    annual_payment: float,
    lifetime_years: int,
    lease_term_years: int | None = None,
    annual_escalation: float = 0.0,
) -> pd.Series:
    """Pago de leasing anual [moneda] para cada año 1..`lifetime_years`
    (por defecto, durante toda la vida útil del sistema si no se especifica
    `lease_term_years`), con escalación anual opcional."""
    if annual_payment < 0:
        raise ValueError("annual_payment no puede ser negativo")
    term = lease_term_years if lease_term_years is not None else lifetime_years
    if term > lifetime_years:
        raise ValueError("lease_term_years no puede ser mayor que lifetime_years")

    schedule = pd.Series(0.0, index=range(1, lifetime_years + 1))
    for year in range(1, term + 1):
        schedule.loc[year] = annual_payment * (1 + annual_escalation) ** (year - 1)
    return schedule
