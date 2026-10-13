"""Dimensionamiento unificado por tipo de instalación: un único resultado
(`SystemSizing`) que la simulación, la economía, el reporte y los
diagramas consumen sin importar si el proyecto es residencial, C&I,
utility-scale, aislado o híbrido."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingType
from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import WeatherSeries
from engine.models.enums import InstallationType
from engine.sizing.commercial_industrial import (
    DEFAULT_MAX_DC_AC_RATIO,
    InverterGroup,
    size_commercial_industrial,
)
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_specific_yield_kwh_per_kwp,
)
from engine.sizing.off_grid import size_off_grid
from engine.sizing.residential import size_residential_on_grid
from engine.sizing.string_config import (
    StringConfiguration,
    compute_string_limits,
    pick_string_configuration,
)
from engine.sizing.utility_scale import (
    DEFAULT_GCR,
    DEFAULT_TRACKER_GAIN_FACTOR,
    UtilityScaleSizingResult,
    size_utility_scale,
)


@dataclass
class UtilityLayoutParams:
    panels_per_table: int = 28
    table_length_m: float = 14.0
    table_width_m: float = 2.3
    tables_per_row: int = 20
    mounting_type: MountingType = MountingType.TRACKER_1AXIS
    gcr: float = DEFAULT_GCR


@dataclass
class SystemSizing:
    installation_type: InstallationType
    n_panels: int
    array_kwp: float
    tilt_deg: float
    azimuth_deg: float
    inverter_groups: list[InverterGroup]
    specific_yield_kwh_per_kwp: float
    estimated_annual_production_kwh: float
    estimated_coverage_ratio: float
    n_batteries: int = 0
    battery_bank_usable_kwh: float = 0.0
    tracker_gain: float = 1.0
    """Factor sobre la producción a inclinación fija (seguidores)."""
    layout: UtilityScaleSizingResult | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def n_inverters(self) -> int:
        return sum(g.count for g in self.inverter_groups)

    @property
    def string_configuration(self) -> StringConfiguration:
        """Configuración del primer grupo de inversores (el más representativo)."""
        return self.inverter_groups[0].string_configuration

    @property
    def n_strings_total(self) -> int:
        return sum(g.count * g.string_configuration.strings_per_mppt for g in self.inverter_groups)


def group_panels_by_inverter(
    n_panels: int, panel: PVModule, inverter: Inverter, max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO
) -> list[InverterGroup]:
    """Reparte `n_panels` entre inversores iguales respetando strings/MPPT y
    la relación DC/AC máxima; agrupa los inversores con igual configuración."""
    limits = compute_string_limits(panel, inverter)
    by_strings = limits.max_panels_per_string * limits.max_strings_per_mppt
    by_power = max(1, math.floor(inverter.pac_max_w * max_dc_ac_ratio / panel.stc_power_w))
    per_inverter_max = min(by_strings, by_power)
    n_inverters = max(1, math.ceil(n_panels / per_inverter_max))
    base, remainder = divmod(n_panels, n_inverters)
    merged: dict[tuple[int, int], InverterGroup] = {}
    for panels in [base + 1] * remainder + [base] * (n_inverters - remainder):
        if panels <= 0:
            continue
        cfg = pick_string_configuration(max(panels, limits.min_panels_per_string), limits)
        key = (cfg.panels_per_string, cfg.strings_per_mppt)
        if key in merged:
            merged[key].count += 1
        else:
            merged[key] = InverterGroup(cfg, cfg.n_panels * panel.stc_power_w / 1000, 1)
    return list(merged.values())


def _finish(
    installation_type, groups, panel, tilt, azimuth, weather, pr, annual_kwh, gain=1.0, **kwargs
) -> SystemSizing:
    n_panels = sum(g.count * g.string_configuration.n_panels for g in groups)
    array_kwp = n_panels * panel.stc_power_w / 1000
    yield_ = estimate_specific_yield_kwh_per_kwp(weather, tilt, azimuth, pr) * gain
    production = array_kwp * yield_
    coverage = min(1.0, production / annual_kwh) if annual_kwh and annual_kwh > 0 else 0.0
    return SystemSizing(
        installation_type=installation_type, n_panels=n_panels, array_kwp=array_kwp, tilt_deg=tilt,
        azimuth_deg=azimuth, inverter_groups=groups, specific_yield_kwh_per_kwp=yield_,
        estimated_annual_production_kwh=production, estimated_coverage_ratio=coverage,
        tracker_gain=gain, **kwargs,
    )


def size_system(
    installation_type: InstallationType,
    weather: WeatherSeries,
    panel: PVModule,
    inverter: Inverter,
    annual_consumption_kwh: float,
    target_coverage: float = 0.8,
    target_kwp: float | None = None,
    battery: Battery | None = None,
    autonomy_hours: float | None = None,
    autonomy_days: float | None = None,
    utility: UtilityLayoutParams | None = None,
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO,
    max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO,
) -> SystemSizing:
    """Dimensiona según `installation_type`:

    - residencial / híbrido: potencia por cobertura del consumo anual (el
      híbrido suma banco de baterías por `autonomy_hours`);
    - C&I: igual, o `target_kwp` explícito, repartido entre varios inversores;
    - utility-scale: `target_kwp` + layout de mesas/filas y ganancia de seguidor;
    - aislado: arreglo por mes más desfavorable y banco por `autonomy_days`.
    """
    if installation_type in (InstallationType.RESIDENTIAL, InstallationType.HYBRID):
        use_battery = installation_type == InstallationType.HYBRID
        if use_battery and (battery is None or not autonomy_hours):
            raise ValueError("El sistema híbrido necesita una batería y las horas de autonomía")
        res = size_residential_on_grid(
            annual_consumption_kwh, weather, panel, inverter, target_coverage,
            performance_ratio=performance_ratio, max_dc_ac_ratio=max_dc_ac_ratio,
            battery=battery if use_battery else None, autonomy_hours=autonomy_hours if use_battery else None,
        )
        group = InverterGroup(res.string_configuration, res.string_configuration.n_panels * panel.stc_power_w / 1000, res.n_inverters)
        notes = []
        if res.dc_ac_ratio > max_dc_ac_ratio + 0.05:
            notes.append(f"Relación DC/AC de {res.dc_ac_ratio:.2f}")
        return SystemSizing(
            installation_type, res.n_panels, res.array_kwp, res.tilt_deg, res.azimuth_deg, [group],
            res.specific_yield_kwh_per_kwp, res.estimated_annual_production_kwh, res.estimated_coverage_ratio,
            res.n_batteries, res.battery_bank_usable_kwh, notes=notes,
        )

    optimal = find_optimal_tilt_azimuth(weather)
    tilt, azimuth = optimal.tilt_deg, optimal.azimuth_deg

    if installation_type == InstallationType.COMMERCIAL_INDUSTRIAL:
        if target_kwp is None:
            fixed_yield = estimate_specific_yield_kwh_per_kwp(weather, tilt, azimuth, performance_ratio)
            target_kwp = annual_consumption_kwh * target_coverage / fixed_yield
        ci = size_commercial_industrial(
            target_kwp, weather, panel, inverter, tilt, azimuth, performance_ratio, max_dc_ac_ratio
        )
        groups: dict[tuple[int, int], InverterGroup] = {}
        for g in ci.inverter_groups:
            c = g.string_configuration
            key = (c.panels_per_string, c.strings_per_mppt)
            if key in groups:
                groups[key].count += 1
            else:
                groups[key] = InverterGroup(c, g.array_kwp, 1)
        return _finish(installation_type, list(groups.values()), panel, tilt, azimuth, weather, performance_ratio,
                       annual_consumption_kwh)

    if installation_type == InstallationType.UTILITY_SCALE:
        if not target_kwp:
            raise ValueError("Indicá la potencia objetivo de la planta (kWp)")
        params = utility or UtilityLayoutParams()
        layout = size_utility_scale(
            target_kwp, weather, panel, params.panels_per_table, params.table_length_m,
            params.table_width_m, params.tables_per_row, params.mounting_type, params.gcr, performance_ratio,
        )
        groups_list = group_panels_by_inverter(layout.n_panels, panel, inverter, max_dc_ac_ratio)
        gain = DEFAULT_TRACKER_GAIN_FACTOR if params.mounting_type.is_tracker else 1.0
        out = _finish(installation_type, groups_list, panel, layout.tilt_deg, layout.azimuth_deg, weather,
                      performance_ratio, annual_consumption_kwh, gain, layout=layout)
        out.notes.append(
            f"Superficie de terreno estimada: {layout.land_area_m2 / 10_000:,.1f} ha; "
            f"{layout.n_tables} mesas en {layout.n_rows} filas (pitch {layout.row_pitch_m:.1f} m)"
        )
        return out

    if installation_type == InstallationType.OFF_GRID:
        if battery is None or not autonomy_days:
            raise ValueError("El sistema aislado necesita una batería y los días de autonomía")
        og = size_off_grid(annual_consumption_kwh / 365, autonomy_days, weather, panel, battery,
                           tilt, azimuth, performance_ratio)
        groups_list = group_panels_by_inverter(og.n_panels, panel, inverter, max_dc_ac_ratio)
        out = _finish(installation_type, groups_list, panel, og.tilt_deg, og.azimuth_deg, weather,
                      performance_ratio, annual_consumption_kwh,
                      n_batteries=og.n_batteries, battery_bank_usable_kwh=og.battery_bank_usable_kwh)
        out.notes.append(
            f"Arreglo dimensionado por el mes más desfavorable ({og.worst_month_specific_yield_kwh_per_kwp_day:.2f} kWh/kWp/día)"
        )
        return out

    raise ValueError(f"Tipo de instalación no soportado: {installation_type}")
