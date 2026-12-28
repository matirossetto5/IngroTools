"""Modelos de cableado y protecciones del cálculo eléctrico."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

COPPER_RESISTIVITY_20C_OHM_MM2_PER_M = 0.0172
COPPER_TEMP_COEFFICIENT_PER_C = 0.00393
CONDUCTOR_SERVICE_TEMP_C = 70.0
"""Temperatura del conductor en servicio: la de un cable de PVC a plena carga, y la de un cable
solar al sol sobre el techo. A 20 °C la caída de tensión daría un 20 % menos que la real."""


def copper_resistivity(temp_c: float = CONDUCTOR_SERVICE_TEMP_C) -> float:
    """Resistividad del cobre [Ω·mm²/m] a la temperatura del conductor."""
    return COPPER_RESISTIVITY_20C_OHM_MM2_PER_M * (1 + COPPER_TEMP_COEFFICIENT_PER_C * (temp_c - 20.0))


COPPER_RESISTIVITY_OHM_MM2_PER_M = copper_resistivity()
"""Resistividad con la que se calcula la caída de tensión (cobre a `CONDUCTOR_SERVICE_TEMP_C`)."""


class CableSpec(BaseModel):
    """Especificación de un conductor de cobre (cable DC o AC)."""

    name: str
    cross_section_mm2: float = Field(gt=0)
    max_current_a: float = Field(gt=0)
    max_voltage_v: float = Field(gt=0)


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
