"""Dimensionamiento comercial/industrial (C&I): a partir de una potencia
objetivo, reparte los paneles entre uno o más inversores."""

from __future__ import annotations

import math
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
    StringConfiguration,
    compute_string_limits,
    pick_string_configuration,
)

DEFAULT_MAX_DC_AC_RATIO = 1.25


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
) -> CommercialIndustrialSizingResult:
    """Dimensiona un sistema C&I para alcanzar `target_kwp` de potencia
    instalada, repartiendo los paneles entre tantos inversores del modelo
    dado como sean necesarios (limitado por strings/MPPT y por la relación
    DC/AC máxima admitida)."""
    if target_kwp <= 0:
        raise ValueError("target_kwp debe ser positivo")

    if tilt_deg is None or azimuth_deg is None:
        optimal = find_optimal_tilt_azimuth(weather)
        tilt_deg = optimal.tilt_deg if tilt_deg is None else tilt_deg
        azimuth_deg = optimal.azimuth_deg if azimuth_deg is None else azimuth_deg

    n_panels_total = max(1, round(target_kwp * 1000 / panel.stc_power_w))

    limits = compute_string_limits(panel, inverter)
    max_panels_by_strings = limits.max_panels_per_string * limits.max_strings_per_mppt
    max_panels_by_power = max(
        1, math.floor(inverter.pdc0_w * max_dc_ac_ratio / panel.stc_power_w)
    )
    max_panels_per_inverter = min(max_panels_by_strings, max_panels_by_power)

    n_inverters = max(1, math.ceil(n_panels_total / max_panels_per_inverter))
    base, remainder = divmod(n_panels_total, n_inverters)
    panels_per_inverter = [base + 1] * remainder + [base] * (n_inverters - remainder)

    inverter_groups = []
    for panels in panels_per_inverter:
        if panels <= 0:
            continue
        string_configuration = pick_string_configuration(panels, limits)
        inverter_groups.append(
            InverterGroup(
                string_configuration=string_configuration,
                # Cantidad real cableada, no el reparto objetivo (puede
                # diferir cuando `panels` no divide exacto en strings).
                array_kwp=string_configuration.n_panels * panel.stc_power_w / 1000,
            )
        )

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
