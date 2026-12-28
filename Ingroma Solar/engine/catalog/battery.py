"""Modelo de batería para sistemas off-grid/híbridos."""

from __future__ import annotations

import math
from enum import StrEnum

from pydantic import BaseModel, Field


class BatteryChemistry(StrEnum):
    LFP = "lfp"
    NMC = "nmc"
    LEAD_ACID = "lead_acid"
    OTHER = "other"

    @property
    def label(self) -> str:
        return CHEMISTRY_LABELS[self]


CHEMISTRY_LABELS = {
    BatteryChemistry.LFP: "Litio LFP",
    BatteryChemistry.NMC: "Litio NMC",
    BatteryChemistry.LEAD_ACID: "Plomo-ácido",
    BatteryChemistry.OTHER: "Otra",
}


class Battery(BaseModel):
    """Batería (o banco de baterías) para sistemas off-grid/híbridos."""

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

    @property
    def one_way_efficiency(self) -> float:
        """Eficiencia de cargar (o de descargar): la de ida y vuelta, repartida en partes iguales."""
        return math.sqrt(self.round_trip_efficiency)

    @property
    def deliverable_energy_kwh(self) -> float:
        """Energía que entrega una batería llena hasta su descarga máxima, ya con la pérdida al descargar."""
        return self.usable_capacity_kwh * self.one_way_efficiency

    def units_for(self, energy_kwh: float) -> int:
        """Baterías iguales que hacen falta para entregar `energy_kwh` con el banco lleno."""
        return max(1, math.ceil(energy_kwh / self.deliverable_energy_kwh - 1e-9))
