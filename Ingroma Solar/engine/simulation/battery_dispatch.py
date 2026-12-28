"""Despacho horario de una batería junto a la generación FV y la carga:
la producción abastece primero la carga, el sobrante carga la batería y el
déficit se cubre con la batería. Sirve para sistemas híbridos (el resto se
compra a la red) y aislados (el resto queda sin servir)."""

from __future__ import annotations

import dataclasses
import math

import pandas as pd

from engine.catalog.battery import Battery, BatteryChemistry
from engine.consumption.load_profile import EnergyBalance, balance_from_flows


def simulate_battery_dispatch(
    production_kwh: pd.Series,
    load_kwh: pd.Series,
    battery: Battery,
    n_batteries: int,
    timezone: str,
    initial_soc_fraction: float | None = None,
) -> EnergyBalance:
    """Simula `n_batteries` baterías iguales. La eficiencia de ida y vuelta
    se reparte en partes iguales entre carga y descarga. Devuelve el
    `EnergyBalance` (autoconsumo = consumo servido por FV directa o batería;
    `imported_kwh` = consumo no cubierto por FV+batería; `exported_kwh` = lo
    que de verdad sale a la red; `battery_losses_kwh` = lo que se pierde en la
    batería). Sin `initial_soc_fraction` el año empieza con la carga con la que
    termina (como si se repitiera), así no aparece ni desaparece energía."""
    if n_batteries <= 0:
        raise ValueError("n_batteries debe ser positivo")
    if not production_kwh.index.equals(load_kwh.index):
        raise ValueError("production_kwh y load_kwh deben tener el mismo índice")
    if initial_soc_fraction is not None and not 0 <= initial_soc_fraction <= 1:
        raise ValueError("initial_soc_fraction debe estar en [0, 1]")

    index = production_kwh.index
    dt_hours = (index[1] - index[0]).total_seconds() / 3600.0 if len(index) > 1 else 1.0
    capacity = n_batteries * battery.usable_capacity_kwh
    eta = battery.one_way_efficiency
    max_charge = n_batteries * battery.max_charge_power_kw * dt_hours
    max_discharge = n_batteries * battery.max_discharge_power_kw * dt_hours

    hours = list(zip(production_kwh.to_list(), load_kwh.to_list(), strict=True))

    def run(soc: float) -> tuple[list[float], list[float], float, float, float]:
        served, exported = [], []
        charged = discharged = 0.0
        for prod, load in hours:
            direct = min(prod, load)
            surplus, deficit = prod - direct, load - direct
            charge = delivered = 0.0
            if surplus > 0 and soc < capacity:
                charge = min(surplus, max_charge, (capacity - soc) / eta)
                soc += charge * eta
            elif deficit > 0 and soc > 0:
                delivered = min(deficit, max_discharge, soc * eta)
                soc -= delivered / eta
            charged += charge
            discharged += delivered
            served.append(direct + delivered)
            exported.append(surplus - charge)
        return served, exported, charged, discharged, soc

    start = capacity * (0.5 if initial_soc_fraction is None else initial_soc_fraction)
    if initial_soc_fraction is None:
        start = run(start)[-1]
    served, exported, charged, discharged, end = run(start)
    balance = balance_from_flows(
        production_kwh, load_kwh, pd.Series(served, index=index), timezone, pd.Series(exported, index=index)
    )
    return dataclasses.replace(
        balance, battery_discharged_kwh=discharged, battery_losses_kwh=max(0.0, charged - discharged - (end - start))
    )


DEFAULT_CYCLE_LIFE = {
    BatteryChemistry.LFP: 6000, BatteryChemistry.NMC: 4000, BatteryChemistry.LEAD_ACID: 1200,
    BatteryChemistry.OTHER: 3000,
}
"""Ciclos hasta fin de vida (≈ 70-80 % de capacidad) cuando la ficha no los trae."""

CALENDAR_LIFE_YEARS = {
    BatteryChemistry.LFP: 15, BatteryChemistry.NMC: 12, BatteryChemistry.LEAD_ACID: 6, BatteryChemistry.OTHER: 10,
}
"""Vida por envejecimiento aunque casi no se cicle."""


def battery_life_years(battery: Battery, n_batteries: int, discharged_kwh_per_year: float) -> float:
    """Años hasta reemplazar el banco: lo que llegue primero entre los ciclos
    de la ficha (o típicos de la química) al ritmo de ciclos equivalentes
    simulado (energía entregada / capacidad útil) y la vida calendario."""
    calendar = float(CALENDAR_LIFE_YEARS[battery.chemistry])
    usable = battery.usable_capacity_kwh * max(1, n_batteries)
    cycles_per_year = discharged_kwh_per_year / usable if usable > 0 else 0.0
    if cycles_per_year <= 0:
        return calendar
    cycle_life = battery.cycle_life or DEFAULT_CYCLE_LIFE[battery.chemistry]
    return min(calendar, cycle_life / cycles_per_year)


def battery_replacement_years(life_years: float, project_lifetime_years: int) -> tuple[int, ...]:
    """Años (1-indexados) en que se reemplaza el banco dentro de la vida del
    proyecto: al final de cada período de vida, redondeado hacia abajo (del
    lado conservador). Sin reemplazos si dura todo el proyecto."""
    interval = max(1, math.floor(life_years))
    return tuple(range(interval, project_lifetime_years, interval))
