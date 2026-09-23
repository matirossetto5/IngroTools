"""Modelos de cableado y protecciones (usados por el cálculo eléctrico, Etapa 4)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

COPPER_RESISTIVITY_OHM_MM2_PER_M = 0.0172
ALUMINUM_RESISTIVITY_OHM_MM2_PER_M = 0.0282


class ConductorMaterial(StrEnum):
    COPPER = "copper"
    ALUMINUM = "aluminum"


class CableSpec(BaseModel):
    """Especificación de un conductor (cable DC o AC)."""

    name: str
    material: ConductorMaterial = ConductorMaterial.COPPER
    cross_section_mm2: float = Field(gt=0)
    max_current_a: float = Field(gt=0)
    max_voltage_v: float = Field(gt=0)
    insulation_temp_rating_c: float = 90.0

    @property
    def resistivity_ohm_mm2_per_m(self) -> float:
        return (
            COPPER_RESISTIVITY_OHM_MM2_PER_M
            if self.material == ConductorMaterial.COPPER
            else ALUMINUM_RESISTIVITY_OHM_MM2_PER_M
        )


class ProtectionType(StrEnum):
    FUSE = "fuse"
    CIRCUIT_BREAKER = "circuit_breaker"
    SURGE_PROTECTOR = "surge_protector"
    DISCONNECT_SWITCH = "disconnect_switch"


class ProtectionDevice(BaseModel):
    """Dispositivo de protección eléctrica (fusible, interruptor, DPS, seccionador)."""

    name: str
    manufacturer: str = ""
    protection_type: ProtectionType
    rated_current_a: float | None = Field(default=None, gt=0)
    rated_voltage_v: float | None = Field(default=None, gt=0)
    breaking_capacity_ka: float | None = Field(default=None, gt=0)
