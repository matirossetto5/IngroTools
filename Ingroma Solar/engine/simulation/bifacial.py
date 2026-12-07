"""Irradiancia sobre la cara trasera de paneles bifaciales (modelo de filas
infinitas de pvlib, `pvlib.bifacial.infinite_sheds`): la luz que refleja el
suelo y el cielo que se ve entre filas llega a la cara de atrás, y el panel
la convierte con su bifacialidad.

Solo tiene sentido en estructura abierta (suelo, techo plano con soporte,
seguidores): un panel apoyado sobre un techo inclinado casi no recibe luz por
atrás, y ahí no se aplica (ver `simulate_system`)."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pvlib.bifacial import infinite_sheds

from engine.catalog.structure import MountingType
from engine.climate.plane_of_array import surface_orientation
from engine.climate.weather import WeatherSeries

DEFAULT_MOUNTING_HEIGHT_M = 1.0
"""Altura del centro del panel sobre el suelo en una estructura fija típica."""
DEFAULT_TRACKER_HEIGHT_M = 1.5
"""Altura del eje de un seguidor típico."""
DEFAULT_REAR_LOSS = 0.10
"""Pérdidas propias de la cara trasera: sombra de la estructura (largueros,
tubo del seguidor) y desparejo de irradiancia entre celdas."""
DEFAULT_COLLECTOR_WIDTH_M = 2.0
"""Ancho de la fila en el plano (un panel en vertical) si el panel no trae medidas."""


@dataclass(frozen=True)
class BifacialParameters:
    gcr: float
    """Fracción de suelo cubierta por las filas (ancho de fila / separación)."""
    height_m: float = DEFAULT_MOUNTING_HEIGHT_M
    collector_width_m: float = DEFAULT_COLLECTOR_WIDTH_M
    rear_loss: float = DEFAULT_REAR_LOSS

    def __post_init__(self) -> None:
        if not 0 < self.gcr < 1:
            raise ValueError("El GCR debe estar entre 0 y 1")
        if self.height_m <= 0 or self.collector_width_m <= 0:
            raise ValueError("La altura y el ancho de la fila deben ser positivos")
        if not 0 <= self.rear_loss < 1:
            raise ValueError("La pérdida de la cara trasera debe estar en [0, 1)")

    @property
    def pitch_m(self) -> float:
        return self.collector_width_m / self.gcr


def rear_irradiance_w_m2(
    weather: WeatherSeries, tilt_deg: float, azimuth_deg: float, mounting_type: MountingType | None,
    params: BifacialParameters, albedo: float,
) -> pd.Series:
    """Irradiancia sobre la cara trasera [W/m²], instante a instante (memorizada en la serie)."""
    tracker = mounting_type if mounting_type is not None and mounting_type.is_tracker else None
    key = (
        "rear", tracker.value if tracker else "fixed",
        None if tracker else round(float(tilt_deg), 6), None if tracker else round(float(azimuth_deg), 6),
        round(params.gcr, 4), round(params.height_m, 3), round(params.collector_width_m, 3), round(albedo, 4),
    )

    def compute() -> pd.Series:
        solar_pos = weather.solar_position()
        surface_tilt, surface_azimuth = surface_orientation(weather, tilt_deg, azimuth_deg, tracker, params.gcr)
        data = weather.data
        result = infinite_sheds.get_irradiance(
            surface_tilt, surface_azimuth, solar_pos["apparent_zenith"], solar_pos["azimuth"],
            params.gcr, params.height_m, params.pitch_m, data["ghi"], data["dhi"], data["dni"], albedo,
        )
        return pd.Series(result["poa_back"], index=data.index).fillna(0.0).clip(lower=0.0)

    return weather.cached(key, compute)
