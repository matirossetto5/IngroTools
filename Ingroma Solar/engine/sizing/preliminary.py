"""Predimensionado rápido: una estimación de orden de magnitud (potencia,
paneles, producción, costo aproximado) a partir del sitio y el consumo, sin
elegir todavía panel/inversor de catálogo. Pensado para dar una idea de
anteproyecto en segundos, antes de pasar al dimensionamiento detallado."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import WeatherSeries
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_specific_yield_kwh_per_kwp,
)

DEFAULT_GENERIC_PANEL_WP = 550.0
DEFAULT_GENERIC_PANEL_AREA_M2 = 2.6
DEFAULT_COST_PER_WP = 0.9


@dataclass
class PreliminarySizingResult:
    tilt_deg: float
    azimuth_deg: float
    specific_yield_kwh_per_kwp: float
    target_kwp: float
    n_panels_estimate: int
    array_kwp_estimate: float
    estimated_annual_production_kwh: float
    estimated_coverage_ratio: float
    estimated_area_m2: float
    estimated_cost: float


def quick_preliminary_sizing(
    weather: WeatherSeries,
    annual_consumption_kwh: float,
    target_coverage: float = 1.0,
    generic_panel_wp: float = DEFAULT_GENERIC_PANEL_WP,
    generic_panel_area_m2: float = DEFAULT_GENERIC_PANEL_AREA_M2,
    cost_per_wp: float = DEFAULT_COST_PER_WP,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
) -> PreliminarySizingResult:
    """Estima potencia, cantidad de paneles, producción, superficie y costo
    aproximado a partir únicamente del consumo anual y el clima del sitio,
    usando la orientación óptima del sitio y un panel/costo genéricos
    (no un modelo real de catálogo). Sirve para una idea rápida de
    anteproyecto; el dimensionamiento detallado (Etapa de Diseño) refina
    esto con el panel e inversor reales."""
    if annual_consumption_kwh <= 0:
        raise ValueError("El consumo anual debe ser mayor a cero")
    if target_coverage <= 0 or target_coverage > 1:
        raise ValueError("target_coverage debe estar en el rango (0, 1]")

    optimal = find_optimal_tilt_azimuth(weather)
    specific_yield = estimate_specific_yield_kwh_per_kwp(
        weather, optimal.tilt_deg, optimal.azimuth_deg, performance_ratio
    )
    if specific_yield <= 0:
        raise ValueError("La producción específica estimada es cero o negativa para este sitio")

    target_kwp = annual_consumption_kwh * target_coverage / specific_yield
    n_panels = max(1, math.ceil(target_kwp * 1000 / generic_panel_wp))
    array_kwp = n_panels * generic_panel_wp / 1000

    estimated_annual_production_kwh = array_kwp * specific_yield
    estimated_coverage_ratio = min(1.0, estimated_annual_production_kwh / annual_consumption_kwh)

    return PreliminarySizingResult(
        tilt_deg=optimal.tilt_deg,
        azimuth_deg=optimal.azimuth_deg,
        specific_yield_kwh_per_kwp=specific_yield,
        target_kwp=target_kwp,
        n_panels_estimate=n_panels,
        array_kwp_estimate=array_kwp,
        estimated_annual_production_kwh=estimated_annual_production_kwh,
        estimated_coverage_ratio=estimated_coverage_ratio,
        estimated_area_m2=n_panels * generic_panel_area_m2,
        estimated_cost=array_kwp * 1000 * cost_per_wp,
    )
