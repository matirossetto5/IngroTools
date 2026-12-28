"""Estimación de producción específica (kWh/kWp) a partir de una serie de
clima ya cargada, usada por todos los modos de dimensionamiento."""

from __future__ import annotations

import pandas as pd

from engine.catalog.structure import MountingType
from engine.climate.plane_of_array import DEFAULT_TRACKER_GCR, plane_of_array_irradiance
from engine.climate.weather import WeatherSeries, infer_step_hours

DEFAULT_PERFORMANCE_RATIO = 0.80


def _poa_global_kwh_series(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
) -> pd.Series:
    poa = plane_of_array_irradiance(weather, tilt_deg, azimuth_deg, mounting_type, gcr)
    # kWh/m2 por intervalo: 1 kW/m2 (=1000 W/m2) produce 1 kWp de un sistema de 1 kWp nominal.
    return poa["poa_global"] * infer_step_hours(weather.data.index) / 1000.0


def estimate_specific_yield_kwh_per_kwp(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
) -> float:
    """Producción anual esperada por kWp instalado [kWh/kWp/año], asumiendo
    un Performance Ratio constante. El PR agrupa las pérdidas del sistema
    (temperatura, suciedad, cableado, inversor, etc.) que la simulación horaria
    calcula en detalle: es un estimador rápido para el dimensionamiento.
    Con `mounting_type` de seguidor, la irradiancia es la del plano que sigue
    al sol (ver `engine.climate.plane_of_array`)."""
    poa_kwh = _poa_global_kwh_series(weather, tilt_deg, azimuth_deg, mounting_type, gcr)
    return float(poa_kwh.sum() * performance_ratio)


def estimate_monthly_specific_yield_kwh_per_kwp_day(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
) -> pd.Series:
    """Producción media diaria por kWp para cada mes [kWh/kWp/día], índice
    1-12. Útil para dimensionar por el mes más desfavorable (off-grid)."""
    poa_kwh = _poa_global_kwh_series(weather, tilt_deg, azimuth_deg) * performance_ratio
    df = poa_kwh.to_frame("kwh_per_kwp")
    df["month"] = df.index.month
    df["date"] = df.index.date
    daily = df.groupby(["month", "date"])["kwh_per_kwp"].sum()
    return daily.groupby("month").mean()
