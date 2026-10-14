"""Análisis del consumo para mostrarlo en tablas y gráficos: reparto
mensual, día típico por hora y reparto por artefacto. Sólo usa el consumo
mensual y el perfil horario ya elegidos, sin tocar el motor de simulación."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from engine.consumption.bills import DAYS_IN_MONTH
from engine.consumption.load_profile import DEFAULT_LOAD_SHAPE, LOAD_SHAPES

MONTH_NAMES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
MONTHLY_HEADERS = ["Mes", "Consumo [kWh]", "Promedio diario [kWh/día]", "% del anual", "Respecto del promedio mensual"]


@dataclass
class ConsumptionOverview:
    annual_kwh: float
    avg_daily_kwh: float
    avg_monthly_kwh: float
    peak_month: int
    """Índice 0-11 del mes de mayor consumo."""
    low_month: int
    seasonality_ratio: float
    """Mes de mayor consumo / consumo mensual medio."""
    avg_power_kw: float
    """Potencia media (consumo anual / 8760 h)."""
    peak_hour_power_kw: float
    """Mayor potencia horaria media del día típico de cualquier mes."""


def consumption_overview(monthly_kwh: Sequence[float], day_kw: Sequence[Sequence[float]]) -> ConsumptionOverview:
    if len(monthly_kwh) != 12:
        raise ValueError("monthly_kwh debe tener 12 valores")
    annual = float(sum(monthly_kwh))
    avg_month = annual / 12
    peak = max(range(12), key=lambda m: monthly_kwh[m])
    low = min(range(12), key=lambda m: monthly_kwh[m])
    return ConsumptionOverview(
        annual_kwh=annual,
        avg_daily_kwh=annual / 365.0,
        avg_monthly_kwh=avg_month,
        peak_month=peak,
        low_month=low,
        seasonality_ratio=monthly_kwh[peak] / avg_month if avg_month > 0 else 1.0,
        avg_power_kw=annual / 8760.0,
        peak_hour_power_kw=max((max(row) for row in day_kw), default=0.0),
    )


def monthly_rows(monthly_kwh: Sequence[float]) -> list[list[str]]:
    """Filas de la tabla mensual ya formateadas (ver `MONTHLY_HEADERS`)."""
    annual = sum(monthly_kwh)
    avg = annual / 12 if annual > 0 else 0.0
    rows = []
    for m, kwh in enumerate(monthly_kwh):
        share = kwh / annual * 100 if annual > 0 else 0.0
        delta = (kwh / avg - 1) * 100 if avg > 0 else 0.0
        rows.append([MONTH_NAMES[m], f"{kwh:,.0f}", f"{kwh / DAYS_IN_MONTH[m]:,.1f}", f"{share:.1f} %", f"{round(delta):+d} %"])
    return rows


def typical_day_kw(
    monthly_kwh: Sequence[float], shape: str = DEFAULT_LOAD_SHAPE,
    profile_12x24: Sequence[Sequence[float]] | None = None,
) -> list[list[float]]:
    """Potencia media [kW] de cada hora del día típico de cada mes (12x24),
    repartiendo el consumo diario del mes con los mismos pesos que usa la
    simulación (`build_load_series`)."""
    if len(monthly_kwh) != 12:
        raise ValueError("monthly_kwh debe tener 12 valores")
    generic = LOAD_SHAPES.get(shape, LOAD_SHAPES[DEFAULT_LOAD_SHAPE])[1]
    matrix = []
    for m in range(12):
        weights = list(profile_12x24[m]) if profile_12x24 is not None and sum(profile_12x24[m]) > 0 else list(generic)
        total = sum(weights) or 1.0
        daily = monthly_kwh[m] / DAYS_IN_MONTH[m]
        matrix.append([daily * w / total for w in weights])
    return matrix


def mean_day_kw(day_kw: Sequence[Sequence[float]]) -> list[float]:
    """Día típico promedio del año (24 valores) a partir del 12x24."""
    weights = DAYS_IN_MONTH
    total = sum(weights)
    return [sum(day_kw[m][h] * weights[m] for m in range(12)) / total for h in range(24)]


def hourly_rows(day_kw: Sequence[Sequence[float]]) -> list[list[str]]:
    """Tabla por hora: potencia media anual, mínima y máxima entre meses [kW]
    y % del consumo diario que cae en esa hora."""
    mean = mean_day_kw(day_kw)
    total = sum(mean) or 1.0
    rows = []
    for h in range(24):
        values = [day_kw[m][h] for m in range(12)]
        rows.append([f"{h:02d}:00", f"{mean[h]:.3f}", f"{min(values):.3f}", f"{max(values):.3f}", f"{mean[h] / total * 100:.1f} %"])
    return rows


HOURLY_HEADERS = ["Hora", "Potencia media [kW]", "Mín. entre meses [kW]", "Máx. entre meses [kW]", "% del consumo diario"]


def appliance_shares(rows: Sequence[tuple[str, float]], top: int = 8) -> list[tuple[str, float]]:
    """Agrupa artefactos con el mismo nombre, ordena de mayor a menor y
    junta los menores en 'Otros' para que el gráfico quede legible."""
    totals: dict[str, float] = {}
    for name, kwh in rows:
        totals[name] = totals.get(name, 0.0) + kwh
    ordered = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    if len(ordered) > top:
        rest = sum(v for _, v in ordered[top:])
        ordered = [*ordered[:top], ("Otros", rest)]
    return ordered
