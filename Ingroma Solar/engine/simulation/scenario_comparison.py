"""Comparación de escenarios de diseño (distintas inclinaciones, paneles,
inversores o configuraciones) sobre el mismo sitio y clima."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.weather import WeatherSeries
from engine.simulation.hourly_simulation import run_hourly_simulation
from engine.simulation.losses import LossParameters
from engine.simulation.performance import summarize_annual_production
from engine.sizing.string_config import StringConfiguration


@dataclass
class Scenario:
    name: str
    tilt_deg: float
    azimuth_deg: float
    panel: PVModule
    inverter: Inverter
    string_configuration: StringConfiguration
    n_inverters: int = 1
    losses: LossParameters | None = None


def compare_scenarios(weather: WeatherSeries, scenarios: list[Scenario]) -> pd.DataFrame:
    """Simula cada escenario y devuelve una tabla comparativa ordenada por
    producción específica (kWh/kWp) descendente."""
    if not scenarios:
        raise ValueError("scenarios no puede estar vacío")

    rows = []
    for scenario in scenarios:
        result = run_hourly_simulation(
            weather=weather,
            tilt_deg=scenario.tilt_deg,
            azimuth_deg=scenario.azimuth_deg,
            panel=scenario.panel,
            inverter=scenario.inverter,
            string_configuration=scenario.string_configuration,
            n_inverters=scenario.n_inverters,
            losses=scenario.losses,
        )
        summary = summarize_annual_production(result)
        rows.append(
            {
                "scenario": scenario.name,
                "array_kwp": result.array_kwp,
                "total_ac_energy_kwh": summary.total_ac_energy_kwh,
                "specific_yield_kwh_per_kwp": summary.specific_yield_kwh_per_kwp,
                "performance_ratio": summary.performance_ratio,
                "capacity_factor": summary.capacity_factor,
            }
        )

    return pd.DataFrame(rows).sort_values("specific_yield_kwh_per_kwp", ascending=False).reset_index(
        drop=True
    )
