"""Valorización mensual de la energía con una tarifa real: cargo fijo,
tramos de precio por consumo mensual e impuestos, más los esquemas de
excedentes (net metering con créditos que se arrastran de mes a mes, net
billing o sin remuneración).

El ahorro es la diferencia entre la factura sin solar y la factura con
solar, mes a mes; así el cargo fijo no se "ahorra" y los tramos más caros
(los de mayor consumo) son los primeros que el sistema deja de pagar."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import pandas as pd

from engine.financial.tariff import CompensationScheme


@dataclass
class TariffStructure:
    variable_price_per_kwh: float
    """Precio del kWh (del primer tramo si hay tramos)."""
    fixed_charge_per_month: float = 0.0
    tier1_limit_kwh_per_month: float | None = None
    """Hasta cuántos kWh/mes rige `variable_price_per_kwh`; el resto paga `tier2_price_per_kwh`."""
    tier2_price_per_kwh: float | None = None
    tax_rate: float = 0.0
    """Impuestos sobre energía + cargo fijo (fracción, p. ej. 0,21 de IVA)."""

    def __post_init__(self) -> None:
        if min(self.variable_price_per_kwh, self.fixed_charge_per_month, self.tax_rate) < 0:
            raise ValueError("Precios, cargo fijo e impuestos no pueden ser negativos")
        if (self.tier1_limit_kwh_per_month is None) != (self.tier2_price_per_kwh is None):
            raise ValueError("Definí el límite del tramo 1 y el precio del tramo 2 juntos")

    def monthly_bill(self, kwh: float) -> float:
        kwh = max(0.0, kwh)
        if self.tier1_limit_kwh_per_month is None:
            energy = kwh * self.variable_price_per_kwh
        else:
            first = min(kwh, self.tier1_limit_kwh_per_month)
            energy = first * self.variable_price_per_kwh + (kwh - first) * self.tier2_price_per_kwh
        return (energy + self.fixed_charge_per_month) * (1 + self.tax_rate)

    def marginal_price(self, kwh: float) -> float:
        """Precio del próximo kWh (con impuestos) cuando el consumo mensual es `kwh`."""
        if self.tier1_limit_kwh_per_month is not None and kwh >= self.tier1_limit_kwh_per_month:
            return self.tier2_price_per_kwh * (1 + self.tax_rate)
        return self.variable_price_per_kwh * (1 + self.tax_rate)

    def escalated(self, factor: float) -> TariffStructure:
        return TariffStructure(
            self.variable_price_per_kwh * factor,
            self.fixed_charge_per_month * factor,
            self.tier1_limit_kwh_per_month,
            None if self.tier2_price_per_kwh is None else self.tier2_price_per_kwh * factor,
            self.tax_rate,
        )


def monthly_energy_savings(
    consumption: Sequence[float],
    imported: Sequence[float],
    exported: Sequence[float],
    tariff: TariffStructure,
    scheme: CompensationScheme,
    export_price_per_kwh: float = 0.0,
) -> float:
    """Ahorro anual [moneda] = facturas sin solar − facturas con solar (+ venta
    de excedentes en net billing). Las tres series tienen 12 valores [kWh]."""
    baseline = sum(tariff.monthly_bill(c) for c in consumption)
    credit = 0.0
    with_solar = 0.0
    for imp, exp in zip(imported, exported, strict=True):
        if scheme == CompensationScheme.NET_METERING:
            available = exp + credit
            offset = min(imp, available)
            credit = available - offset
            with_solar += tariff.monthly_bill(imp - offset)
        elif scheme == CompensationScheme.NET_BILLING:
            with_solar += tariff.monthly_bill(imp) - exp * export_price_per_kwh
        else:
            with_solar += tariff.monthly_bill(imp)
    return baseline - with_solar


def make_monthly_value_fn(
    monthly_balance: pd.DataFrame,
    tariff: TariffStructure,
    scheme: CompensationScheme,
    export_price_per_kwh: float = 0.0,
    annual_escalation: float = 0.0,
    consumption_growth_rate: float = 0.0,
) -> Callable[[int, float], float]:
    """Devuelve `fn(año, producción_kWh) -> valor anual` para el flujo de caja.

    Parte del balance mensual del año 1 (columnas production, consumption,
    self_consumed). Cada año escala la producción por la degradación (relación
    con la del año 1), mantiene la fracción autoconsumida de cada mes y hace
    crecer el consumo; tarifa y precio de inyección escalan con `annual_escalation`."""
    base_production = float(monthly_balance["production"].sum())
    production = monthly_balance["production"].to_numpy()
    consumption = monthly_balance["consumption"].to_numpy()
    self_consumed = monthly_balance["self_consumed"].to_numpy()

    def value_at(year: int, production_kwh: float) -> float:
        factor = production_kwh / base_production if base_production > 0 else 0.0
        growth = (1 + consumption_growth_rate) ** (year - 1)
        price_factor = (1 + annual_escalation) ** (year - 1)
        cons_y = consumption * growth
        prod_y = production * factor
        # La fracción autoconsumida de la producción se mantiene; nunca más que el consumo.
        self_y = pd.Series(self_consumed * factor).clip(upper=cons_y).to_numpy()
        return monthly_energy_savings(
            cons_y, cons_y - self_y, prod_y - self_y, tariff.escalated(price_factor), scheme,
            export_price_per_kwh * price_factor,
        )

    return value_at
