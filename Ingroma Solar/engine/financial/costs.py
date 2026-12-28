"""Estructura de costos de inversión (CAPEX) y operación (OPEX)."""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass
class CapexBreakdown:
    """Desglose de la inversión inicial. Todos los valores en la misma
    moneda (la que use el resto del análisis económico)."""

    modules: float = 0.0
    inverters: float = 0.0
    batteries: float = 0.0
    structure: float = 0.0
    electrical_bos: float = 0.0
    """Balance of system eléctrico: cableado, protecciones, tablero, medidor."""
    installation_labor: float = 0.0
    engineering: float = 0.0
    other: float = 0.0

    def __post_init__(self) -> None:
        for f in fields(self):
            if getattr(self, f.name) < 0:
                raise ValueError(f"{f.name} no puede ser negativo")

    @property
    def total(self) -> float:
        return sum(getattr(self, f.name) for f in fields(self))

    def scaled(self, factor: float) -> CapexBreakdown:
        """El mismo desglose en otra moneda o con un margen."""
        return CapexBreakdown(**{f.name: getattr(self, f.name) * factor for f in fields(self)})

    def parts(self) -> list[tuple[str, float]]:
        """(rubro, monto) de lo que tiene costo."""
        return [(CAPEX_LABELS[f.name], getattr(self, f.name)) for f in fields(self) if getattr(self, f.name) > 0]


CAPEX_LABELS = {
    "modules": "Módulos", "inverters": "Inversores", "batteries": "Baterías", "structure": "Estructura",
    "electrical_bos": "BOS eléctrico", "installation_labor": "Mano de obra", "engineering": "Ingeniería", "other": "Otros",
}


@dataclass
class OpexParameters:
    """Costos anuales de operación y mantenimiento."""

    annual_om_cost: float
    """Costo de O&M del primer año (limpieza, mantenimiento preventivo, monitoreo)."""
    om_cost_escalation: float = 0.0
    """Incremento anual esperado del costo de O&M."""
    insurance_rate_of_capex: float = 0.0
    """Prima de seguro anual, como fracción del CAPEX total."""
    inverter_replacement_year: int | None = None
    """Año (1-indexado) en que se reemplazan los inversores; `None` = sin reemplazo.
    Los inversores suelen durar 10-15 años, menos que la vida útil del sistema."""
    inverter_replacement_cost: float = 0.0
    """Costo del reemplazo a precios de hoy; escala igual que el O&M."""
    battery_replacement_years: tuple[int, ...] = ()
    """Años (1-indexados) en que se reemplaza el banco de baterías."""
    battery_replacement_cost: float = 0.0
    """Costo de cada reemplazo de baterías a precios de hoy; escala igual que el O&M."""
    local_currency_drift: float = 0.0
    """Devaluación anual del peso cuando los costos están dolarizados: el costo en pesos
    sube con el tipo de cambio (el año 1 vale lo de hoy). 0 = costos en pesos nominales."""

    def __post_init__(self) -> None:
        if self.annual_om_cost < 0:
            raise ValueError("annual_om_cost no puede ser negativo")
        if self.insurance_rate_of_capex < 0:
            raise ValueError("insurance_rate_of_capex no puede ser negativo")
        if self.inverter_replacement_cost < 0:
            raise ValueError("inverter_replacement_cost no puede ser negativo")
        if self.inverter_replacement_year is not None and self.inverter_replacement_year < 1:
            raise ValueError("inverter_replacement_year debe ser 1 o mayor")
        if self.battery_replacement_cost < 0:
            raise ValueError("battery_replacement_cost no puede ser negativo")
        if any(year < 1 for year in self.battery_replacement_years):
            raise ValueError("Los años de reemplazo de baterías deben ser 1 o mayores")

    def annual_cost(self, capex_total: float, year: int) -> float:
        """Costo total de O&M + seguro (+ reemplazo de inversores y de baterías,
        los años que correspondan) para el año dado (1-indexado)."""
        escalation = (1 + self.om_cost_escalation) ** (year - 1)
        om = self.annual_om_cost * escalation
        insurance = capex_total * self.insurance_rate_of_capex
        replacement = self.inverter_replacement_cost * escalation if year == self.inverter_replacement_year else 0.0
        if year in self.battery_replacement_years:
            replacement += self.battery_replacement_cost * escalation
        drift = (1 + self.local_currency_drift) ** (year - 1)
        return (om + insurance + replacement) * drift
