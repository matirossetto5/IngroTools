"""Dimensionamiento de sistemas aislados (off-grid): banco de baterías por
autonomía y arreglo FV dimensionado por el mes más desfavorable."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.battery import Battery
from engine.catalog.panel import PVModule
from engine.climate.optimal_angle import OBJECTIVE_WORST_MONTH, find_optimal_tilt_azimuth
from engine.climate.weather import WeatherSeries
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_monthly_specific_yield_kwh_per_kwp_day,
)

DEFAULT_DESIGN_MARGIN = 1.1


@dataclass
class OffGridSizingResult:
    n_panels: int
    array_kwp: float
    tilt_deg: float
    azimuth_deg: float
    n_batteries: int
    battery_bank_usable_kwh: float
    worst_month_specific_yield_kwh_per_kwp_day: float
    required_kwp: float = 0.0
    """Potencia necesaria antes de redondear a paneles enteros."""
    design_margin: float = DEFAULT_DESIGN_MARGIN


def size_off_grid(
    daily_consumption_kwh: float,
    autonomy_days: float,
    weather: WeatherSeries,
    panel: PVModule,
    battery: Battery,
    tilt_deg: float | None = None,
    azimuth_deg: float | None = None,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    design_margin: float = DEFAULT_DESIGN_MARGIN,
) -> OffGridSizingResult:
    """Dimensiona un sistema aislado (o el subsistema FV+batería de un
    híbrido) a partir del consumo diario y los días de autonomía deseados.

    El arreglo FV se dimensiona para cubrir el consumo diario en el mes de
    peor producción específica (worst-month design), orientado por defecto
    para maximizar la producción de ese mes, con un margen de
    diseño (`design_margin`) sobre ese requerimiento. El banco de baterías
    se dimensiona para cubrir `autonomy_days` de consumo a capacidad útil."""
    if daily_consumption_kwh <= 0:
        raise ValueError("daily_consumption_kwh debe ser positivo")
    if autonomy_days <= 0:
        raise ValueError("autonomy_days debe ser positivo")

    if tilt_deg is None or azimuth_deg is None:
        # El mes más desfavorable manda: se busca la orientación que lo maximiza
        # (más inclinada que la óptima anual), así el arreglo necesario es menor.
        optimal = find_optimal_tilt_azimuth(weather, objective=OBJECTIVE_WORST_MONTH)
        tilt_deg = optimal.tilt_deg if tilt_deg is None else tilt_deg
        azimuth_deg = optimal.azimuth_deg if azimuth_deg is None else azimuth_deg

    monthly_yield = estimate_monthly_specific_yield_kwh_per_kwp_day(
        weather, tilt_deg, azimuth_deg, performance_ratio
    )
    worst_month_yield = float(monthly_yield.min())
    if worst_month_yield <= 0:
        raise ValueError("La producción específica del mes más desfavorable es cero o negativa")

    required_kwp = (daily_consumption_kwh * design_margin) / worst_month_yield
    n_panels = max(1, math.ceil(required_kwp * 1000 / panel.stc_power_w))
    array_kwp = n_panels * panel.stc_power_w / 1000

    required_usable_kwh = daily_consumption_kwh * autonomy_days
    n_batteries = max(1, math.ceil(required_usable_kwh / battery.usable_capacity_kwh))
    battery_bank_usable_kwh = n_batteries * battery.usable_capacity_kwh

    return OffGridSizingResult(
        n_panels=n_panels,
        array_kwp=array_kwp,
        tilt_deg=tilt_deg,
        azimuth_deg=azimuth_deg,
        n_batteries=n_batteries,
        battery_bank_usable_kwh=battery_bank_usable_kwh,
        worst_month_specific_yield_kwh_per_kwp_day=worst_month_yield,
        required_kwp=required_kwp,
        design_margin=design_margin,
    )
