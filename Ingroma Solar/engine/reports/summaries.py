"""Resúmenes de un diseño listos para mostrar o imprimir (tablas clave/valor,
perfiles horarios, mapas de calor), calculados a partir de los resultados
del motor. Sin dependencias de interfaz."""

from __future__ import annotations

import pandas as pd

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.weather import infer_step_hours
from engine.consumption.load_profile import EnergyBalance
from engine.electrical.system_design import ElectricalDesign
from engine.formatting import num, num_trim
from engine.models.enums import InstallationType
from engine.months import MONTH_LABELS
from engine.simulation.cell_temperature import ThermalMounting
from engine.simulation.losses import LossParameters
from engine.simulation.performance import AnnualProductionSummary
from engine.sizing.system import SystemSizing

INSTALLATION_LABELS = {
    InstallationType.RESIDENTIAL: "Residencial on-grid",
    InstallationType.COMMERCIAL_INDUSTRIAL: "Comercial / industrial",
    InstallationType.UTILITY_SCALE: "Utility-scale (parque solar)",
    InstallationType.OFF_GRID: "Aislado (off-grid)",
    InstallationType.HYBRID: "Híbrido (con baterías)",
}


def system_summary_rows(
    sizing: SystemSizing, panel: PVModule, inverter: Inverter, battery: Battery | None = None
) -> dict[str, str]:
    cfg_lines = [
        f"{g.count} × inversor con {_strings(g.string_configuration.strings_per_inverter)} × "
        f"{g.string_configuration.panels_per_string} paneles"
        + (f" en {g.string_configuration.mppt_inputs} MPPT" if g.string_configuration.mppt_inputs > 1 else "")
        for g in sizing.inverter_groups
    ]
    ac_kw = sizing.n_inverters * inverter.pac_max_w / 1000
    rows = {
        "Tipo de instalación": INSTALLATION_LABELS.get(sizing.installation_type, sizing.installation_type.value),
        "Paneles": f"{sizing.n_panels} × {panel.name} ({num(panel.stc_power_w)} Wp)",
        "Potencia instalada (DC)": f"{num(sizing.array_kwp, 2)} kWp",
        "Inversores": f"{sizing.n_inverters} × {inverter.name} ({num(inverter.pac_max_w / 1000, 1)} kW)",
        "Potencia AC total": f"{num(ac_kw, 2)} kW",
        "Relación DC/AC": f"{num(sizing.array_kwp / ac_kw, 2)}" if ac_kw else "—",
        "Configuración de strings": "; ".join(cfg_lines),
        "Temperaturas de celda de diseño": (
            f"{num(sizing.min_cell_temp_c)} °C (mínima, Voc) / {num(sizing.max_cell_temp_c)} °C (máxima, piso MPPT)"
        ),
        "Tensión máxima del string (Voc en frío)": (
            f"{num(_longest_string(sizing) * (panel.v_oc_ref + panel.beta_oc * (sizing.min_cell_temp_c - 25.0)))} V "
            f"(máximo del inversor {num(inverter.vdc_max_v)} V)"
        ),
        "Orientación (inclinación / azimut)": sizing.orientation_label,
        "Producción específica estimada": f"{num(sizing.specific_yield_kwh_per_kwp)} kWh/kWp/año",
        "Producción anual estimada": f"{num(sizing.estimated_annual_production_kwh)} kWh",
    }
    if sizing.installation_type != InstallationType.UTILITY_SCALE:
        rows["Cobertura estimada del consumo"] = f"{num(sizing.estimated_coverage_ratio * 100)} %"
    if sizing.n_batteries and battery is not None:
        rows["Baterías"] = (
            f"{sizing.n_batteries} × {battery.name} ({num(sizing.battery_bank_usable_kwh, 1)} kWh útiles en total)"
        )
    for i, note in enumerate(sizing.notes, start=1):
        rows[f"Nota {i}" if len(sizing.notes) > 1 else "Nota"] = note
    return rows


def _strings(n: int) -> str:
    return f"{n} string" if n == 1 else f"{n} strings"


def _longest_string(sizing: SystemSizing) -> int:
    return max(g.string_configuration.panels_per_string for g in sizing.inverter_groups)


