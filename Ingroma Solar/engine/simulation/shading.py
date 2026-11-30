"""Sombras de obstáculos cercanos sobre el arreglo (edificios, árboles,
tanques, chimeneas): lo que PVGIS no ve, porque su horizonte sale del modelo
de terreno y ya viene incluido en el clima descargado.

Modelo simplificado, habitual en el predimensionado:

- Directa: en cada instante, si el sol está por debajo del borde superior de
  un obstáculo (en su rango de azimut), la fracción `affected_fraction` del
  arreglo pierde la radiación directa. Con varios obstáculos tapando a la vez
  se toma la mayor fracción.
- Difusa (cielo isotrópico): se pierde la parte del cielo que tapan los
  obstáculos, ponderada por la fracción del arreglo afectada:
  promedio en azimut de sen²(elevación del obstáculo).

No modela el efecto eléctrico fino de la sombra parcial sobre un string (los
diodos de bypass): por eso tomar todo el arreglo (fracción 1) queda del lado
seguro."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.climate.horizon import Obstacle, _within_azimuth_range


@dataclass
class NearShading:
    beam_factor: pd.Series
    """Fracción de la directa que llega al arreglo en cada instante (0 a 1)."""
    diffuse_factor: float
    """Fracción de la difusa del cielo que llega al arreglo (0 a 1)."""
    shaded_hours: float
    """Horas de sol del año en que algún obstáculo tapa el sol."""


def obstacle_elevation_deg(obstacle: Obstacle) -> float:
    return math.degrees(math.atan2(obstacle.height_m, obstacle.distance_m))


def obstacle_half_width_deg(obstacle: Obstacle) -> float:
    if obstacle.width_m is None:
        return 0.5
    return math.degrees(math.atan2(obstacle.width_m / 2, obstacle.distance_m))


def compute_near_shading(solar_position: pd.DataFrame, obstacles: list[Obstacle], step_hours: float = 1.0) -> NearShading:
    """`solar_position`: salida de `WeatherSeries.solar_position()` (columnas
    `azimuth` y `apparent_elevation`)."""
    index = solar_position.index
    if not obstacles:
        return NearShading(pd.Series(1.0, index=index), 1.0, 0.0)
    sun_az = solar_position["azimuth"].to_numpy(dtype=float) % 360
    sun_el = solar_position["apparent_elevation"].to_numpy(dtype=float)
    lost = np.zeros(len(index))
    grid = np.arange(0.0, 360.0, 1.0)
    diffuse_lost = np.zeros(len(grid))
    for obstacle in obstacles:
        elevation = obstacle_elevation_deg(obstacle)
        half = obstacle_half_width_deg(obstacle)
        low, high = obstacle.azimuth_deg - half, obstacle.azimuth_deg + half
        blocked = _within_azimuth_range(sun_az, low, high) & (sun_el > 0) & (sun_el < elevation)
        lost = np.where(blocked, np.maximum(lost, obstacle.affected_fraction), lost)
        in_range = _within_azimuth_range(grid, low, high)
        sky_lost = math.sin(math.radians(elevation)) ** 2 * obstacle.affected_fraction
        diffuse_lost = np.where(in_range, np.maximum(diffuse_lost, sky_lost), diffuse_lost)
    shaded_hours = float(((lost > 0) & (sun_el > 0)).sum() * step_hours)
    return NearShading(
        beam_factor=pd.Series(1.0 - lost, index=index),
        diffuse_factor=float(1.0 - diffuse_lost.mean()),
        shaded_hours=shaded_hours,
    )
