"""Modelo de batería para sistemas off-grid/híbridos."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class BatteryChemistry(StrEnum):
    LFP = "lfp"
    NMC = "nmc"
    LEAD_ACID = "lead_acid"
    OTHER = "other"


class Battery(BaseModel):
    """Batería (o banco de baterías) para sistemas off-grid/híbridos.
    Los modelos de despacho/dimensionamiento detallados se agregan en la
    Etapa 3 (dimensionamiento) y Etapa 6 (simulación horaria)."""

    name: str
    manufacturer: str = ""
    chemistry: BatteryChemistry = BatteryChemistry.LFP

    nominal_capacity_kwh: float = Field(gt=0)
    nominal_voltage_v: float = Field(gt=0)
    max_dod: float = Field(gt=0, le=1, default=0.9, description="Profundidad de descarga máxima")
    round_trip_efficiency: float = Field(gt=0, le=1, default=0.95)
    max_charge_power_kw: float = Field(gt=0)
    max_discharge_power_kw: float = Field(gt=0)
    cycle_life: int | None = Field(default=None, gt=0)

    @property
    def usable_capacity_kwh(self) -> float:
        return self.nominal_capacity_kwh * self.max_dod
