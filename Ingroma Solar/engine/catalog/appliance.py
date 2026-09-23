"""Modelo de electrodoméstico/artefacto, para estimar el consumo anual de
un proyecto a partir de su carga en vez de una factura o un total a mano."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Appliance(BaseModel):
    """Electrodoméstico o artefacto de consumo, con su potencia típica y
    uso diario por defecto (editables por ítem al armar la carga de un
    proyecto)."""

    name: str
    category: str = "General"
    typical_power_w: float = Field(gt=0)
    default_hours_per_day: float = Field(default=1.0, ge=0, le=24)

    @property
    def daily_kwh(self) -> float:
        return self.typical_power_w * self.default_hours_per_day / 1000.0


GENERIC_APPLIANCES: list[Appliance] = [
    Appliance(name="Heladera con freezer", category="Cocina", typical_power_w=150, default_hours_per_day=24),
    Appliance(name="Freezer horizontal", category="Cocina", typical_power_w=200, default_hours_per_day=24),
    Appliance(name="Aire acondicionado 3000 W (frío/calor)", category="Climatización", typical_power_w=3000, default_hours_per_day=4),
    Appliance(name="Calefactor eléctrico", category="Climatización", typical_power_w=2000, default_hours_per_day=3),
    Appliance(name="Termotanque eléctrico", category="Agua caliente", typical_power_w=2000, default_hours_per_day=2),
    Appliance(name="Lavarropas", category="Lavado", typical_power_w=500, default_hours_per_day=0.7),
    Appliance(name="Secarropas", category="Lavado", typical_power_w=2200, default_hours_per_day=0.5),
    Appliance(name="Lavavajillas", category="Cocina", typical_power_w=1800, default_hours_per_day=0.5),
    Appliance(name="Horno eléctrico", category="Cocina", typical_power_w=2200, default_hours_per_day=0.5),
    Appliance(name="Microondas", category="Cocina", typical_power_w=1100, default_hours_per_day=0.3),
    Appliance(name="Televisor LED", category="Entretenimiento", typical_power_w=100, default_hours_per_day=4),
    Appliance(name="Computadora de escritorio", category="Oficina", typical_power_w=200, default_hours_per_day=5),
    Appliance(name="Notebook", category="Oficina", typical_power_w=65, default_hours_per_day=5),
    Appliance(name="Router / módem", category="Oficina", typical_power_w=10, default_hours_per_day=24),
    Appliance(name="Iluminación LED (por ambiente)", category="Iluminación", typical_power_w=15, default_hours_per_day=5),
    Appliance(name="Bomba de agua", category="Agua", typical_power_w=750, default_hours_per_day=1),
    Appliance(name="Cargador de vehículo eléctrico", category="Movilidad", typical_power_w=7000, default_hours_per_day=2),
    Appliance(name="Pileta: bomba de filtrado", category="Exterior", typical_power_w=750, default_hours_per_day=6),
]
