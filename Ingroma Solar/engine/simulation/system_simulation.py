"""Simulación horaria de un `SystemSizing` completo: simula cada grupo de
inversores (con su configuración de strings y cantidad) y suma el resultado.

Todos los módulos comparten la orientación (o el seguidor), así que el punto
de operación del módulo (irradiancia, temperatura, curva I-V) se calcula una
vez y sólo el paso por los inversores se repite por grupo."""

from __future__ import annotations

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.horizon import Obstacle
from engine.climate.weather import WeatherSeries, infer_step_hours
from engine.simulation.cell_temperature import ThermalMounting
from engine.simulation.hourly_simulation import (
    HourlySimulationResult,
    build_timeseries,
    module_operating_point,
    simulate_inverter_group,
)
from engine.simulation.losses import LossParameters
from engine.simulation.shading import compute_near_shading
from engine.sizing.system import SystemSizing


def simulate_system(
    weather: WeatherSeries,
    sizing: SystemSizing,
    panel: PVModule,
    inverter: Inverter,
    losses: LossParameters | None = None,
    thermal_mounting: ThermalMounting | None = None,
    obstacles: list[Obstacle] | None = None,
) -> HourlySimulationResult:
    """`thermal_mounting` define cuánto se ventila el panel (temperatura de
    celda); si se omite, estructura abierta. `obstacles`: sombras cercanas
    (ver `engine.simulation.shading`)."""
    losses = losses or LossParameters()
    shading = (
        compute_near_shading(weather.solar_position(), obstacles, infer_step_hours(weather.data.index))
        if obstacles else None
    )
    point = module_operating_point(
        weather, sizing.tilt_deg, sizing.azimuth_deg, panel, losses,
        mounting_type=sizing.mounting_type, gcr=sizing.gcr,
        thermal_mounting=thermal_mounting or ThermalMounting.OPEN_RACK, shading=shading,
    )
    dc_total = ac_total = None
    n_panels = n_inverters = 0
    for group in sizing.inverter_groups:
        dc, ac = simulate_inverter_group(point, inverter, group.string_configuration, group.count, losses)
        dc_total = dc if dc_total is None else dc_total + dc
        ac_total = ac if ac_total is None else ac_total + ac
        cfg = group.string_configuration
        n_panels += cfg.panels_per_string * cfg.strings_per_inverter * group.count
        n_inverters += group.count
    if dc_total is None:
        raise ValueError("El dimensionamiento no tiene grupos de inversores")
    return HourlySimulationResult(
        timeseries=build_timeseries(point, dc_total, ac_total),
        array_kwp=n_panels * panel.stc_power_w / 1000,
        n_panels=n_panels,
        n_inverters=n_inverters,
    )
