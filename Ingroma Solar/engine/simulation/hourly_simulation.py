"""Simulación energética horaria completa: irradiancia POA con pérdidas por
reflexión (IAM), temperatura de celda, potencia DC (modelo de un diodo) y
potencia AC (modelo Sandia), con las pérdidas de sistema de la Etapa 6
aplicadas en cada etapa correspondiente."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pvlib import iam, irradiance

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.solar_position import compute_solar_position
from engine.climate.weather import WeatherSeries
from engine.simulation.cell_temperature import compute_cell_temperature
from engine.simulation.losses import LossParameters
from engine.sizing.string_config import StringConfiguration

DEFAULT_ALBEDO = 0.2
DEFAULT_IAM_B = 0.05


@dataclass
class HourlySimulationResult:
    timeseries: pd.DataFrame
    """Índice horario con columnas: poa_global, effective_irradiance,
    cell_temperature, dc_power_w, ac_power_w (para todo el arreglo)."""
    array_kwp: float
    n_panels: int
    n_inverters: int


def _effective_irradiance_w_m2(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    losses: LossParameters,
    albedo: float,
    iam_b: float,
) -> tuple[pd.Series, pd.Series]:
    solar_pos = compute_solar_position(weather.site, weather.data.index)
    poa = irradiance.get_total_irradiance(
        surface_tilt=tilt_deg,
        surface_azimuth=azimuth_deg,
        solar_zenith=solar_pos["apparent_zenith"],
        solar_azimuth=solar_pos["azimuth"],
        dni=weather.data["dni"],
        ghi=weather.data["ghi"],
        dhi=weather.data["dhi"],
        albedo=albedo,
        model="isotropic",
    )
    aoi = irradiance.aoi(
        tilt_deg, azimuth_deg, solar_pos["apparent_zenith"], solar_pos["azimuth"]
    )
    iam_factor = iam.ashrae(aoi, b=iam_b).clip(lower=0.0, upper=1.0)

    # Pérdida de reflexión (IAM) sobre la componente directa; la difusa se
    # aproxima sin corrección adicional (simplificación estándar).
    poa_after_iam = poa["poa_direct"] * iam_factor + poa["poa_diffuse"]
    effective_irradiance = poa_after_iam * losses.irradiance_derate

    return poa["poa_global"], effective_irradiance.clip(lower=0.0)


def run_hourly_simulation(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    panel: PVModule,
    inverter: Inverter,
    string_configuration: StringConfiguration,
    n_inverters: int = 1,
    losses: LossParameters | None = None,
    albedo: float = DEFAULT_ALBEDO,
    iam_b: float = DEFAULT_IAM_B,
) -> HourlySimulationResult:
    """Simula, hora a hora, la producción de un arreglo compuesto por
    `n_inverters` inversores, cada uno con la `string_configuration` dada
    (paneles por string x strings por MPPT)."""
    if n_inverters <= 0:
        raise ValueError("n_inverters debe ser positivo")

    losses = losses or LossParameters()

    poa_global, effective_irradiance = _effective_irradiance_w_m2(
        weather, tilt_deg, azimuth_deg, losses, albedo, iam_b
    )
    cell_temperature = compute_cell_temperature(
        poa_global, weather.data["temp_air"], weather.data["wind_speed"]
    )

    module_result = panel.iv_curve(effective_irradiance, cell_temperature)

    panels_per_inverter = string_configuration.panels_per_string * string_configuration.strings_per_mppt
    n_panels = panels_per_inverter * n_inverters

    dc_power_per_inverter_w = module_result["p_mp"] * panels_per_inverter * losses.dc_power_derate
    v_dc_per_inverter = module_result["v_mp"] * string_configuration.panels_per_string

    ac_power_per_inverter_w = pd.Series(
        inverter.ac_power(v_dc_per_inverter.to_numpy(), dc_power_per_inverter_w.to_numpy()),
        index=weather.data.index,
    ).clip(lower=0.0)

    ac_power_w = ac_power_per_inverter_w * n_inverters * losses.ac_power_derate
    dc_power_w = dc_power_per_inverter_w * n_inverters

    timeseries = pd.DataFrame(
        {
            "poa_global_w_m2": poa_global,
            "effective_irradiance_w_m2": effective_irradiance,
            "cell_temperature_c": cell_temperature,
            "dc_power_w": dc_power_w,
            "ac_power_w": ac_power_w,
        }
    )

    return HourlySimulationResult(
        timeseries=timeseries,
        array_kwp=n_panels * panel.stc_power_w / 1000,
        n_panels=n_panels,
        n_inverters=n_inverters,
    )
