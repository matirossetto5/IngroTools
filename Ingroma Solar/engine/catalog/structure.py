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
    def label(self) -> str:
        return MOUNTING_TYPE_LABELS[self]

    @property
    def is_tracker(self) -> bool:
        return self in (MountingType.TRACKER_1AXIS, MountingType.TRACKER_2AXIS)


MOUNTING_TYPE_LABELS = {
    MountingType.ROOF_PITCHED: "Techo inclinado",
    MountingType.ROOF_FLAT: "Techo plano",
    MountingType.GROUND_FIXED: "Suelo fijo",
    MountingType.TRACKER_1AXIS: "Seguidor 1 eje",
    MountingType.TRACKER_2AXIS: "Seguidor 2 ejes",
    MountingType.CARPORT: "Carport",
    MountingType.FACADE: "Fachada",
}


class MountingStructure(BaseModel):
    """Estructura de montaje (producto de catálogo). Las cargas de viento y
    nieve no se verifican: la app se usa solo para el diseño eléctrico."""

    name: str
    manufacturer: str = ""
    mounting_type: MountingType
    material: str = "aluminio"
    min_tilt_deg: float = Field(default=0, ge=0, le=90)
    max_tilt_deg: float = Field(default=90, ge=0, le=90)
