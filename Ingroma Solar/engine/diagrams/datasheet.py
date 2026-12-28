"""Fichas técnicas de los componentes elegidos: pasan los campos del modelo
de catálogo a pares etiqueta/valor legibles, en español y con unidades, para
la pestaña Catálogo y la memoria técnica."""

from __future__ import annotations

from collections import OrderedDict

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingStructure
from engine.formatting import num


def build_pv_module_datasheet(panel: PVModule) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", panel.name),
            ("Fabricante", panel.manufacturer or "—"),
            ("Tecnología", panel.technology.label),
            ("Potencia STC", f"{num(panel.stc_power_w, 1)} W"),
            ("Tensión de circuito abierto (Voc)", f"{num(panel.v_oc_ref, 2)} V"),
            ("Corriente de cortocircuito (Isc)", f"{num(panel.i_sc_ref, 2)} A"),
            ("Tensión en punto de máxima potencia (Vmp)", f"{num(panel.v_mp_ref, 2)} V"),
            ("Corriente en punto de máxima potencia (Imp)", f"{num(panel.i_mp_ref, 2)} A"),
            ("Celdas en serie", str(panel.cells_in_series)),
            ("Coef. de temperatura de Isc (α)", f"{num(panel.alpha_sc, 4)} A/°C"),
            ("Coef. de temperatura de Voc (β)", f"{num(panel.beta_oc, 4)} V/°C"),
            ("Coef. de temperatura de Pmp (γ)", f"{num(panel.gamma_r, 3)} %/°C"),
            (
                "Dimensiones (largo × ancho)",
                f"{num(panel.length_m, 3)} × {num(panel.width_m, 3)} m" if panel.area_m2 else "—",
            ),
            ("Bifacial", "Sí" if panel.bifacial else "No"),
            *(
                [("Bifacialidad", f"{num(panel.bifaciality, 2)}" if panel.bifaciality
                  else f"Sin dato (se supone {num(panel.design_bifaciality, 2)})")]
                if panel.bifacial else []
            ),
            (
                "Tensión máxima del sistema",
                f"{num(panel.max_system_voltage_v)} V" if panel.max_system_voltage_v
                else f"Sin dato (se supone {num(panel.design_max_system_voltage_v)} V)",
            ),
            (
                "Fusible serie máximo",
                f"{num(panel.max_series_fuse_a)} A" if panel.max_series_fuse_a else "Sin dato",
            ),
        ]
    )


def build_inverter_datasheet(inverter: Inverter) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", inverter.name),
            ("Fabricante", inverter.manufacturer or "—"),
            ("Tipo", inverter.inverter_type.label),
            ("Potencia AC nominal (Paco)", f"{num(inverter.pac_max_w)} W"),
            ("Potencia DC de referencia (Pdco)", f"{num(inverter.pdc0_w)} W"),
            ("Tensión DC máxima", f"{num(inverter.vdc_max_v)} V"),
            ("Corriente DC máxima", f"{num(inverter.idc_max_a, 1)} A"),
            ("Entradas MPPT", str(inverter.n_mppt)),
            (
                "Corriente máxima por MPPT",
                f"{num(inverter.mppt_current_limit_a, 1)} A"
                + ("" if inverter.mppt_max_isc_a or inverter.mppt_max_current_a else " (total / MPPT, sin dato en la ficha)"),
            ),
            ("Rango de tensión MPPT", f"{num(inverter.mppt_low_v)} - {num(inverter.mppt_high_v)} V"),
            ("Tensión AC nominal", f"{num(inverter.vac_nominal_v)} V"),
            ("Consumo standby/nocturno (Pnt)", f"{num(inverter.pnt_w, 1)} W"),
        ]
    )


def build_battery_datasheet(battery: Battery) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", battery.name),
            ("Fabricante", battery.manufacturer or "—"),
            ("Química", battery.chemistry.label),
            ("Capacidad nominal", f"{num(battery.nominal_capacity_kwh, 1)} kWh"),
            ("Capacidad útil", f"{num(battery.usable_capacity_kwh, 1)} kWh"),
            ("Tensión nominal", f"{num(battery.nominal_voltage_v, 1)} V"),
            ("Profundidad de descarga máxima", f"{num(battery.max_dod * 100)} %"),
            ("Eficiencia de ida y vuelta", f"{num(battery.round_trip_efficiency * 100)} %"),
            ("Potencia máxima de carga", f"{num(battery.max_charge_power_kw, 1)} kW"),
            ("Potencia máxima de descarga", f"{num(battery.max_discharge_power_kw, 1)} kW"),
            ("Vida útil (ciclos)", str(battery.cycle_life) if battery.cycle_life else "—"),
        ]
    )


def build_structure_datasheet(structure: MountingStructure) -> OrderedDict[str, str]:
    return OrderedDict(
        [
            ("Modelo", structure.name),
            ("Fabricante", structure.manufacturer or "—"),
            ("Tipo de montaje", structure.mounting_type.label),
            ("Material", structure.material.capitalize()),
            ("Rango de inclinación", f"{num(structure.min_tilt_deg)}° - {num(structure.max_tilt_deg)}°"),
        ]
    )
