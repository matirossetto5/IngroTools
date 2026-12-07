"""Fichas técnicas de los componentes elegidos: extraen los campos del
modelo de catálogo (Etapa 2) a pares etiqueta/valor legibles, en español y
con unidades, listos para mostrarse o para que la Etapa 10 los incluya en
el reporte."""

from __future__ import annotations

from collections import OrderedDict

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingStructure


def build_pv_module_datasheet(panel: PVModule) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", panel.name),
            ("Fabricante", panel.manufacturer or "—"),
            ("Tecnología", panel.technology.value),
            ("Potencia STC", f"{panel.stc_power_w:.1f} W"),
            ("Tensión de circuito abierto (Voc)", f"{panel.v_oc_ref:.2f} V"),
            ("Corriente de cortocircuito (Isc)", f"{panel.i_sc_ref:.2f} A"),
            ("Tensión en punto de máxima potencia (Vmp)", f"{panel.v_mp_ref:.2f} V"),
            ("Corriente en punto de máxima potencia (Imp)", f"{panel.i_mp_ref:.2f} A"),
            ("Celdas en serie", str(panel.cells_in_series)),
            ("Coef. de temperatura de Isc (α)", f"{panel.alpha_sc:.4f} A/°C"),
            ("Coef. de temperatura de Voc (β)", f"{panel.beta_oc:.4f} V/°C"),
            ("Coef. de temperatura de Pmp (γ)", f"{panel.gamma_r:.3f} %/°C"),
            (
                "Dimensiones (L x An)",
                f"{panel.length_m:.3f} x {panel.width_m:.3f} m" if panel.area_m2 else "—",
            ),
            ("Bifacial", "Sí" if panel.bifacial else "No"),
            *(
                [("Bifacialidad", f"{panel.bifaciality:.2f}" if panel.bifaciality
                  else f"Sin dato (se supone {panel.design_bifaciality:.2f})")]
                if panel.bifacial else []
            ),
            (
                "Tensión máxima del sistema",
                f"{panel.max_system_voltage_v:.0f} V" if panel.max_system_voltage_v
                else f"Sin dato (se supone {panel.design_max_system_voltage_v:.0f} V)",
            ),
            (
                "Fusible serie máximo",
                f"{panel.max_series_fuse_a:.0f} A" if panel.max_series_fuse_a else "Sin dato",
            ),
        ]
    )


def build_inverter_datasheet(inverter: Inverter) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", inverter.name),
            ("Fabricante", inverter.manufacturer or "—"),
            ("Tipo", inverter.inverter_type.value),
            ("Potencia AC nominal (Paco)", f"{inverter.pac_max_w:.0f} W"),
            ("Potencia DC de referencia (Pdco)", f"{inverter.pdc0_w:.0f} W"),
            ("Tensión DC máxima", f"{inverter.vdc_max_v:.0f} V"),
            ("Corriente DC máxima", f"{inverter.idc_max_a:.1f} A"),
            ("Entradas MPPT", str(inverter.n_mppt)),
            (
                "Corriente máxima por MPPT",
                f"{inverter.mppt_current_limit_a:.1f} A"
                + ("" if inverter.mppt_max_isc_a or inverter.mppt_max_current_a else " (total / MPPT, sin dato en la ficha)"),
            ),
            ("Rango de tensión MPPT", f"{inverter.mppt_low_v:.0f} - {inverter.mppt_high_v:.0f} V"),
            ("Tensión AC nominal", f"{inverter.vac_nominal_v:.0f} V"),
            ("Consumo standby/nocturno (Pnt)", f"{inverter.pnt_w:.1f} W"),
        ]
    )


def build_battery_datasheet(battery: Battery) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", battery.name),
            ("Fabricante", battery.manufacturer or "—"),
            ("Química", battery.chemistry.value),
            ("Capacidad nominal", f"{battery.nominal_capacity_kwh:.1f} kWh"),
            ("Capacidad útil", f"{battery.usable_capacity_kwh:.1f} kWh"),
            ("Tensión nominal", f"{battery.nominal_voltage_v:.1f} V"),
            ("Profundidad de descarga máxima", f"{battery.max_dod * 100:.0f} %"),
            ("Eficiencia de ida y vuelta", f"{battery.round_trip_efficiency * 100:.0f} %"),
            ("Potencia máxima de carga", f"{battery.max_charge_power_kw:.1f} kW"),
            ("Potencia máxima de descarga", f"{battery.max_discharge_power_kw:.1f} kW"),
            ("Vida útil (ciclos)", str(battery.cycle_life) if battery.cycle_life else "—"),
        ]
    )


def build_structure_datasheet(structure: MountingStructure) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", structure.name),
            ("Fabricante", structure.manufacturer or "—"),
            ("Tipo de montaje", structure.mounting_type.value),
            ("Material", structure.material),
            ("Rango de inclinación", f"{structure.min_tilt_deg:.0f}° - {structure.max_tilt_deg:.0f}°"),
        ]
    )


def render_datasheet_text(title: str, fields: OrderedDict[str, str]) -> str:
    """Renderiza una ficha técnica como texto plano simple, útil para
    logging o como bloque de texto dentro de un reporte (Etapa 10)."""
    lines = [title, "-" * len(title)]
    lines += [f"{label}: {value}" for label, value in fields.items()]
    return "\n".join(lines)
