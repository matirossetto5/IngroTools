"""Dimensionamiento utility-scale: layout de mesas/trackers en filas, con
separación entre filas (pitch) calculada por Ground Coverage Ratio (GCR).

Con seguidores, la producción sale de la irradiancia sobre el plano que sigue
al sol (1 eje horizontal norte-sur con backtracking según el GCR, o 2 ejes),
no de un factor fijo: la ganancia depende del sitio (latitud, fracción de
difusa) y del GCR."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingType
from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import WeatherSeries
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_specific_yield_kwh_per_kwp,
)

DEFAULT_GCR = 0.35
DEFAULT_TRACKER_GAIN_FACTOR = 1.18
"""Ganancia típica de un seguidor de 1 eje sobre la estructura fija óptima.
Sólo se usa si se pide explícitamente (`tracker_gain_factor`): por defecto la
ganancia se calcula con la geometría real del seguidor."""


@dataclass
class UtilityScaleSizingResult:
    n_panels: int
    array_kwp: float
    tilt_deg: float
    azimuth_deg: float
    n_tables: int
    panels_per_table: int
    n_rows: int
    tables_per_row: int
    row_pitch_m: float
    row_length_m: float
    land_area_m2: float
    specific_yield_kwh_per_kwp: float
    estimated_annual_production_kwh: float


def compute_tracker_row_spacing(collector_width_m: float, gcr: float) -> float:
    """Distancia entre ejes de filas de trackers (pitch) [m] para un
    Ground Coverage Ratio dado: `gcr = collector_width_m / pitch_m`."""
    if collector_width_m <= 0:
        raise ValueError("collector_width_m debe ser positivo")
    if not 0 < gcr <= 1:
        raise ValueError("El GCR debe estar en el rango (0, 1]")
    return collector_width_m / gcr


def size_utility_scale(
    target_kwp: float,
    weather: WeatherSeries,
    panel: PVModule,
    panels_per_table: int,
    table_length_m: float,
    table_width_m: float,
    tables_per_row: int,
    mounting_type: MountingType = MountingType.TRACKER_1AXIS,
    gcr: float = DEFAULT_GCR,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    tracker_gain_factor: float | None = None,
    tilt_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> UtilityScaleSizingResult:
    """Dimensiona una planta utility-scale para alcanzar `target_kwp`,
    organizada en mesas de `panels_per_table` paneles y filas de
    `tables_per_row` mesas. Con estructura fija se usa la orientación óptima
    del sitio salvo que se indiquen `tilt_deg`/`azimuth_deg`. Con seguidor,
    la producción específica sale de su geometría (o de `tracker_gain_factor`
    sobre la fija óptima, si se lo indica)."""
    if target_kwp <= 0:
        raise ValueError("target_kwp debe ser positivo")
    if panels_per_table <= 0 or tables_per_row <= 0:
        raise ValueError("Paneles por mesa y mesas por fila deben ser positivos")

    table_kwp = panels_per_table * panel.stc_power_w / 1000
    n_tables = max(1, math.ceil(target_kwp / table_kwp))
    n_panels = n_tables * panels_per_table
    array_kwp = n_panels * panel.stc_power_w / 1000

    optimal = find_optimal_tilt_azimuth(weather)
    tilt = optimal.tilt_deg if tilt_deg is None else tilt_deg
    azimuth = optimal.azimuth_deg if azimuth_deg is None else azimuth_deg
    fixed_specific_yield = estimate_specific_yield_kwh_per_kwp(weather, tilt, azimuth, performance_ratio)
    if mounting_type.is_tracker and tracker_gain_factor is not None:
        specific_yield = fixed_specific_yield * tracker_gain_factor
    elif mounting_type.is_tracker:
        specific_yield = estimate_specific_yield_kwh_per_kwp(
            weather, tilt, azimuth, performance_ratio, mounting_type=mounting_type, gcr=gcr
        )
    else:
        specific_yield = fixed_specific_yield

    n_rows = math.ceil(n_tables / tables_per_row)
    row_pitch_m = compute_tracker_row_spacing(table_width_m, gcr)
    row_length_m = tables_per_row * table_length_m
    land_area_m2 = n_rows * row_pitch_m * row_length_m

    return UtilityScaleSizingResult(
        n_panels=n_panels,
        array_kwp=array_kwp,
        tilt_deg=tilt,
        azimuth_deg=azimuth,
        n_tables=n_tables,
        panels_per_table=panels_per_table,
        n_rows=n_rows,
        tables_per_row=tables_per_row,
        row_pitch_m=row_pitch_m,
        row_length_m=row_length_m,
        land_area_m2=land_area_m2,
        specific_yield_kwh_per_kwp=specific_yield,
        estimated_annual_production_kwh=array_kwp * specific_yield,
    )
