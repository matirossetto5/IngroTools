"""Sombreado de horizonte (obstáculos lejanos, PVGIS) y sombreado cercano
(obstáculos definidos manualmente: edificios, árboles, otras estructuras)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from pvlib import iotools
from pydantic import BaseModel, Field

from engine.models.site import Site


class Obstacle(BaseModel):
    """Obstáculo cercano que puede tapar el sol en ciertos horarios/azimuts."""

    name: str = ""
    azimuth_deg: float = Field(ge=0, le=360)
    height_m: float = Field(gt=0, description="Altura del obstáculo sobre el plano de paneles")
    distance_m: float = Field(gt=0, description="Distancia horizontal al punto de medición")
    width_m: float | None = Field(default=None, gt=0)
    affected_fraction: float = Field(default=1.0, gt=0, le=1)
    """Parte del arreglo que queda en la sombra cuando el obstáculo tapa el sol
    (1 = todo el arreglo, del lado seguro; un árbol al costado puede tapar solo
    una fila)."""


@dataclass
class HorizonProfile:
    """Perfil de horizonte: elevación (grados) del obstáculo más alto para
    cada azimut, en una grilla de `resolution_deg` grados."""

    elevation_by_azimuth: pd.Series  # index: azimuth [0, 360), values: elevación en grados
    metadata: dict = field(default_factory=dict)

    def elevation_at(self, azimuth_deg: float) -> float:
        idx = self.elevation_by_azimuth.index.to_numpy(dtype=float)
        vals = self.elevation_by_azimuth.to_numpy(dtype=float)
        return float(np.interp(azimuth_deg % 360, idx, vals, period=360))


def fetch_pvgis_horizon(site: Site) -> HorizonProfile:
    """Descarga el perfil de horizonte calculado por PVGIS a partir del
    modelo de elevación del terreno (no incluye obstáculos cercanos)."""
    data, meta = iotools.get_pvgis_horizon(latitude=site.latitude, longitude=site.longitude)
    return HorizonProfile(elevation_by_azimuth=data.sort_index(), metadata=meta)


def horizon_from_obstacles(
    obstacles: list[Obstacle],
    resolution_deg: int = 1,
) -> HorizonProfile:
    """Construye un perfil de horizonte a partir de obstáculos cercanos
    definidos manualmente (útil para sombreado que PVGIS no puede ver:
    un edificio vecino, un árbol, una chimenea propia)."""
    azimuths = np.arange(0, 360, resolution_deg, dtype=float)
    elevation = pd.Series(0.0, index=azimuths)

    for obstacle in obstacles:
        obstacle_elevation_deg = math.degrees(
            math.atan2(obstacle.height_m, obstacle.distance_m)
        )
        if obstacle.width_m is not None:
            half_width_deg = math.degrees(
                math.atan2(obstacle.width_m / 2, obstacle.distance_m)
            )
        else:
            half_width_deg = resolution_deg / 2

        mask = _within_azimuth_range(
            azimuths, obstacle.azimuth_deg - half_width_deg, obstacle.azimuth_deg + half_width_deg
        )
        elevation.loc[mask] = np.maximum(elevation.loc[mask], obstacle_elevation_deg)

    return HorizonProfile(elevation_by_azimuth=elevation)


def combine_horizons(*profiles: HorizonProfile, resolution_deg: int = 1) -> HorizonProfile:
    """Combina varios perfiles (por ejemplo, PVGIS + obstáculos cercanos)
    quedándose, para cada azimut, con la mayor elevación de todos ellos."""
    azimuths = np.arange(0, 360, resolution_deg, dtype=float)
    combined = pd.Series(0.0, index=azimuths)
    for profile in profiles:
        values = np.array([profile.elevation_at(az) for az in azimuths])
        combined = np.maximum(combined, values)
    return HorizonProfile(elevation_by_azimuth=pd.Series(combined, index=azimuths))


def apply_horizon_shading(solar_position: pd.DataFrame, horizon: HorizonProfile) -> pd.Series:
    """Para cada instante de `solar_position` (salida de `compute_solar_position`),
    determina si el sol está tapado por el horizonte (True = sombreado)."""
    horizon_elevation = np.interp(
        solar_position["azimuth"].to_numpy(dtype=float) % 360,
        horizon.elevation_by_azimuth.index.to_numpy(dtype=float),
        horizon.elevation_by_azimuth.to_numpy(dtype=float),
        period=360,
    )
    shaded = solar_position["apparent_elevation"].to_numpy() < horizon_elevation
    return pd.Series(shaded, index=solar_position.index, name="shaded")


def _within_azimuth_range(azimuths: np.ndarray, az_min: float, az_max: float) -> np.ndarray:
    """Máscara booleana para azimuts dentro de [az_min, az_max], con wraparound 0/360."""
    az_min_mod = az_min % 360
    az_max_mod = az_max % 360
    if az_min_mod <= az_max_mod:
        return (azimuths >= az_min_mod) & (azimuths <= az_max_mod)
    return (azimuths >= az_min_mod) | (azimuths <= az_max_mod)
