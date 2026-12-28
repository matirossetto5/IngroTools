"""Métricas de desempeño a partir del resultado de una simulación horaria:
Performance Ratio, producción específica y factor de capacidad."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from engine.climate.weather import infer_step_hours
from engine.simulation.hourly_simulation import HourlySimulationResult

REFERENCE_IRRADIANCE_W_M2 = 1000.0


@dataclass
class AnnualProductionSummary:
    total_ac_energy_kwh: float
    """Energía AC neta: lo que entregan los inversores menos su consumo en espera."""
    total_dc_energy_kwh: float
    specific_yield_kwh_per_kwp: float
    performance_ratio: float
    capacity_factor: float
    inverter_standby_kwh: float = 0.0
    """Consumo anual de los inversores en espera (de noche), ya descontado."""
    bifacial_gain: float = 0.0
    """Irradiancia efectiva extra que aporta la cara trasera, como fracción de
    la delantera (0 si el panel no es bifacial o va sobre techo)."""


def net_hourly_production_kwh(result: HourlySimulationResult) -> pd.Series:
    """Energía por hora que se cruza con el consumo. Suma lo mismo que `total_ac_energy_kwh`: el consumo en espera de los
    inversores se descuenta a prorrata de la producción, para que el balance y el resumen den el mismo total."""
    gross = result.timeseries["ac_power_w"] * infer_step_hours(result.timeseries.index) / 1000.0
    total = float(gross.sum())
    return gross * (summarize_annual_production(result).total_ac_energy_kwh / total) if total > 0 else gross


def summarize_annual_production(result: HourlySimulationResult) -> AnnualProductionSummary:
    """Resume el resultado de `run_hourly_simulation` en las métricas
    estándar de desempeño de una planta FV."""
    freq_hours = infer_step_hours(result.timeseries.index)
    ts = result.timeseries

    standby_kwh = float((ts["inverter_standby_w"] * freq_hours / 1000.0).sum()) if "inverter_standby_w" in ts else 0.0
    total_ac_energy_kwh = float((ts["ac_power_w"] * freq_hours / 1000.0).sum()) - standby_kwh
    total_dc_energy_kwh = float((ts["dc_power_w"] * freq_hours / 1000.0).sum())
    bifacial_gain = 0.0
    if "rear_effective_w_m2" in ts:
        rear = float(ts["rear_effective_w_m2"].sum())
        front = float(ts["effective_irradiance_w_m2"].sum()) - rear
        bifacial_gain = rear / front if front > 0 else 0.0

    reference_yield_kwh_per_kwp = float(
        (ts["poa_global_w_m2"] * freq_hours / REFERENCE_IRRADIANCE_W_M2).sum()
    )
    specific_yield_kwh_per_kwp = total_ac_energy_kwh / result.array_kwp if result.array_kwp else 0.0
    performance_ratio = (
        specific_yield_kwh_per_kwp / reference_yield_kwh_per_kwp
        if reference_yield_kwh_per_kwp > 0
        else 0.0
    )

    total_hours = len(ts) * freq_hours
    capacity_factor = (
        total_ac_energy_kwh / (result.array_kwp * total_hours) if result.array_kwp and total_hours else 0.0
    )

    return AnnualProductionSummary(
        total_ac_energy_kwh=total_ac_energy_kwh,
        total_dc_energy_kwh=total_dc_energy_kwh,
        specific_yield_kwh_per_kwp=specific_yield_kwh_per_kwp,
        performance_ratio=performance_ratio,
        capacity_factor=capacity_factor,
        inverter_standby_kwh=standby_kwh,
        bifacial_gain=bifacial_gain,
    )
