"""Facturas eléctricas: modelo de una factura, análisis de un conjunto de
facturas (mensuales, bimestrales o de cualquier período) y estimación del
consumo mensual/anual y del precio medio de la energía.

En Argentina muchas distribuidoras facturan por bimestre y los períodos no
coinciden con el mes calendario, así que cada factura se reparte entre los
meses que toca de forma proporcional a los días."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise

from pydantic import BaseModel, Field, model_validator

MAX_BILL_DAYS = 400
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
"""Días por mes de un año no bisiesto, para pasar de consumo diario a mensual."""
MIN_COVERAGE_DAYS_FOR_ANNUALIZING = 28


class ElectricBill(BaseModel):
    """Una factura de energía. `period_end` es inclusivo (último día facturado)."""

    period_start: date
    period_end: date
    kwh: float = Field(ge=0)
    amount: float | None = Field(default=None, ge=0)
    """Importe total de la factura (con impuestos y cargos fijos), en la moneda del proyecto."""
    injected_kwh: float = Field(default=0.0, ge=0)
    """Energía inyectada a la red en el período (si el usuario ya tiene generación)."""

    @model_validator(mode="after")
    def _check_period(self) -> ElectricBill:
        if self.period_end < self.period_start:
            raise ValueError("La fecha 'hasta' no puede ser anterior a 'desde'")
        if self.days > MAX_BILL_DAYS:
            raise ValueError(f"El período de la factura no puede superar {MAX_BILL_DAYS} días")
        return self

    @property
    def days(self) -> int:
        return (self.period_end - self.period_start).days + 1

    @property
    def price_per_kwh(self) -> float | None:
        if self.amount is None or self.kwh <= 0:
            return None
        return self.amount / self.kwh


@dataclass
class BillsAnalysis:
    monthly_kwh: list[float]
    """Consumo típico de cada mes calendario (índice 0 = enero)."""
    annual_kwh: float
    avg_daily_kwh: float
    n_bills: int
    covered_days: int
    measured_months: list[int]
    """Meses calendario (1-12) cubiertos por alguna factura."""
    missing_months: list[int]
    """Meses sin ninguna factura: se completaron con el consumo diario medio."""
    avg_price_per_kwh: float | None
    """Importe total / kWh de las facturas que informan importe (incluye cargos fijos e impuestos)."""
    annual_injected_kwh: float
    seasonality_ratio: float
    """Mes de mayor consumo / consumo mensual medio (1.0 = sin estacionalidad)."""
    warnings: list[str] = field(default_factory=list)
    complete_year: bool = False


def split_bill_by_month(bill: ElectricBill) -> dict[tuple[int, int], tuple[int, float]]:
    """Reparte una factura entre los meses calendario que toca, en
    proporción a los días: {(año, mes): (días, kWh)}."""
    daily_kwh = bill.kwh / bill.days
    days_by_month: dict[tuple[int, int], int] = defaultdict(int)
    day = bill.period_start
    while day <= bill.period_end:
        days_by_month[(day.year, day.month)] += 1
        day += timedelta(days=1)
    return {key: (n, n * daily_kwh) for key, n in days_by_month.items()}


def analyze_bills(bills: list[ElectricBill]) -> BillsAnalysis:
    """Estima el consumo mensual y anual a partir de las facturas cargadas.

    Cada mes calendario se estima con el consumo diario medio de los días
    cubiertos (si hay varios años, se promedian ponderando por días). Los
    meses sin factura se completan con el consumo diario medio general y se
    informan en `missing_months`, así el usuario sabe qué parte del año es
    una extrapolación y no un dato."""
    if not bills:
        raise ValueError("Cargá al menos una factura")

    ordered = sorted(bills, key=lambda b: b.period_start)
    warnings: list[str] = []
    for previous, current in pairwise(ordered):
        if current.period_start <= previous.period_end:
            warnings.append(
                f"Las facturas {previous.period_start:%d/%m/%Y}–{previous.period_end:%d/%m/%Y} y "
                f"{current.period_start:%d/%m/%Y}–{current.period_end:%d/%m/%Y} se superponen: "
                "el consumo de los días en común se cuenta dos veces."
            )

    days_by_month = [0] * 12
    kwh_by_month = [0.0] * 12
    for bill in ordered:
        for (_, month), (days, kwh) in split_bill_by_month(bill).items():
            days_by_month[month - 1] += days
            kwh_by_month[month - 1] += kwh

    covered_days = sum(days_by_month)
    total_kwh = sum(kwh_by_month)
    avg_daily = total_kwh / covered_days if covered_days else 0.0

    monthly_kwh: list[float] = []
    measured, missing = [], []
    for i in range(12):
        if days_by_month[i] > 0:
            monthly_kwh.append(kwh_by_month[i] / days_by_month[i] * DAYS_IN_MONTH[i])
            measured.append(i + 1)
        else:
            monthly_kwh.append(avg_daily * DAYS_IN_MONTH[i])
            missing.append(i + 1)

    if covered_days < MIN_COVERAGE_DAYS_FOR_ANNUALIZING:
        warnings.append("Las facturas cubren menos de un mes: la estimación anual es muy poco confiable.")
    elif missing:
        names = ", ".join(_MONTH_NAMES[m - 1] for m in missing)
        warnings.append(
            f"Sin facturas para: {names}. Esos meses se completaron con el consumo diario medio "
            "(no refleja la estacionalidad real). Cargá un año completo para un dimensionamiento más fiel."
        )

    priced = [b for b in ordered if b.amount is not None and b.kwh > 0]
    price = sum(b.amount for b in priced) / sum(b.kwh for b in priced) if priced else None  # type: ignore[misc]

    annual_kwh = sum(monthly_kwh)
    mean_month = annual_kwh / 12 if annual_kwh else 0.0
    seasonality = max(monthly_kwh) / mean_month if mean_month else 1.0

    # La inyección se anualiza igual que el consumo: por día cubierto.
    injected_total = sum(b.injected_kwh for b in ordered)
    annual_injected = injected_total / covered_days * 365 if covered_days else 0.0

    return BillsAnalysis(
        monthly_kwh=monthly_kwh,
        annual_kwh=annual_kwh,
        avg_daily_kwh=avg_daily,
        n_bills=len(ordered),
        covered_days=covered_days,
        measured_months=measured,
        missing_months=missing,
        avg_price_per_kwh=price,
        annual_injected_kwh=annual_injected,
        seasonality_ratio=seasonality,
        warnings=warnings,
        complete_year=not missing and covered_days >= 360,
    )


_MONTH_NAMES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def monthly_from_annual(annual_kwh: float) -> list[float]:
    """Reparte un total anual en 12 meses proporcional a los días de cada
    mes (sin estacionalidad), para cuando no se cargaron facturas."""
    total_days = sum(DAYS_IN_MONTH)
    return [annual_kwh * d / total_days for d in DAYS_IN_MONTH]


@dataclass
class TariffEstimate:
    fixed_charge_per_month: float
    """Cargo fijo mensual estimado (con impuestos incluidos)."""
    price_per_kwh: float
    """Precio variable del kWh estimado (con impuestos incluidos)."""
    n_bills: int
    r_squared: float | None
    note: str = ""


def estimate_tariff_from_bills(bills: list[ElectricBill]) -> TariffEstimate | None:
    """Separa, por mínimos cuadrados, el cargo fijo del precio variable:
    `importe ≈ fijo_por_día × días + precio × kWh`. Devuelve `None` si ninguna
    factura informa el importe. Con menos de 3 facturas con importe, o si los
    kWh/día casi no varían (el ajuste no distingue fijo de variable), usa
    sólo el precio medio y cargo fijo 0, y lo aclara en `note`. Los
    importes ya incluyen impuestos, así que el resultado también."""
    import numpy as np

    priced = [b for b in bills if b.amount is not None and b.kwh > 0]
    if not priced:
        return None
    avg = sum(b.amount for b in priced) / sum(b.kwh for b in priced)  # type: ignore[misc]
    fallback = TariffEstimate(0.0, avg, len(priced), None, "Precio medio (importe/kWh); sin separar cargo fijo")
    if len(priced) < 3:
        return fallback

    days = np.array([b.days for b in priced], dtype=float)
    kwh = np.array([b.kwh for b in priced], dtype=float)
    amount = np.array([b.amount for b in priced], dtype=float)
    per_day = kwh / days
    if per_day.max() - per_day.min() < 0.1 * per_day.mean():
        fallback.note = "Los consumos son muy parecidos entre facturas: no se pudo separar el cargo fijo del variable"
        return fallback

    coef, *_ = np.linalg.lstsq(np.column_stack([days, kwh]), amount, rcond=None)
    fixed_per_day, price = float(coef[0]), float(coef[1])
    if price <= 0 or fixed_per_day < 0:
        fallback.note = "El ajuste dio un cargo fijo o un precio negativo (facturas poco consistentes): se usa el precio medio"
        return fallback
    predicted = np.column_stack([days, kwh]) @ coef
    ss_res = float(((amount - predicted) ** 2).sum())
    ss_tot = float(((amount - amount.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
    return TariffEstimate(fixed_per_day * 365 / 12, price, len(priced), r2, "Ajuste por mínimos cuadrados sobre las facturas")