def balance_labels(off_grid: bool) -> tuple[str, str]:
    """Nombre de lo producido que no se consume y de lo consumido que el sistema no cubre:
    un sistema aislado no tiene red a la que exportar ni a la que comprarle."""
    return ("Producción no aprovechada", "Consumo sin abastecer") if off_grid else ("Excedente exportado", "Comprado a la red")


def balance_rows(balance: EnergyBalance, off_grid: bool) -> dict[str, str]:
    """Totales del año del balance entre producción y consumo."""
    exported, imported = balance_labels(off_grid)
    rows = {
        "Consumo anual": f"{num(balance.consumption_kwh)} kWh",
        "Producción solar anual": f"{num(balance.production_kwh)} kWh",
        "Autoconsumo": f"{num(balance.self_consumed_kwh)} kWh ({num(balance.self_consumption_ratio * 100)} % de lo producido)",
        "Autosuficiencia": f"{num(balance.self_sufficiency_ratio * 100)} % del consumo cubierto por el sistema",
        exported: f"{num(balance.exported_kwh)} kWh",
        imported: f"{num(balance.imported_kwh)} kWh",
    }
    if balance.battery_losses_kwh > 0:
        rows["Entregado por las baterías"] = f"{num(balance.battery_discharged_kwh)} kWh (incluido en el autoconsumo)"
        rows["Pérdidas en las baterías"] = f"{num(balance.battery_losses_kwh)} kWh"
    return rows


def balance_destination(balance: EnergyBalance, off_grid: bool) -> list[tuple[str, float]]:
    """Adónde va lo producido, para el gráfico de barra."""
    parts = [("Autoconsumo", balance.self_consumed_kwh), (balance_labels(off_grid)[0], balance.exported_kwh)]
    if balance.battery_losses_kwh > 0:
        parts.append(("Pérdidas en las baterías", balance.battery_losses_kwh))
    return parts


def balance_supply(balance: EnergyBalance, off_grid: bool) -> list[tuple[str, float]]:
    """De dónde sale lo consumido, para el gráfico de barra."""
    return [("Cubierto por solar", balance.self_consumed_kwh), (balance_labels(off_grid)[1], balance.imported_kwh)]


def balance_monthly_table(balance: EnergyBalance, off_grid: bool) -> tuple[list[str], list[list[str]]]:
    """Encabezado y filas (doce meses y el año) del balance mensual [kWh]."""
    headers = ["Mes", "Consumo", "Producción", "Autoconsumo", *balance_labels(off_grid)]
    rows = [
        [MONTH_LABELS[month - 1], num(row.consumption), num(row.production), num(row.self_consumed), num(row.exported),
         num(row.imported)]
        for month, row in balance.monthly.iterrows()
    ]
    rows.append(["Año", num(balance.consumption_kwh), num(balance.production_kwh), num(balance.self_consumed_kwh),
                 num(balance.exported_kwh), num(balance.imported_kwh)])
    return headers, rows


BALANCE_NOTE = (
    "El autoconsumo sale de cruzar hora a hora la producción simulada con el consumo. Sin una curva medida, el consumo de "
    "cada mes se reparte en el día con un perfil típico y el resultado puede variar."
)


def _local_index(index: pd.DatetimeIndex, timezone: str) -> pd.DatetimeIndex:
    local = index.tz_localize("UTC") if index.tz is None else index
    return local.tz_convert(timezone)


def daily_profile_kw(series_kwh: dict[str, pd.Series], timezone: str) -> dict[str, list[float]]:
    """Potencia media [kW] por hora local del día (promedio anual) de cada serie de energía por intervalo."""
    out: dict[str, list[float]] = {}
    for name, series in series_kwh.items():
        local = _local_index(series.index, timezone)
        kw = series / infer_step_hours(series.index)
        by_hour = kw.groupby(local.hour).mean().reindex(range(24), fill_value=0.0)
        out[name] = [float(v) for v in by_hour]
    return out


def monthly_hourly_matrix(series_kwh: pd.Series, timezone: str) -> list[list[float]]:
    """Matriz 12x24 de potencia media [kW] por mes y hora local."""
    local = _local_index(series_kwh.index, timezone)
    kw = series_kwh / infer_step_hours(series_kwh.index)
    frame = kw.groupby([local.month, local.hour]).mean().unstack(fill_value=0.0)
    frame = frame.reindex(index=range(1, 13), columns=range(24), fill_value=0.0)
    return [[float(v) for v in row] for row in frame.to_numpy()]


