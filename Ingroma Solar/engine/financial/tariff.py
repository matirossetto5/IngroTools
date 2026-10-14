"""Tarifa eléctrica y esquema de compensación por excedentes, usados para
valorizar la energía producida (ahorro por autoconsumo + venta/compensación
de excedentes inyectados a la red)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CompensationScheme(StrEnum):
    NET_METERING = "net_metering"
    """El excedente exportado compensa consumo futuro al mismo precio de compra (1:1),
    hasta el consumo comprado a la red: el excedente por encima del consumo no se paga."""
    NET_BILLING = "net_billing"
    """El excedente exportado se remunera a un precio de inyección propio (`export_price_per_kwh`)."""
    SELF_CONSUMPTION_ONLY = "self_consumption_only"
    """El excedente exportado no se remunera (esquema de varias jurisdicciones argentinas
    en etapas tempranas de generación distribuida)."""


@dataclass
class ElectricityTariff:
    energy_price_per_kwh: float
    """Precio de la energía comprada a la red (define el ahorro por autoconsumo)."""
    export_price_per_kwh: float = 0.0
    """Precio de inyección, solo usado con `NET_BILLING`."""
    annual_escalation: float = 0.0
    """Incremento anual esperado de la tarifa."""
    compensation_scheme: CompensationScheme = CompensationScheme.SELF_CONSUMPTION_ONLY

    def __post_init__(self) -> None:
        if self.energy_price_per_kwh < 0 or self.export_price_per_kwh < 0:
            raise ValueError("Los precios de energía no pueden ser negativos")

    def prices_at_year(self, year: int) -> tuple[float, float]:
        """Precio de energía y de exportación en el año dado (1-indexado),
        aplicando la escalación anual desde el año 1."""
        factor = (1 + self.annual_escalation) ** (year - 1)
        return self.energy_price_per_kwh * factor, self.export_price_per_kwh * factor


def compute_annual_energy_value(
    production_kwh: float,
    consumption_kwh: float,
    tariff: ElectricityTariff,
    year: int,
    self_consumption_ratio: float | None = None,
) -> float:
    """Valor monetario de la energía producida en un año: ahorro por
    autoconsumo más lo que corresponda por el excedente exportado según
    `tariff.compensation_scheme`.

    Si no se pasa `self_consumption_ratio`, se estima con un balance de
    energía anual simple: `min(producción, consumo)` se autoconsume (misma
    aproximación usada en el dimensionamiento de la Etapa 3). Pasar un
    `self_consumption_ratio` medido u obtenido de un cálculo horario
    (cruzando la Etapa 6 con una curva de carga) da un resultado más preciso."""
    if production_kwh < 0 or consumption_kwh < 0:
        raise ValueError("production_kwh y consumption_kwh no pueden ser negativos")
    if self_consumption_ratio is not None and not 0 <= self_consumption_ratio <= 1:
        raise ValueError("self_consumption_ratio debe estar en el rango [0, 1]")

    energy_price, export_price = tariff.prices_at_year(year)

    if self_consumption_ratio is None:
        self_consumed = min(production_kwh, consumption_kwh)
    else:
        self_consumed = min(production_kwh * self_consumption_ratio, production_kwh)
    surplus_kwh = max(0.0, production_kwh - self_consumed)

    savings = self_consumed * energy_price

    if tariff.compensation_scheme == CompensationScheme.NET_METERING:
        # El excedente sólo compensa consumo comprado a la red: lo que supera
        # el consumo anual no se paga (igual que la valorización mensual, donde
        # los créditos que sobran al final del año se pierden).
        compensable_kwh = min(surplus_kwh, max(0.0, consumption_kwh - self_consumed))
        export_value = compensable_kwh * energy_price
    elif tariff.compensation_scheme == CompensationScheme.NET_BILLING:
        export_value = surplus_kwh * export_price
    else:
        export_value = 0.0

    return savings + export_value
