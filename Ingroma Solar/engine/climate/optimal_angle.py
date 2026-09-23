"""Búsqueda de inclinación y azimut óptimos (máxima irradiación anual sobre el
plano del panel) para un sitio, a partir de una serie de clima ya cargada."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pvlib import irradiance

from engine.climate.solar_position import compute_solar_position
from engine.climate.weather import WeatherSeries


@dataclass
class OptimalAngleResult:
    tilt_deg: float
    azimuth_deg: float
    annual_poa_kwh_m2: float


def _equator_facing_azimuth(latitude: float) -> float:
    """180° (norte->sur, mirando al sur) en el hemisferio norte,
    0° (mirando al norte) en el hemisferio sur."""
    return 180.0 if latitude >= 0 else 0.0


def _annual_poa_kwh_m2(
    tilt: float,
    azimuth: float,
    solar_pos: pd.DataFrame,
    weather: pd.DataFrame,
    freq_hours: float,
) -> float:
    poa = irradiance.get_total_irradiance(
        surface_tilt=tilt,
        surface_azimuth=azimuth,
        solar_zenith=solar_pos["apparent_zenith"],
        solar_azimuth=solar_pos["azimuth"],
        dni=weather["dni"],
        ghi=weather["ghi"],
        dhi=weather["dhi"],
        model="isotropic",
    )
    return float(poa["poa_global"].sum() * freq_hours / 1000.0)


def find_optimal_tilt_azimuth(
    weather: WeatherSeries,
    tilt_range: tuple[float, float, float] = (0.0, 90.0, 5.0),
    azimuth_span_deg: float = 60.0,
    azimuth_step_deg: float = 10.0,
    refine: bool = True,
) -> OptimalAngleResult:
    """Busca, por grilla, la combinación tilt/azimut que maximiza la
    irradiación anual sobre el plano del panel (POA global, modelo isotrópico).

    `azimuth_span_deg` limita la búsqueda a +/- ese rango alrededor de la
    orientación que mira al ecuador (sur en el hemisferio norte, norte en
    el sur), que es la óptima en el caso general para sistemas fijos.
    Con `refine=True` se hace una segunda pasada más fina alrededor del
    mejor punto encontrado.
    """
    site = weather.site
    data = weather.data
    solar_pos = compute_solar_position(site, data.index)

    freq_hours = _infer_freq_hours(data.index)
    center_azimuth = _equator_facing_azimuth(site.latitude)

    tilt_min, tilt_max, tilt_step = tilt_range
    tilts = np.arange(tilt_min, tilt_max + tilt_step / 2, tilt_step)
    azimuths = np.arange(
        center_azimuth - azimuth_span_deg,
        center_azimuth + azimuth_span_deg + azimuth_step_deg / 2,
        azimuth_step_deg,
    )
    azimuths = np.mod(azimuths, 360.0)

    best = _grid_search(tilts, azimuths, solar_pos, data, freq_hours)

    if refine:
        fine_tilts = np.arange(
            max(0.0, best.tilt_deg - 5), min(90.0, best.tilt_deg + 5) + 0.5, 1.0
        )
        fine_azimuths = np.arange(best.azimuth_deg - 10, best.azimuth_deg + 10 + 1, 2.0)
        fine_azimuths = np.mod(fine_azimuths, 360.0)
        best = _grid_search(fine_tilts, fine_azimuths, solar_pos, data, freq_hours)

    return best


def _grid_search(
    tilts: np.ndarray,
    azimuths: np.ndarray,
    solar_pos: pd.DataFrame,
    weather_data: pd.DataFrame,
    freq_hours: float,
) -> OptimalAngleResult:
    best_result = OptimalAngleResult(tilt_deg=0.0, azimuth_deg=0.0, annual_poa_kwh_m2=-1.0)
    for tilt in tilts:
        for azimuth in azimuths:
            annual_kwh = _annual_poa_kwh_m2(
                float(tilt), float(azimuth), solar_pos, weather_data, freq_hours
            )
            if annual_kwh > best_result.annual_poa_kwh_m2:
                best_result = OptimalAngleResult(
                    tilt_deg=float(tilt),
                    azimuth_deg=float(azimuth),
                    annual_poa_kwh_m2=annual_kwh,
                )
    return best_result


def _infer_freq_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    delta = index[1] - index[0]
    return delta.total_seconds() / 3600.0
