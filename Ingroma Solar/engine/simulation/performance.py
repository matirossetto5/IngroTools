"""Métricas de desempeño a partir del resultado de una simulación horaria:
Performance Ratio, producción específica y factor de capacidad."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from engine.simulation.hourly_simulation import HourlySimulationResult

REFERENCE_IRRADIANCE_W_M2 = 1000.0


@dataclass
class AnnualProductionSummary:
    total_ac_energy_kwh: float
    total_dc_energy_kwh: float
    specific_yield_kwh_per_kwp: float
    performance_ratio: float
    capacity_factor: float


def _infer_freq_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    return (index[1] - index[0]).total_seconds() / 3600.0


def summarize_annual_production(result: HourlySimulationResult) -> AnnualProductionSummary:
    """Resume el resultado de `run_hourly_simulation` en las métricas
    estándar de desempeño de una planta FV."""
    freq_hours = _infer_freq_hours(result.timeseries.index)
    ts = result.timeseries

    total_ac_energy_kwh = float((ts["ac_power_w"] * freq_hours / 1000.0).sum())
    total_dc_energy_kwh = float((ts["dc_power_w"] * freq_hours / 1000.0).sum())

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
    )
