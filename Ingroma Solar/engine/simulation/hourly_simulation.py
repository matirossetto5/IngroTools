"""Simulación energética horaria completa: irradiancia POA con pérdidas por
reflexión (IAM), temperatura de celda, potencia DC (modelo de un diodo) y
potencia AC (modelo Sandia), con las pérdidas de sistema de la Etapa 6
aplicadas en cada etapa correspondiente.

Para seguidores solares la orientación del plano cambia hora a hora (ver
`engine.climate.plane_of_array`), así el recorte del inversor y el
Performance Ratio salen de la geometría real del seguidor."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pvlib import iam

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingType
from engine.climate.plane_of_array import (
    DEFAULT_SKY_MODEL,
    DEFAULT_TRACKER_GCR,
    plane_of_array_irradiance,
)
from engine.climate.weather import WeatherSeries
from engine.simulation.bifacial import BifacialParameters, rear_irradiance_w_m2
from engine.simulation.cell_temperature import (
    DEFAULT_THERMAL_MOUNTING,
    ThermalMounting,
    compute_cell_temperature,
)
from engine.simulation.losses import LossParameters
from engine.simulation.shading import NearShading
from engine.sizing.string_config import StringConfiguration

DEFAULT_ALBEDO = 0.2
DEFAULT_IAM_B = 0.05


@dataclass
class HourlySimulationResult:
    timeseries: pd.DataFrame
    """Índice horario con columnas: poa_global, effective_irradiance,
    cell_temperature, dc_power_w, ac_power_w e inverter_standby_w (para todo
    el arreglo). `ac_power_w` es lo que entregan los inversores (≥ 0);
    `inverter_standby_w` lo que consumen en espera, de noche o con muy poca
    potencia DC (Pnt del modelo Sandia), y que se toma de la red."""
    array_kwp: float
    n_panels: int
    n_inverters: int


@dataclass
class ModuleOperatingPoint:
    """Lo que vive cada módulo del arreglo hora a hora; no depende de cómo se
    agrupen los módulos en strings e inversores, así que se calcula una sola
    vez aunque el sistema tenga varios grupos de inversores."""

    poa_global_w_m2: pd.Series
    effective_irradiance_w_m2: pd.Series
    cell_temperature_c: pd.Series
    p_mp_w: pd.Series
    v_mp_v: pd.Series
    rear_effective_w_m2: pd.Series | None = None
    """Aporte de la cara trasera ya multiplicado por la bifacialidad y sus pérdidas
    (incluido en `effective_irradiance_w_m2`); `None` si el panel no es bifacial."""


def _effective_irradiance_w_m2(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    losses: LossParameters,
    albedo: float,
    iam_b: float,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
    shading: NearShading | None = None,
    sky_model: str = DEFAULT_SKY_MODEL,
) -> tuple[pd.Series, pd.Series]:
    poa = plane_of_array_irradiance(
        weather, tilt_deg, azimuth_deg, mounting_type, gcr, albedo=albedo, sky_model=sky_model
    )
    iam_factor = iam.ashrae(poa["aoi"], b=iam_b).clip(lower=0.0, upper=1.0)

    # Pérdida de reflexión (IAM) sobre la componente directa; la difusa se
    # aproxima sin corrección adicional (simplificación estándar).
    direct = poa["poa_direct"] * iam_factor
    diffuse = poa["poa_diffuse"]
    if shading is not None:  # obstáculos cercanos (engine.simulation.shading)
        direct = direct * shading.beam_factor
        diffuse = diffuse * shading.diffuse_factor
    poa_after_iam = direct + diffuse
    effective_irradiance = poa_after_iam * losses.irradiance_derate

    return poa["poa_global"], effective_irradiance.clip(lower=0.0)


def _module_efficiency(panel: PVModule) -> float:
    area = panel.area_m2
    if area and area > 0:
        return min(0.3, max(0.05, panel.stc_power_w / (1000 * area)))
    return 0.2


def module_operating_point(
    weather: WeatherSeries,
    tilt_deg: float,
    azimuth_deg: float,
    panel: PVModule,
    losses: LossParameters,
    albedo: float = DEFAULT_ALBEDO,
    iam_b: float = DEFAULT_IAM_B,
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
    thermal_mounting: ThermalMounting = DEFAULT_THERMAL_MOUNTING,
    shading: NearShading | None = None,
    bifacial: BifacialParameters | None = None,
    sky_model: str = DEFAULT_SKY_MODEL,
) -> ModuleOperatingPoint:
    """`bifacial`: geometría de las filas para sumar la cara trasera; solo se
    usa si el panel es bifacial (`PVModule.design_bifaciality` > 0)."""
    poa_global, effective_irradiance = _effective_irradiance_w_m2(
        weather, tilt_deg, azimuth_deg, losses, albedo, iam_b, mounting_type, gcr, shading, sky_model
    )
    rear_effective = None
    if bifacial is not None and panel.design_bifaciality > 0:
        rear = rear_irradiance_w_m2(weather, tilt_deg, azimuth_deg, mounting_type, bifacial, albedo)
        rear_effective = rear * panel.design_bifaciality * (1 - bifacial.rear_loss) * losses.irradiance_derate
        effective_irradiance = effective_irradiance + rear_effective
    cell_temperature = compute_cell_temperature(
        poa_global, weather.data["temp_air"], weather.data["wind_speed"], thermal_mounting,
        module_efficiency=_module_efficiency(panel),
    )
    # Sin irradiancia el módulo no entrega potencia: la curva I-V (lo más
    # costoso de la simulación) sólo se resuelve en las horas con sol.
    index = weather.data.index
    lit = (effective_irradiance > 0).to_numpy() & cell_temperature.notna().to_numpy()
    p_mp = np.zeros(len(index))
    v_mp = np.zeros(len(index))
    if lit.any():
        module_result = panel.iv_curve(effective_irradiance[lit], cell_temperature[lit])
        p_mp[lit] = np.asarray(module_result["p_mp"], dtype=float)
        v_mp[lit] = np.asarray(module_result["v_mp"], dtype=float)
    return ModuleOperatingPoint(
        poa_global_w_m2=poa_global,
        effective_irradiance_w_m2=effective_irradiance,
        cell_temperature_c=cell_temperature,
        p_mp_w=pd.Series(np.nan_to_num(p_mp), index=index),
        v_mp_v=pd.Series(np.nan_to_num(v_mp), index=index),
        rear_effective_w_m2=rear_effective,
    )


def simulate_inverter_group(
    operating_point: ModuleOperatingPoint,
    inverter: Inverter,
    string_configuration: StringConfiguration,
    n_inverters: int,
    losses: LossParameters,
) -> tuple[pd.Series, pd.Series]:
    """Potencia DC y AC [W] de `n_inverters` inversores iguales, cada uno con
    `string_configuration`. El inversor recorta su salida en su potencia AC
    nominal (modelo Sandia). El consumo en espera se obtiene aparte con
    `inverter_standby_power_w`."""
    if n_inverters <= 0:
        raise ValueError("n_inverters debe ser positivo")
    panels_per_inverter = string_configuration.panels_per_string * string_configuration.strings_per_inverter
    dc_power_per_inverter_w = operating_point.p_mp_w * panels_per_inverter * losses.dc_power_derate
    v_dc_per_inverter = operating_point.v_mp_v * string_configuration.panels_per_string

    ac_power_per_inverter_w = pd.Series(
        inverter.ac_power(v_dc_per_inverter.to_numpy(), dc_power_per_inverter_w.to_numpy()),
        index=dc_power_per_inverter_w.index,
    ).clip(lower=0.0)

    ac_power_w = ac_power_per_inverter_w * n_inverters * losses.ac_power_derate
    dc_power_w = dc_power_per_inverter_w * n_inverters
    return dc_power_w, ac_power_w


def inverter_standby_power_w(dc_power_w: pd.Series, inverter: Inverter, n_inverters: int) -> pd.Series:
    """Consumo en espera [W] de `n_inverters` inversores: Pnt en cada instante
    en que la potencia DC por inversor no alcanza la de arranque (Pso), como
    el modelo Sandia (que en esos instantes da −Pnt y la simulación recorta a 0)."""
    per_inverter_dc = dc_power_w / n_inverters
    return pd.Series(
        np.where(per_inverter_dc.to_numpy() < inverter.pso_w, inverter.pnt_w * n_inverters, 0.0),
        index=dc_power_w.index,
    )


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
    mounting_type: MountingType | None = None,
    gcr: float = DEFAULT_TRACKER_GCR,
    thermal_mounting: ThermalMounting = DEFAULT_THERMAL_MOUNTING,
    sky_model: str = DEFAULT_SKY_MODEL,
) -> HourlySimulationResult:
    """Simula, hora a hora, la producción de un arreglo compuesto por
    `n_inverters` inversores, cada uno con la `string_configuration` dada
    (paneles por string x strings por MPPT). Con `mounting_type` de seguidor,
    `tilt_deg`/`azimuth_deg` se ignoran y el plano sigue al sol."""
    if n_inverters <= 0:
        raise ValueError("n_inverters debe ser positivo")

    losses = losses or LossParameters()
    point = module_operating_point(
        weather, tilt_deg, azimuth_deg, panel, losses, albedo, iam_b, mounting_type, gcr, thermal_mounting,
        sky_model=sky_model,
    )
    dc_power_w, ac_power_w = simulate_inverter_group(point, inverter, string_configuration, n_inverters, losses)
    standby_w = inverter_standby_power_w(dc_power_w, inverter, n_inverters)
    n_panels = string_configuration.panels_per_string * string_configuration.strings_per_inverter * n_inverters
    return HourlySimulationResult(
        timeseries=build_timeseries(point, dc_power_w, ac_power_w, standby_w),
        array_kwp=n_panels * panel.stc_power_w / 1000,
        n_panels=n_panels,
        n_inverters=n_inverters,
    )


def build_timeseries(
    point: ModuleOperatingPoint, dc_power_w: pd.Series, ac_power_w: pd.Series, standby_w: pd.Series | None = None,
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "poa_global_w_m2": point.poa_global_w_m2,
            "effective_irradiance_w_m2": point.effective_irradiance_w_m2,
            "cell_temperature_c": point.cell_temperature_c,
            "dc_power_w": dc_power_w,
            "ac_power_w": ac_power_w,
            "inverter_standby_w": standby_w if standby_w is not None else 0.0,
            "rear_effective_w_m2": point.rear_effective_w_m2 if point.rear_effective_w_m2 is not None else 0.0,
        }
    )
