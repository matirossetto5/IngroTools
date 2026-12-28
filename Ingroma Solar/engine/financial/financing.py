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
