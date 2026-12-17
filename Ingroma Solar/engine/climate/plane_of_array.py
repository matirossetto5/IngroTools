"""Irradiancia sobre el plano del arreglo (POA) para estructuras fijas y
seguidores solares, compartida por el dimensionamiento y la simulación.

- Fija: inclinación y azimut constantes.
- Seguidor de 1 eje: eje horizontal norte-sur que gira de este a oeste, con
  ángulo máximo de giro y retroceso (backtracking) según el GCR para que una
  fila no sombree a la siguiente (`pvlib.tracking.singleaxis`).
- Seguidor de 2 ejes: el plano apunta siempre al sol (ángulo de incidencia 0).

Los resultados quedan memorizados en la `WeatherSeries` (la misma orientación
se pide al dimensionar, al estimar la producción y al simular)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from pvlib import atmosphere, irradiance, tracking

from engine.catalog.structure import MountingType
from engine.climate.weather import WeatherSeries

DEFAULT_TRACKER_MAX_ANGLE_DEG = 60.0
"""Giro máximo típico de un seguidor de un eje (±60°)."""
DEFAULT_TRACKER_GCR = 0.35

SKY_ISOTROPIC, SKY_HAYDAVIES, SKY_PEREZ = "isotropic", "haydavies", "perez"
DEFAULT_SKY_MODEL = SKY_ISOTROPIC
SKY_MODEL_LABELS = {
    SKY_ISOTROPIC: "Isotrópico (Liu-Jordan)",
    SKY_HAYDAVIES: "Hay-Davies (circunsolar)",
    SKY_PEREZ: "Perez 1990 (circunsolar y horizonte)",
}
"""Modelos de transposición del cielo difuso al plano inclinado. El isotrópico
supone el cielo difuso uniforme (el más simple y conservador: subestima unos
pocos % en planos inclinados); Hay-Davies suma el brillo alrededor del sol;
Perez además el del horizonte (el de PVsyst por defecto)."""
SKY_MODEL_DESCRIPTIONS = {
    SKY_ISOTROPIC: "Cielo difuso uniforme: el plano ve la fracción (1 + cos β)/2 de la difusa horizontal.",
    SKY_HAYDAVIES: "Parte de la difusa viene de la dirección del sol (índice de anisotropía DNI/DNI extraterrestre).",
    SKY_PEREZ: "Difusa en tres partes (isotrópica, circunsolar y banda del horizonte) con coeficientes empíricos "
               "según la claridad y el brillo del cielo.",
}


def surface_orientation(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
    max_angle_deg: float = DEFAULT_TRACKER_MAX_ANGLE_DEG,
) -> tuple[float | pd.Series, float | pd.Series]:
    """(inclinación, azimut) del plano: números para una estructura fija o
    series instante a instante para un seguidor. De noche el seguidor queda
    horizontal (no hay irradiancia, así que no cambia el resultado)."""
    if mounting_type == MountingType.TRACKER_1AXIS:
        return weather.cached(
            ("orientation", "1axis", round(gcr, 4), max_angle_deg),
            lambda: _single_axis(weather, gcr, max_angle_deg),
        )
    if mounting_type == MountingType.TRACKER_2AXIS:
        return weather.cached(("orientation", "2axis"), lambda: _dual_axis(weather))
    return float(tilt_deg), float(azimuth_deg)


def _single_axis(weather: WeatherSeries, gcr: float, max_angle_deg: float) -> tuple[pd.Series, pd.Series]:
    solar_pos = weather.solar_position()
    angles = tracking.singleaxis(
        apparent_zenith=solar_pos["apparent_zenith"],
        solar_azimuth=solar_pos["azimuth"],
        axis_tilt=0.0,
        axis_azimuth=180.0,
        max_angle=max_angle_deg,
        backtrack=True,
        gcr=gcr,
    )
    tilt = angles["surface_tilt"].fillna(0.0)
    azimuth = angles["surface_azimuth"].fillna(180.0)
    return tilt, azimuth


def _dual_axis(weather: WeatherSeries) -> tuple[pd.Series, pd.Series]:
    solar_pos = weather.solar_position()
    tilt = solar_pos["apparent_zenith"].clip(lower=0.0, upper=90.0)
    return tilt, solar_pos["azimuth"].copy()


def plane_of_array_irradiance(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
    albedo: float = 0.25,
    sky_model: str = DEFAULT_SKY_MODEL,
) -> pd.DataFrame:
    """Componentes de la irradiancia sobre el plano [W/m2] con el modelo de
    cielo difuso `sky_model` (ver `SKY_MODEL_LABELS`; isotrópico por defecto):
    `poa_global`, `poa_direct`, `poa_diffuse` y `aoi` (ángulo de incidencia
    en grados). El DataFrame es compartido: no modificarlo."""
    tracker = mounting_type if mounting_type is not None and mounting_type.is_tracker else None
    key = (
        "poa", tracker.value if tracker else "fixed",
        None if tracker else round(float(tilt_deg), 6), None if tracker else round(float(azimuth_deg), 6),
        round(gcr, 4) if tracker == MountingType.TRACKER_1AXIS else None, round(albedo, 4), sky_model,
    )
    if sky_model not in SKY_MODEL_LABELS:
        raise ValueError(f"Modelo de cielo difuso desconocido: {sky_model}")

    def compute() -> pd.DataFrame:
        solar_pos = weather.solar_position()
        surface_tilt, surface_azimuth = surface_orientation(weather, tilt_deg, azimuth_deg, tracker, gcr)
        data = weather.data
        extra = {}
        if sky_model != SKY_ISOTROPIC:
            extra["dni_extra"] = irradiance.get_extra_radiation(data.index)
        if sky_model == SKY_PEREZ:
            extra["airmass"] = atmosphere.get_relative_airmass(solar_pos["apparent_zenith"])
        poa = irradiance.get_total_irradiance(
            surface_tilt=surface_tilt,
            surface_azimuth=surface_azimuth,
            solar_zenith=solar_pos["apparent_zenith"],
            solar_azimuth=solar_pos["azimuth"],
            dni=data["dni"],
            ghi=data["ghi"],
            dhi=data["dhi"],
            albedo=albedo,
            model=sky_model,
            **extra,
        )
        aoi = irradiance.aoi(surface_tilt, surface_azimuth, solar_pos["apparent_zenith"], solar_pos["azimuth"])
        out = poa[["poa_global", "poa_direct", "poa_diffuse"]].copy()
        if sky_model != SKY_ISOTROPIC:  # los anisotrópicos pueden dar NaN con el sol en el horizonte
            out = out.fillna(0.0).clip(lower=0.0)
        out["aoi"] = np.asarray(aoi, dtype=float)
        return out

    return weather.cached(key, compute)