def loss_rows(
    losses: LossParameters, summary: AnnualProductionSummary, thermal_mounting: ThermalMounting | None = None,
    shading_loss: float | None = None, wiring_from_cables: bool = False,
) -> list[list[str]]:
    """Tabla de pérdidas del sistema y el resultado global (Performance Ratio).
    `wiring_from_cables`: el cableado DC/AC salió de la caída de tensión de los
    cables calculados (y no de un valor típico o cargado a mano)."""
    origin = " (caída de tensión de los cables calculados)" if wiring_from_cables else ""
    items = [
        ("Suciedad (soiling)", losses.soiling, "Reduce la irradiancia que llega a la celda"),
        ("Dispersión entre módulos (mismatch)", losses.mismatch, "Reduce la potencia DC"),
        ("Cableado DC", losses.dc_wiring, "Reduce la potencia DC" + origin),
        ("Degradación inicial (LID)", losses.light_induced_degradation, "Reduce la potencia DC el primer año"),
        ("Cableado AC", losses.ac_wiring, "Reduce la potencia AC" + origin),
        ("Indisponibilidad", losses.availability, "Reduce la potencia AC"),
    ]
    rows = [[name, f"{num(value * 100, 1)} %", effect] for name, value, effect in items]
    if shading_loss is not None:
        rows.insert(0, [
            "Sombras de obstáculos cercanos", f"{num(shading_loss * 100, 1)} %",
            "Producción anual que se pierde por los obstáculos cargados",
        ])
    if thermal_mounting is not None:
        rows.append([
            "Montaje (temperatura de celda)", f"Uc = {num(thermal_mounting.u_c)} W/m²K",
            f"{thermal_mounting.label}: cuanto menos se ventila, más se calienta y menos produce",
        ])
    if summary.bifacial_gain > 0:
        rows.insert(0, [
            "Ganancia bifacial (cara trasera)", f"+{num(summary.bifacial_gain * 100, 1)} %",
            "Irradiancia extra que capta la cara de atrás (suma, no resta)",
        ])
    if summary.inverter_standby_kwh > 0:
        rows.append([
            "Consumo nocturno de los inversores", f"{num(summary.inverter_standby_kwh, 1)} kWh/año",
            "Lo que consumen en espera; descontado de la producción",
        ])
    rows.append(["Degradación anual (desde el año 2)", f"{num(losses.annual_degradation * 100, 2)} %", "Reduce la producción cada año"])
    rows.append(["Performance Ratio resultante", f"{num(summary.performance_ratio * 100, 1)} %", "Incluye además temperatura, reflexión e inversor"])
    return rows


CABLE_HEADERS = ["Circuito", "Cant.", "Corriente de diseño", "Sección", "Manda", "Ampacidad corregida", "Caída de tensión"]
PROTECTION_HEADERS = ["Dispositivo", "Cant.", "Ubicación", "Tensión", "Observación"]


def cable_rows(design: ElectricalDesign) -> list[list[str]]:
    """Filas de la tabla de cables (una por circuito de cada grupo de inversores)."""
    rows = []
    for group in design.groups:
        prefix = f"{group.title} · " if len(design.groups) > 1 else ""
        for cable in (group.dc_cable, group.ac_cable):
            rows.append([
                prefix + cable.circuit + f" ({num(cable.length_m)} m)", str(cable.count),
                f"{num(cable.design_current_a, 1)} A", f"{num_trim(cable.section_mm2)} mm²",
                cable.governed_by, f"{num(cable.ampacity_a, 1)} A", f"{num(cable.voltage_drop_pct, 2)} %",
            ])
    rows.append([
        "Conductor de protección (PE) y equipotencialización de marcos", "—", "—",
        f"{num_trim(design.pe_section_mm2)} mm²", "IEC 60364-5-54 / IEC 62548", "—", "—",
    ])
    return rows


def protection_rows(design: ElectricalDesign) -> list[list[str]]:
    rows = []
    for group in design.groups:
        prefix = f"{group.title} · " if len(design.groups) > 1 else ""
        for item in group.protections:
            voltage = f"{num(item.device.rated_voltage_v)} V" if item.device.rated_voltage_v else "—"
            rows.append([prefix + item.device.name, str(item.count), item.location, voltage, item.note])
    return rows
