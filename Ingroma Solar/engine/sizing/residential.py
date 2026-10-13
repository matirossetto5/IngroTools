"""Dimensionamiento residencial / autoconsumo pequeño on-grid, con batería
opcional (caso híbrido residencial)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.battery import Battery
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


@dataclass
class ResidentialSizingResult:
    n_panels: int
    array_kwp: float
    tilt_deg: float
    azimuth_deg: float
    string_configuration: StringConfiguration
    specific_yield_kwh_per_kwp: float
    estimated_annual_production_kwh: float
    estimated_coverage_ratio: float
    n_batteries: int = 0
    battery_bank_usable_kwh: float = 0.0
    n_inverters: int = 1
    """Cantidad de inversores iguales; `string_configuration` es la de cada uno."""
    dc_ac_ratio: float = 0.0


DEFAULT_MAX_DC_AC_RATIO = 1.4


def size_residential_on_grid(
    annual_consumption_kwh: float,
    weather: WeatherSeries,
    panel: PVModule,
    inverter: Inverter,
    target_coverage: float = 0.8,
    tilt_deg: float | None = None,
    azimuth_deg: float | None = None,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    battery: Battery | None = None,
    autonomy_hours: float | None = None,
    max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO,
) -> ResidentialSizingResult:
    """Dimensiona un sistema residencial on-grid a partir del consumo anual
    y una fracción de cobertura objetivo (0-1). Si se pasan `battery` y
    `autonomy_hours`, además dimensiona el banco de baterías para cubrir
    esa autonomía a consumo medio diario (caso híbrido residencial).

    Si no se especifican `tilt_deg`/`azimuth_deg`, se usa la orientación
    óptima del sitio (Etapa 1)."""
    if annual_consumption_kwh <= 0:
        raise ValueError("El consumo anual debe ser mayor a cero")
    if target_coverage <= 0 or target_coverage > 1:
        raise ValueError("target_coverage debe estar en el rango (0, 1]")

    if tilt_deg is None or azimuth_deg is None:
        optimal = find_optimal_tilt_azimuth(weather)
        tilt_deg = optimal.tilt_deg if tilt_deg is None else tilt_deg
        azimuth_deg = optimal.azimuth_deg if azimuth_deg is None else azimuth_deg

    specific_yield = estimate_specific_yield_kwh_per_kwp(
        weather, tilt_deg, azimuth_deg, performance_ratio
    )
    if specific_yield <= 0:
        raise ValueError("La producción específica estimada es cero o negativa para este sitio")

    target_kwp = annual_consumption_kwh * target_coverage / specific_yield
    n_panels_target = max(1, round(target_kwp * 1000 / panel.stc_power_w))

    limits = compute_string_limits(panel, inverter)
    # Si el arreglo supera lo que un inversor admite (relación DC/AC máxima y
    # strings por MPPT), se reparte entre varios inversores iguales en vez de
    # dejar un solo inversor recortando potencia.
    max_panels_by_power = max(1, math.floor(inverter.pac_max_w * max_dc_ac_ratio / panel.stc_power_w))
    max_panels_by_strings = limits.max_panels_per_string * limits.max_strings_per_mppt
    max_panels_per_inverter = min(max_panels_by_power, max_panels_by_strings)
    n_inverters = max(1, math.ceil(n_panels_target / max_panels_per_inverter))
    string_configuration = None
    last_error: ValueError | None = None
    # Un reparto que no arma strings válidos (p. ej. 19 paneles = primo) se
    # corrige probando con un panel más por inversor y, si no, con más inversores.
    for candidate_inverters in range(n_inverters, n_inverters + 3):
        base = max(limits.min_panels_per_string, math.ceil(n_panels_target / candidate_inverters))
        for panels_per_inverter in range(base, min(max_panels_per_inverter, base + limits.max_panels_per_string) + 1):
            try:
                string_configuration = pick_string_configuration(panels_per_inverter, limits)
            except ValueError as exc:
                last_error = exc
                continue
            n_inverters = candidate_inverters
            break
        if string_configuration is not None:
            break
    if string_configuration is None:
        raise last_error or ValueError("No se pudo armar una configuración de strings válida")
    # La cantidad real cableada puede diferir del objetivo cuando no divide
    # exacto en strings (ver `pick_string_configuration`); se usa la real
    # para que potencia instalada, BOM y diagramas queden consistentes.
    n_panels = string_configuration.n_panels * n_inverters
    array_kwp = n_panels * panel.stc_power_w / 1000

    estimated_annual_production_kwh = array_kwp * specific_yield
    estimated_coverage_ratio = min(1.0, estimated_annual_production_kwh / annual_consumption_kwh)

    n_batteries = 0
    battery_bank_usable_kwh = 0.0
    if battery is not None and autonomy_hours is not None:
        daily_consumption_kwh = annual_consumption_kwh / 365
        required_usable_kwh = daily_consumption_kwh * (autonomy_hours / 24)
        n_batteries = max(1, math.ceil(required_usable_kwh / battery.usable_capacity_kwh))
        battery_bank_usable_kwh = n_batteries * battery.usable_capacity_kwh

    return ResidentialSizingResult(
        n_panels=n_panels,
        array_kwp=array_kwp,
        tilt_deg=tilt_deg,
        azimuth_deg=azimuth_deg,
        string_configuration=string_configuration,
        specific_yield_kwh_per_kwp=specific_yield,
        estimated_annual_production_kwh=estimated_annual_production_kwh,
        estimated_coverage_ratio=estimated_coverage_ratio,
        n_batteries=n_batteries,
        battery_bank_usable_kwh=battery_bank_usable_kwh,
        n_inverters=n_inverters,
        dc_ac_ratio=array_kwp * 1000 / (n_inverters * inverter.pac_max_w) if inverter.pac_max_w else 0.0,
    )
