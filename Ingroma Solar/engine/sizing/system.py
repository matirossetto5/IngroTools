"""Dimensionamiento unificado por tipo de instalación: un único resultado
(`SystemSizing`) que la simulación, la economía, el reporte y los
diagramas consumen sin importar si el proyecto es residencial, C&I,
utility-scale, aislado o híbrido."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingType
from engine.climate.optimal_angle import (
    OBJECTIVE_WORST_MONTH,
    find_optimal_tilt_azimuth,
)
from engine.climate.weather import WeatherSeries
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.sizing.energy_yield import (
    DEFAULT_PERFORMANCE_RATIO,
    estimate_specific_yield_kwh_per_kwp,
)
from engine.sizing.off_grid import size_off_grid
from engine.sizing.residential import size_residential_on_grid
from engine.sizing.string_config import (
    DEFAULT_MAX_CELL_TEMP_C,
    DEFAULT_MAX_DC_AC_RATIO,
    DEFAULT_MIN_CELL_TEMP_C,
    TMY_MIN_TEMP_MARGIN_C,
    StringConfiguration,
    design_cell_temperatures,
    split_panels_across_inverters,
)
from engine.sizing.utility_scale import (
    DEFAULT_GCR,
    UtilityScaleSizingResult,
    size_utility_scale,
)

CRITERION_COVERAGE, CRITERION_KWP, CRITERION_WORST_MONTH = "coverage", "kwp", "worst_month"
CRITERION_LABELS = {
    CRITERION_COVERAGE: "Por cobertura del consumo anual",
    CRITERION_KWP: "Por potencia objetivo (kWp)",
    CRITERION_WORST_MONTH: "Por el mes más desfavorable (sistema aislado)",
}

MOUNTING_LABELS = {
    MountingType.TRACKER_1AXIS: "Seguidor de 1 eje (eje norte-sur, ±60°, con backtracking)",
    MountingType.TRACKER_2AXIS: "Seguidor de 2 ejes",
    MountingType.GROUND_FIXED: "Estructura fija",
}


@dataclass
class InverterGroup:
    string_configuration: StringConfiguration
    array_kwp: float
    count: int = 1
    """Cantidad de inversores iguales con esta configuración."""


@dataclass
class UtilityLayoutParams:
    panels_per_table: int = 28
    table_length_m: float = 32.0
    """Mesa 1P típica: 28 paneles de ~1,13 m de ancho en una fila vertical (~32 m x 2,3 m)."""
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
    """Producción con seguidor / producción con la estructura fija óptima
    (informativo: la simulación usa la geometría real del seguidor)."""
    layout: UtilityScaleSizingResult | None = None
    notes: list[str] = field(default_factory=list)
    mounting_type: MountingType | None = None
    """Seguidor de 1 o 2 ejes si corresponde; `None` (o fija) = inclinación y azimut constantes."""
    gcr: float = DEFAULT_GCR
    """Ground Coverage Ratio de las filas (backtracking del seguidor de 1 eje)."""
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C
    """Temperatura de celda mínima con la que se verificó la Voc de los strings."""
    max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C
    """Temperatura de celda máxima con la que se verificó el piso MPPT."""
    sizing_criterion: str = ""
    """Cómo se fijó la potencia: `CRITERION_COVERAGE`, `CRITERION_KWP` o
    `CRITERION_WORST_MONTH` (para explicar el cálculo paso a paso)."""
    target_kwp: float = 0.0
    """Potencia buscada antes de redondear a paneles y strings [kWp]."""
    worst_month_yield_kwh_per_kwp_day: float = 0.0
    """Aislado: producción específica del mes más desfavorable."""
    performance_ratio: float = DEFAULT_PERFORMANCE_RATIO
    """PR supuesto para la estimación rápida del dimensionamiento."""
    max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO
    optimal_orientation: bool = True
    """La orientación es la óptima del sitio (no la indicada por el usuario)."""

    @property
    def n_inverters(self) -> int:
        return sum(g.count for g in self.inverter_groups)

    @property
    def string_configuration(self) -> StringConfiguration:
        """Configuración del primer grupo de inversores (el más representativo)."""
        return self.inverter_groups[0].string_configuration

    @property
    def n_strings_total(self) -> int:
        return sum(g.count * g.string_configuration.strings_per_inverter for g in self.inverter_groups)

    @property
    def is_tracker(self) -> bool:
        return self.mounting_type is not None and self.mounting_type.is_tracker

    @property
    def orientation_label(self) -> str:
        if self.is_tracker:
            return MOUNTING_LABELS[self.mounting_type]
        return f"{num(self.tilt_deg)}° / {num(self.azimuth_deg)}°"


def group_panels_by_inverter(
    n_panels: int, panel: PVModule, inverter: Inverter, max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C, max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C,
) -> list[InverterGroup]:
    """Reparte `n_panels` entre inversores iguales respetando strings/MPPT y
    la relación DC/AC máxima; agrupa los inversores con igual configuración."""
    merged: dict[tuple[int, int], InverterGroup] = {}
    for cfg in split_panels_across_inverters(
        n_panels, panel, inverter, max_dc_ac_ratio, min_cell_temp_c, max_cell_temp_c
    ):
        key = (cfg.panels_per_string, cfg.strings_per_inverter, cfg.mppt_inputs)
        if key in merged:
            merged[key].count += 1
        else:
            merged[key] = InverterGroup(cfg, cfg.n_panels * panel.stc_power_w / 1000, 1)
    return list(merged.values())


def _dc_ac_note(groups: list[InverterGroup], panel: PVModule, inverter: Inverter, max_dc_ac_ratio: float) -> list[str]:
    worst = max(g.string_configuration.n_panels * panel.stc_power_w / inverter.pac_max_w for g in groups)
    if worst > max_dc_ac_ratio + 0.05:
        return [(
            f"Relación DC/AC de {num(worst, 2)} por inversor (máximo pedido {num(max_dc_ac_ratio, 2)}): el string mínimo "
            "del panel no entra en la potencia del inversor; habrá recorte en las horas pico."
        )]
    return []


def _finish(
    installation_type, groups, panel, tilt, azimuth, weather, pr, annual_kwh, gain=1.0,
    mounting_type=None, gcr=DEFAULT_GCR, specific_yield=None, **kwargs,
) -> SystemSizing:
    n_panels = sum(g.count * g.string_configuration.n_panels for g in groups)
    array_kwp = n_panels * panel.stc_power_w / 1000
    yield_ = specific_yield if specific_yield is not None else estimate_specific_yield_kwh_per_kwp(
        weather, tilt, azimuth, pr
    )
    production = array_kwp * yield_
    coverage = min(1.0, production / annual_kwh) if annual_kwh and annual_kwh > 0 else 0.0
    return SystemSizing(
        installation_type=installation_type, n_panels=n_panels, array_kwp=array_kwp, tilt_deg=tilt,
        azimuth_deg=azimuth, inverter_groups=groups, specific_yield_kwh_per_kwp=yield_,
        estimated_annual_production_kwh=production, estimated_coverage_ratio=coverage,
        tracker_gain=gain, mounting_type=mounting_type, gcr=gcr, **kwargs,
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
    tilt_deg: float | None = None,
    azimuth_deg: float | None = None,
    min_cell_temp_c: float | None = None,
) -> SystemSizing:
    """Dimensiona según `installation_type`:

    - residencial / híbrido: potencia por cobertura del consumo anual, o
      `target_kwp` explícito (el híbrido suma banco de baterías por
      `autonomy_hours`);
    - C&I: igual, o `target_kwp` explícito, repartido entre varios inversores;
    - utility-scale: `target_kwp` + layout de mesas/filas; con seguidor, la
      producción sale de su geometría real;
    - aislado: arreglo por mes más desfavorable y banco por `autonomy_days`.

    `tilt_deg`/`azimuth_deg` fijan la orientación (p. ej. la del techo); si se
    omiten se usa la óptima del sitio: la de máxima irradiación anual o, en
    los sistemas aislados, la que maximiza el mes más desfavorable.

    `min_cell_temp_c` fija la temperatura mínima de
    diseño (p. ej. la mínima récord de la zona); si se omite sale del clima
    del sitio (`design_cell_temperatures`). Las temperaturas usadas quedan
    en el resultado para la normativa y la memoria.
    """
    site_min, t_max = design_cell_temperatures(weather)
    t_min = site_min if min_cell_temp_c is None else float(min_cell_temp_c)
    out = _size_system(
        installation_type, weather, panel, inverter, annual_consumption_kwh, target_coverage, target_kwp,
        battery, autonomy_hours, autonomy_days, utility, performance_ratio, max_dc_ac_ratio, tilt_deg,
        azimuth_deg, t_min, t_max,
    )
    out.min_cell_temp_c, out.max_cell_temp_c = t_min, t_max
    out.performance_ratio, out.max_dc_ac_ratio = performance_ratio, max_dc_ac_ratio
    out.optimal_orientation = tilt_deg is None
    if not out.sizing_criterion:
        if installation_type == InstallationType.OFF_GRID:
            out.sizing_criterion = CRITERION_WORST_MONTH
        elif target_kwp:
            out.sizing_criterion = CRITERION_KWP
        else:
            out.sizing_criterion = CRITERION_COVERAGE
    if not out.target_kwp:
        if out.sizing_criterion == CRITERION_KWP:
            out.target_kwp = float(target_kwp)
        elif out.sizing_criterion == CRITERION_COVERAGE and out.specific_yield_kwh_per_kwp > 0:
            out.target_kwp = annual_consumption_kwh * target_coverage / out.specific_yield_kwh_per_kwp
    if min_cell_temp_c is not None:
        out.notes.append(f"Strings verificados con la temperatura mínima indicada: {num(t_min)} °C")
    elif t_min < DEFAULT_MIN_CELL_TEMP_C:
        out.notes.append(
            f"Strings verificados a {num(t_min)} °C (mínima del año típico del sitio menos "
            f"{num(TMY_MIN_TEMP_MARGIN_C)} °C): sitio más frío que los {num(DEFAULT_MIN_CELL_TEMP_C)} °C habituales; "
            "si conocés la mínima récord de la zona, indicala."
        )
    return out


def _size_system(
    installation_type, weather, panel, inverter, annual_consumption_kwh, target_coverage, target_kwp,
    battery, autonomy_hours, autonomy_days, utility, performance_ratio, max_dc_ac_ratio, tilt_deg,
    azimuth_deg, t_min, t_max,
) -> SystemSizing:
    """Cuerpo de `size_system`, con las temperaturas de diseño ya resueltas."""
    if (tilt_deg is None) != (azimuth_deg is None):
        raise ValueError(
            "Indicá la inclinación y el azimut juntos (o ninguno para usar la orientación óptima): "
            "con uno solo se ignoraba en silencio."
        )
    fixed_orientation = tilt_deg is not None and azimuth_deg is not None

    if installation_type in (InstallationType.RESIDENTIAL, InstallationType.HYBRID):
        use_battery = installation_type == InstallationType.HYBRID
        if use_battery and (battery is None or not autonomy_hours):
            raise ValueError("El sistema híbrido necesita una batería y las horas de autonomía")
        res = size_residential_on_grid(
            annual_consumption_kwh, weather, panel, inverter, target_coverage,
            tilt_deg=tilt_deg, azimuth_deg=azimuth_deg,
            performance_ratio=performance_ratio, max_dc_ac_ratio=max_dc_ac_ratio,
            battery=battery if use_battery else None, autonomy_hours=autonomy_hours if use_battery else None,
            min_cell_temp_c=t_min, max_cell_temp_c=t_max, target_kwp=target_kwp or None,
        )
        group = InverterGroup(res.string_configuration, res.string_configuration.n_panels * panel.stc_power_w / 1000, res.n_inverters)
        notes = []
        if res.dc_ac_ratio > max_dc_ac_ratio + 0.05:
            notes.append(f"Relación DC/AC de {num(res.dc_ac_ratio, 2)}")
        if fixed_orientation:
            notes.append(_fixed_orientation_note(weather, tilt_deg, azimuth_deg, performance_ratio, res.specific_yield_kwh_per_kwp))
        return SystemSizing(
            installation_type, res.n_panels, res.array_kwp, res.tilt_deg, res.azimuth_deg, [group],
            res.specific_yield_kwh_per_kwp, res.estimated_annual_production_kwh, res.estimated_coverage_ratio,
            res.n_batteries, res.battery_bank_usable_kwh, notes=notes,
        )

    objective = OBJECTIVE_WORST_MONTH if installation_type == InstallationType.OFF_GRID else "annual"
    if fixed_orientation:
        tilt, azimuth = float(tilt_deg), float(azimuth_deg)
    else:
        optimal = find_optimal_tilt_azimuth(weather, objective=objective)
        tilt, azimuth = optimal.tilt_deg, optimal.azimuth_deg

    if installation_type == InstallationType.COMMERCIAL_INDUSTRIAL:
        if target_kwp is None:
            fixed_yield = estimate_specific_yield_kwh_per_kwp(weather, tilt, azimuth, performance_ratio)
            if fixed_yield <= 0:
                raise ValueError("La producción específica estimada es cero o negativa para este sitio")
            if annual_consumption_kwh <= 0:
                raise ValueError("Indicá el consumo anual o la potencia objetivo (kWp)")
            target_kwp = annual_consumption_kwh * target_coverage / fixed_yield
        n_target = max(1, round(target_kwp * 1000 / panel.stc_power_w))
        groups = group_panels_by_inverter(n_target, panel, inverter, max_dc_ac_ratio, t_min, t_max)
        out = _finish(installation_type, groups, panel, tilt, azimuth, weather, performance_ratio,
                      annual_consumption_kwh)
        out.notes += _dc_ac_note(groups, panel, inverter, max_dc_ac_ratio)
        if fixed_orientation:
            out.notes.append(_fixed_orientation_note(weather, tilt, azimuth, performance_ratio, out.specific_yield_kwh_per_kwp))
        return out

    if installation_type == InstallationType.UTILITY_SCALE:
        if not target_kwp:
            raise ValueError("Indicá la potencia objetivo de la planta (kWp)")
        params = utility or UtilityLayoutParams()
        layout = size_utility_scale(
            target_kwp, weather, panel, params.panels_per_table, params.table_length_m,
            params.table_width_m, params.tables_per_row, params.mounting_type, params.gcr, performance_ratio,
            tilt_deg=tilt, azimuth_deg=azimuth,
        )
        groups_list = group_panels_by_inverter(layout.n_panels, panel, inverter, max_dc_ac_ratio, t_min, t_max)
        tracker = params.mounting_type if params.mounting_type.is_tracker else None
        fixed_yield = estimate_specific_yield_kwh_per_kwp(weather, layout.tilt_deg, layout.azimuth_deg, performance_ratio)
        gain = layout.specific_yield_kwh_per_kwp / fixed_yield if tracker is not None and fixed_yield > 0 else 1.0
        out = _finish(installation_type, groups_list, panel, layout.tilt_deg, layout.azimuth_deg, weather,
                      performance_ratio, annual_consumption_kwh, gain, mounting_type=tracker, gcr=params.gcr,
                      specific_yield=layout.specific_yield_kwh_per_kwp, layout=layout)
        out.notes.append(
            f"Superficie de terreno estimada: {num(layout.land_area_m2 / 10_000, 1)} ha; "
            f"{layout.n_tables} mesas en {layout.n_rows} filas (pitch {num(layout.row_pitch_m, 1)} m)"
        )
        if panel.area_m2:
            table_area = params.table_length_m * params.table_width_m
            panels_area = params.panels_per_table * panel.area_m2
            if table_area < 0.95 * panels_area:
                out.notes.append(
                    f"La mesa de {num(params.table_length_m, 1)} × {num(params.table_width_m, 1)} m ({num(table_area)} m²) no "
                    f"alcanza para {params.panels_per_table} paneles de {num(panel.area_m2, 2)} m² ({num(panels_area)} m²): "
                    "revisá largo y ancho de la mesa; la superficie de terreno queda subestimada."
                )
        if tracker is not None:
            out.notes.append(
                f"{MOUNTING_LABELS[tracker]}: {num((gain - 1) * 100, plus=True)} % de producción respecto de la estructura fija "
                f"óptima ({num(layout.tilt_deg)}° / {num(layout.azimuth_deg)}°) en este sitio"
            )
        out.notes += _dc_ac_note(groups_list, panel, inverter, max_dc_ac_ratio)
        return out

    if installation_type == InstallationType.OFF_GRID:
        if battery is None or not autonomy_days:
            raise ValueError("El sistema aislado necesita una batería y los días de autonomía")
        if annual_consumption_kwh <= 0:
            raise ValueError("El sistema aislado necesita el consumo anual")
        og = size_off_grid(annual_consumption_kwh / 365, autonomy_days, weather, panel, battery,
                           tilt, azimuth, performance_ratio)
        groups_list = group_panels_by_inverter(og.n_panels, panel, inverter, max_dc_ac_ratio, t_min, t_max)
        out = _finish(installation_type, groups_list, panel, og.tilt_deg, og.azimuth_deg, weather,
                      performance_ratio, annual_consumption_kwh,
                      n_batteries=og.n_batteries, battery_bank_usable_kwh=og.battery_bank_usable_kwh)
        orientation = (
            "orientación indicada" if fixed_orientation
            else "inclinación elegida para maximizar la producción de ese mes"
        )
        out.worst_month_yield_kwh_per_kwp_day = og.worst_month_specific_yield_kwh_per_kwp_day
        out.target_kwp = og.required_kwp
        out.notes.append(
            f"Arreglo dimensionado por el mes más desfavorable ({num(og.worst_month_specific_yield_kwh_per_kwp_day, 2)} "
            f"kWh/kWp/día; {orientation})"
        )
        out.notes += _dc_ac_note(groups_list, panel, inverter, max_dc_ac_ratio)
        return out

    raise ValueError(f"Tipo de instalación no soportado: {installation_type}")


def _fixed_orientation_note(weather, tilt, azimuth, performance_ratio, specific_yield) -> str:
    optimal = find_optimal_tilt_azimuth(weather)
    best = estimate_specific_yield_kwh_per_kwp(weather, optimal.tilt_deg, optimal.azimuth_deg, performance_ratio)
    loss = (1 - specific_yield / best) * 100 if best > 0 else 0.0
    return (
        f"Orientación fija {num(tilt)}° / {num(azimuth)}°: {num(loss, 1)} % menos producción que la óptima del sitio "
        f"({num(optimal.tilt_deg)}° / {num(optimal.azimuth_deg)}°)"
    )
