"""Obstáculos cercanos cargados a mano (edificios, árboles, otras estructuras).
El horizonte lejano del terreno ya viene descontado en el clima de PVGIS; las
sombras de estos obstáculos las calcula `engine.simulation.shading`."""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, Field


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


def _within_azimuth_range(azimuths: np.ndarray, az_min: float, az_max: float) -> np.ndarray:
    """Máscara booleana para azimuts dentro de [az_min, az_max], con wraparound 0/360."""
    az_min_mod = az_min % 360
    az_max_mod = az_max % 360
    if az_min_mod <= az_max_mod:
        return (azimuths >= az_min_mod) & (azimuths <= az_max_mod)
    return (azimuths >= az_min_mod) | (azimuths <= az_max_mod)
