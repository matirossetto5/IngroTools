"""Despacho horario de una batería junto a la generación FV y la carga:
la producción abastece primero la carga, el sobrante carga la batería y el
déficit se cubre con la batería. Sirve para sistemas híbridos (el resto se
compra a la red) y aislados (el resto queda sin servir)."""

from __future__ import annotations

import math

import pandas as pd

from engine.catalog.battery import Battery
from engine.consumption.load_profile import EnergyBalance, balance_from_flows


def simulate_battery_dispatch(
    production_kwh: pd.Series,
    load_kwh: pd.Series,
    battery: Battery,
    n_batteries: int,
    timezone: str,
    initial_soc_fraction: float = 0.5,
) -> EnergyBalance:
    """Simula `n_batteries` baterías iguales. La eficiencia de ida y vuelta
    se reparte en partes iguales entre carga y descarga. Devuelve el
    `EnergyBalance` (autoconsumo = consumo servido por FV directa o batería;
    `imported_kwh` = consumo no cubierto por FV+batería)."""
    if n_batteries <= 0:
        raise ValueError("n_batteries debe ser positivo")
    if not production_kwh.index.equals(load_kwh.index):
        raise ValueError("production_kwh y load_kwh deben tener el mismo índice")
    if not 0 <= initial_soc_fraction <= 1:
        raise ValueError("initial_soc_fraction debe estar en [0, 1]")

    index = production_kwh.index
    dt_hours = (index[1] - index[0]).total_seconds() / 3600.0 if len(index) > 1 else 1.0
    capacity = n_batteries * battery.usable_capacity_kwh
    eta = math.sqrt(battery.round_trip_efficiency)
    max_charge = n_batteries * battery.max_charge_power_kw * dt_hours
    max_discharge = n_batteries * battery.max_discharge_power_kw * dt_hours

    soc = capacity * initial_soc_fraction
    served = []
    for prod, load in zip(production_kwh.to_numpy(), load_kwh.to_numpy(), strict=True):
        direct = min(prod, load)
        surplus = prod - direct
        deficit = load - direct
        if surplus > 0 and soc < capacity:
            charge = min(surplus, max_charge, (capacity - soc) / eta)
            soc += charge * eta
        delivered = 0.0
        if deficit > 0 and soc > 0:
            delivered = min(deficit, max_discharge, soc * eta)
            soc -= delivered / eta
        served.append(direct + delivered)

    return balance_from_flows(production_kwh, load_kwh, pd.Series(served, index=index), timezone)
