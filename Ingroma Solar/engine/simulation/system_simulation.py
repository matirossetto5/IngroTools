"""Simulación horaria de un `SystemSizing` completo: simula cada grupo de
inversores (con su configuración de strings y cantidad) y suma el resultado."""

from __future__ import annotations

import pandas as pd

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.weather import WeatherSeries
from engine.simulation.hourly_simulation import HourlySimulationResult, run_hourly_simulation
from engine.simulation.losses import LossParameters
from engine.sizing.system import SystemSizing


def simulate_system(
    weather: WeatherSeries,
    sizing: SystemSizing,
    panel: PVModule,
    inverter: Inverter,
    losses: LossParameters | None = None,
) -> HourlySimulationResult:
    losses = losses or LossParameters()
    parts = [
        run_hourly_simulation(
            weather, sizing.tilt_deg, sizing.azimuth_deg, panel, inverter,
            group.string_configuration, n_inverters=group.count, losses=losses,
        )
        for group in sizing.inverter_groups
    ]
    timeseries = parts[0].timeseries.copy()
    for part in parts[1:]:
        for column in ("dc_power_w", "ac_power_w"):
            timeseries[column] = timeseries[column] + part.timeseries[column]
    if sizing.tracker_gain != 1.0:
        # Aproximación del motor para seguidores: factor fijo sobre la producción a inclinación fija.
        for column in ("dc_power_w", "ac_power_w"):
            timeseries[column] = timeseries[column] * sizing.tracker_gain
    return HourlySimulationResult(
        timeseries=pd.DataFrame(timeseries),
        array_kwp=sum(p.array_kwp for p in parts),
        n_panels=sum(p.n_panels for p in parts),
        n_inverters=sum(p.n_inverters for p in parts),
    )
