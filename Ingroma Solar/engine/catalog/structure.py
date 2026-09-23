"""Modelo de estructura de montaje."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class MountingType(StrEnum):
    ROOF_PITCHED = "roof_pitched"
    ROOF_FLAT = "roof_flat"
    GROUND_FIXED = "ground_fixed"
    TRACKER_1AXIS = "tracker_1axis"
    TRACKER_2AXIS = "tracker_2axis"
    CARPORT = "carport"
    FACADE = "facade"

    @property
    def is_tracker(self) -> bool:
        return self in (MountingType.TRACKER_1AXIS, MountingType.TRACKER_2AXIS)


class MountingStructure(BaseModel):
    """Estructura de montaje. Los valores de carga máxima se usan en el
    cálculo estructural/mecánico (Etapa 5); aquí solo se cataloga el producto."""

    name: str
    manufacturer: str = ""
    mounting_type: MountingType
    material: str = "aluminio"

    max_wind_speed_kmh: float = Field(gt=0)
    max_snow_load_kg_m2: float | None = Field(default=None, gt=0)
    max_module_weight_kg_m2: float | None = Field(default=None, gt=0)

    min_tilt_deg: float = Field(default=0, ge=0, le=90)
    max_tilt_deg: float = Field(default=90, ge=0, le=90)
