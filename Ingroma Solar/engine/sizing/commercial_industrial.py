"""Dimensionamiento comercial/industrial (C&I): a partir de una potencia
objetivo, reparte los paneles entre uno o más inversores."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import WeatherSeries
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_specific_yield_kwh_per_kwp,
)
from engine.sizing.string_config import (
    DEFAULT_MAX_CELL_TEMP_C,
    DEFAULT_MAX_DC_AC_RATIO,
    DEFAULT_MIN_CELL_TEMP_C,
    StringConfiguration,
    split_panels_across_inverters,
)

__all__ = [
    "DEFAULT_MAX_DC_AC_RATIO",
    "CommercialIndustrialSizingResult",
    "InverterGroup",
    "size_commercial_industrial",
]


@dataclass
class InverterGroup:
    string_configuration: StringConfiguration
    array_kwp: float
    count: int = 1
    """Cantidad de inversores iguales con esta configuración."""


@dataclass
class CommercialIndustrialSizingResult:
    n_panels: int
    array_kwp: float
    tilt_deg: float
    azimuth_deg: float
    n_inverters: int
    inverter_groups: list[InverterGroup] = field(default_factory=list)
    specific_yield_kwh_per_kwp: float = 0.0
    estimated_annual_production_kwh: float = 0.0


def size_commercial_industrial(
    target_kwp: float,
    weather: WeatherSeries,
    panel: PVModule,
    inverter: Inverter,
    tilt_deg: float | None = None,
    azimuth_deg: float | None = None,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C,
    max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C,
) -> CommercialIndustrialSizingResult:
    """Dimensiona un sistema C&I para alcanzar `target_kwp` de potencia
    instalada, repartiendo los paneles entre tantos inversores del modelo
    dado como sean necesarios (limitado por strings/MPPT y por la relación
    DC/AC máxima admitida, potencia STC / potencia AC nominal). Devuelve un
    grupo por inversor."""
    if target_kwp <= 0:
        raise ValueError("target_kwp debe ser positivo")

    if tilt_deg is None or azimuth_deg is None:
        optimal = find_optimal_tilt_azimuth(weather)
        tilt_deg = optimal.tilt_deg if tilt_deg is None else tilt_deg
        azimuth_deg = optimal.azimuth_deg if azimuth_deg is None else azimuth_deg

    n_panels_target = max(1, round(target_kwp * 1000 / panel.stc_power_w))
    configurations = split_panels_across_inverters(
        n_panels_target, panel, inverter, max_dc_ac_ratio, min_cell_temp_c, max_cell_temp_c
    )
    # Cantidad real cableada, no el reparto objetivo (puede diferir cuando
    # los paneles no dividen exacto en strings).
    inverter_groups = [InverterGroup(cfg, cfg.n_panels * panel.stc_power_w / 1000) for cfg in configurations]

    n_panels_total = sum(group.string_configuration.n_panels for group in inverter_groups)
    array_kwp = n_panels_total * panel.stc_power_w / 1000
    specific_yield = estimate_specific_yield_kwh_per_kwp(
        weather, tilt_deg, azimuth_deg, performance_ratio
    )

    return CommercialIndustrialSizingResult(
        n_panels=n_panels_total,
        array_kwp=array_kwp,
        tilt_deg=tilt_deg,
        azimuth_deg=azimuth_deg,
        n_inverters=len(inverter_groups),
        inverter_groups=inverter_groups,
        specific_yield_kwh_per_kwp=specific_yield,
        estimated_annual_production_kwh=array_kwp * specific_yield,
    )
