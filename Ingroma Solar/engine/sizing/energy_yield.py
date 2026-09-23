"""Estimación de producción específica (kWh/kWp) a partir de una serie de
clima ya cargada, usada por todos los modos de dimensionamiento."""

from __future__ import annotations

import pandas as pd
from pvlib import irradiance

from engine.climate.solar_position import compute_solar_position
from engine.climate.weather import WeatherSeries

DEFAULT_PERFORMANCE_RATIO = 0.80


def _poa_global_kwh_series(weather: WeatherSeries, tilt_deg: float, azimuth_deg: float) -> pd.Series:
    solar_pos = compute_solar_position(weather.site, weather.data.index)
    poa = irradiance.get_total_irradiance(
        surface_tilt=tilt_deg,
        surface_azimuth=azimuth_deg,
        solar_zenith=solar_pos["apparent_zenith"],
        solar_azimuth=solar_pos["azimuth"],
        dni=weather.data["dni"],
        ghi=weather.data["ghi"],
        dhi=weather.data["dhi"],
        model="isotropic",
    )
    freq_hours = _infer_freq_hours(weather.data.index)
    # kWh/m2 por intervalo: 1 kW/m2 (=1000 W/m2) produce 1 kWp de un sistema de 1 kWp nominal.
    return poa["poa_global"] * freq_hours / 1000.0


def estimate_specific_yield_kwh_per_kwp(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
) -> float:
    """Producción anual esperada por kWp instalado [kWh/kWp/año], asumiendo
    un Performance Ratio constante. El PR agrupa las pérdidas del sistema
    (temperatura, suciedad, cableado, inversor, etc.) que se detallan en la
    Etapa 6; acá se usa como estimador rápido para el dimensionamiento."""
    poa_kwh = _poa_global_kwh_series(weather, tilt_deg, azimuth_deg)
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


def _infer_freq_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    delta = index[1] - index[0]
    return delta.total_seconds() / 3600.0
