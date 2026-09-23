"""Cómputo y presupuesto: lista de materiales (BOM) con cantidades y costos."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BOMItem:
    category: str
    description: str
    quantity: float
    unit: str
    unit_cost: float = 0.0

    def __post_init__(self) -> None:
        if self.quantity < 0:
            raise ValueError("quantity no puede ser negativa")
        if self.unit_cost < 0:
            raise ValueError("unit_cost no puede ser negativo")

    @property
    def total_cost(self) -> float:
        return self.quantity * self.unit_cost


def total_bom_cost(items: list[BOMItem]) -> float:
    return sum(item.total_cost for item in items)
