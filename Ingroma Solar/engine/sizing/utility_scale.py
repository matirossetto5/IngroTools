"""Dimensionamiento utility-scale: layout de mesas/trackers en filas, con
separación entre filas (pitch) calculada por Ground Coverage Ratio (GCR).

La ganancia de producción por seguimiento solar se aproxima con un factor
fijo sobre la producción a inclinación fija óptima; el modelado detallado
de sombra entre filas (backtracking) se hace en la Etapa 6."""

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
    tracker_gain_factor: float = DEFAULT_TRACKER_GAIN_FACTOR,
) -> UtilityScaleSizingResult:
    """Dimensiona una planta utility-scale para alcanzar `target_kwp`,
    organizada en mesas de `panels_per_table` paneles y filas de
    `tables_per_row` mesas."""
    if target_kwp <= 0:
        raise ValueError("target_kwp debe ser positivo")

    table_kwp = panels_per_table * panel.stc_power_w / 1000
    n_tables = max(1, math.ceil(target_kwp / table_kwp))
    n_panels = n_tables * panels_per_table
    array_kwp = n_panels * panel.stc_power_w / 1000

    optimal = find_optimal_tilt_azimuth(weather)
    fixed_specific_yield = estimate_specific_yield_kwh_per_kwp(
        weather, optimal.tilt_deg, optimal.azimuth_deg, performance_ratio
    )
    if mounting_type.is_tracker:
        specific_yield = fixed_specific_yield * tracker_gain_factor
    else:
        specific_yield = fixed_specific_yield

    n_rows = math.ceil(n_tables / tables_per_row)
    row_pitch_m = compute_tracker_row_spacing(table_width_m, gcr)
    row_length_m = tables_per_row * table_length_m
    land_area_m2 = n_rows * row_pitch_m * row_length_m

    return UtilityScaleSizingResult(
        n_panels=n_panels,
        array_kwp=array_kwp,
        tilt_deg=optimal.tilt_deg,
        azimuth_deg=optimal.azimuth_deg,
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
