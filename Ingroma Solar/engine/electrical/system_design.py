"""Cables y protecciones de un diseño concreto: a partir del panel, el
inversor y la configuración de strings, dimensiona el cable DC de cada
string, el cable AC de cada inversor, el conductor de protección y las
protecciones (fusibles gPV, seccionador DC, DPS, termomagnética y
diferencial).

Criterios (buenas prácticas IEC 62548 / IEC 60364-7-712, adoptadas por la
AEA 90364-7-712):

- Cable DC de string: corriente de diseño 1,25 × Isc (o el calibre del
  fusible de string si lo hay); ampacidad de cable solar al aire libre con un
  factor de corrección por temperatura/agrupamiento; caída de tensión a la
  corriente y tensión de máxima potencia (Imp, Vmp del string). Mínimo 4 mm².
- Cable AC: Ib (corriente nominal del inversor) ≤ In (termomagnética, 1,25 ×
  Ib normalizada) ≤ Iz (ampacidad en cañería, IEC 60364-5-52 método B1, con
  el mismo factor de corrección). Caída de tensión a Ib. Mínimo 2,5 mm².
- Conductor de protección: regla de IEC 60364-5-54 sobre la mayor sección de
  fase, y no menos de 6 mm² para la equipotencialización de los marcos.
- Tensión de los equipos DC: ≥ Voc del string a la temperatura mínima.

Es un predimensionado para la ingeniería de detalle: el plano eléctrico
definitivo lo firma un profesional matriculado con los datos reales de la
obra (recorridos, canalizaciones, impedancia de la red)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from engine.catalog.cabling import CableSpec, ProtectionDevice, ProtectionType
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.electrical.ampacity import REFERENCE_AMPACITY_COPPER_A
from engine.electrical.grounding import required_grounding_conductor_mm2
from engine.electrical.protections import (
    CONTINUOUS_DUTY_FACTOR,
    requires_string_overcurrent_protection,
    size_breaker_a,
    size_dc_string_fuse_a,
    string_fuse_conflict_message,
    string_fuse_exceeds_module_rating,
)
from engine.electrical.standard_sizes import (
    STANDARD_CROSS_SECTIONS_MM2,
    round_up_protection_rating,
)
from engine.electrical.voltage_drop import compute_voltage_drop_percent
from engine.formatting import num, num_trim
from engine.sizing.string_config import DEFAULT_MIN_CELL_TEMP_C, StringConfiguration

MIN_DC_SECTION_MM2 = 4.0
MIN_AC_SECTION_MM2 = 2.5
MIN_FRAME_BONDING_MM2 = 6.0
SOLAR_CABLE_MAX_DC_V = 1500.0
"""Tensión DC máxima del cable solar habitual (H1Z2Z2-K, 1,5 kV DC)."""
SPD_DC_VOLTAGE_FACTOR = 1.2
"""Ucpv del DPS DC ≥ 1,2 × Voc del string (IEC 61643-32)."""
SPD_AC_UC_V = 275.0
AC_BREAKER_BREAKING_KA = 6.0
RCD_SENSITIVITY_MA = 30

AC_AMPACITY_IN_CONDUIT_A: dict[int, dict[float, float]] = {
    # IEC 60364-5-52, tabla B.52.4, método B1 (conductores aislados en caño sobre o
    # embutido en pared), cobre, aislación PVC 70 °C, 30 °C ambiente.
    2: {1.5: 17.5, 2.5: 24, 4: 32, 6: 41, 10: 57, 16: 76, 25: 101, 35: 125, 50: 151, 70: 192,
        95: 232, 120: 269, 150: 300, 185: 341, 240: 400, 300: 458},
    3: {1.5: 15.5, 2.5: 21, 4: 28, 6: 36, 10: 50, 16: 68, 25: 89, 35: 110, 50: 134, 70: 171,
        95: 207, 120: 239, 150: 262, 185: 296, 240: 346, 300: 394},
}
"""Ampacidad [A] por cantidad de conductores cargados (2 monofásico, 3 trifásico)."""


@dataclass
class WiringInputs:
    dc_length_m: float = 20.0
    """Largo de un string hasta el inversor (un sentido, no ida y vuelta)."""
    ac_length_m: float = 15.0
    """Largo del inversor al tablero / punto de conexión (un sentido)."""
    dc_max_drop_pct: float = 1.5
    ac_max_drop_pct: float = 1.5
    derating: float = 0.8
    """Factor de corrección de la ampacidad por temperatura ambiente y agrupamiento
    (sobre techo, a pleno sol, 0,7-0,8 es habitual)."""


@dataclass
class CableSizing:
    circuit: str
    design_current_a: float
    """Corriente con la que se verifica la ampacidad."""
    operating_current_a: float
    """Corriente con la que se calcula la caída de tensión."""
    voltage_v: float
    length_m: float
    phases: int
    section_mm2: float
    governed_by: str
    """«ampacidad», «caída de tensión» o «sección mínima»."""
    ampacity_a: float
    """Ampacidad ya corregida por `derating`."""
    voltage_drop_pct: float
    count: int
    """Cantidad de circuitos iguales (strings o inversores)."""
    spec: CableSpec


@dataclass
class ProtectionSizing:
    location: str
    device: ProtectionDevice
    count: int
    note: str = ""


@dataclass
class InverterGroupElectrical:
    title: str
    string_voc_cold_v: float
    dc_cable: CableSizing
    ac_cable: CableSizing
    protections: list[ProtectionSizing]
    n_panels: int = 0
    """Paneles de todo el grupo (para ponderar la pérdida DC entre grupos)."""
    n_inverters: int = 0


@dataclass
class ElectricalDesign:
    inputs: WiringInputs
    groups: list[InverterGroupElectrical]
    pe_section_mm2: float
    warnings: list[str] = field(default_factory=list)

    def wiring_loss_fractions(self) -> tuple[float, float]:
        """Pérdidas de cableado DC y AC (fracciones) a partir de la caída de
        tensión calculada de cada circuito a su corriente de operación,
        ponderadas por los paneles (DC) y los inversores (AC) de cada grupo.
        Es la pérdida a potencia nominal: aplicada como fracción constante a
        toda hora queda del lado conservador (con menos sol la corriente es
        menor y la pérdida resistiva, que va con I², también)."""
        def weighted(pairs):
            total = sum(w for _, w in pairs)
            return sum(v * w for v, w in pairs) / total if total > 0 else 0.0
        dc = weighted([(g.dc_cable.voltage_drop_pct, g.n_panels or 1) for g in self.groups])
        ac = weighted([(g.ac_cable.voltage_drop_pct, g.n_inverters or 1) for g in self.groups])
        return dc / 100.0, ac / 100.0

    @property
    def dc_cable(self) -> CableSpec:
        return max((g.dc_cable for g in self.groups), key=lambda c: c.section_mm2).spec

    @property
    def ac_cable(self) -> CableSpec:
        return max((g.ac_cable for g in self.groups), key=lambda c: c.section_mm2).spec

    @property
    def grounding_cable(self) -> CableSpec:
        return CableSpec(
            name=f"Conductor de protección (PE) {num_trim(self.pe_section_mm2)} mm²",
            cross_section_mm2=self.pe_section_mm2, max_current_a=1.0, max_voltage_v=1000.0,
        )

    @property
    def protection_devices(self) -> list[ProtectionDevice]:
        return [p.device for g in self.groups for p in g.protections]

    def first(self, protection_type: ProtectionType, name_prefix: str = "") -> ProtectionDevice | None:
        return next(
            (d for d in self.protection_devices if d.protection_type == protection_type and d.name.startswith(name_prefix)),
            None,
        )


def _section_by_ampacity(current_a: float, table: dict[float, float], derating: float, minimum: float) -> float:
    for section in STANDARD_CROSS_SECTIONS_MM2:
        if section >= minimum and section in table and table[section] * derating >= current_a:
            return section
    raise ValueError(
        f"Ninguna sección normalizada alcanza para {num(current_a)} A con factor {num_trim(derating, 2)}: "
        "hacen falta conductores en paralelo o una canalización con mejor ventilación"
    )


def _section_by_drop(current_a, length_m, max_drop_pct, voltage_v, phases, minimum, table) -> float:
    """Menor sección que cumple la caída. Si ninguna de las que tienen ampacidad en la
    tabla alcanza (tendido larguísimo), devuelve la mayor de ellas: la caída resultante
    supera el límite y la regla normativa de caída de tensión lo avisa."""
    candidates = [s for s in STANDARD_CROSS_SECTIONS_MM2 if s >= minimum and s in table]
    for section in candidates:
        if compute_voltage_drop_percent(current_a, length_m, section, voltage_v, phases=phases) <= max_drop_pct:
            return section
    return candidates[-1]


def _size_cable(
    circuit: str, design_current_a: float, operating_current_a: float, voltage_v: float, length_m: float,
    phases: int, max_drop_pct: float, table: dict[float, float], derating: float, minimum: float, count: int,
    max_voltage_v: float, cable_name: str,
) -> CableSizing:
    by_ampacity = _section_by_ampacity(design_current_a, table, derating, minimum)
    by_drop = _section_by_drop(operating_current_a, length_m, max_drop_pct, voltage_v, phases, minimum, table)
    section = max(by_ampacity, by_drop)
    if section == minimum and by_ampacity == minimum and by_drop == minimum:
        governed = "sección mínima"
    elif by_drop > by_ampacity:
        governed = "caída de tensión"
    else:
        governed = "ampacidad"
    ampacity = table[section] * derating
    drop = compute_voltage_drop_percent(operating_current_a, length_m, section, voltage_v, phases=phases)
    spec = CableSpec(
        name=f"{cable_name} {num_trim(section)} mm²", cross_section_mm2=section, max_current_a=ampacity,
        max_voltage_v=max_voltage_v,
    )
    return CableSizing(
        circuit=circuit, design_current_a=design_current_a, operating_current_a=operating_current_a,
        voltage_v=voltage_v, length_m=length_m, phases=phases, section_mm2=section, governed_by=governed,
        ampacity_a=ampacity, voltage_drop_pct=drop, count=count, spec=spec,
    )


def design_electrical_system(
    panel: PVModule,
    inverter: Inverter,
    groups: list[tuple[StringConfiguration, int]],
    inputs: WiringInputs | None = None,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C,
) -> ElectricalDesign:
    """`groups`: (configuración de strings, cantidad de inversores) de cada grupo."""
    inputs = inputs or WiringInputs()
    if not 0 < inputs.derating <= 1:
        raise ValueError("El factor de corrección debe estar entre 0 y 1")
    if inputs.dc_length_m <= 0 or inputs.ac_length_m <= 0:
        raise ValueError("Los largos de cable deben ser positivos")
    voc_cold = panel.v_oc_ref + panel.beta_oc * (min_cell_temp_c - 25.0)
    ac_phases = 3 if inverter.vac_nominal_v >= 300.0 else 1
    i_ac = inverter.pac_max_w / (math.sqrt(3) * inverter.vac_nominal_v if ac_phases == 3 else inverter.vac_nominal_v)
    ac_table = AC_AMPACITY_IN_CONDUIT_A[3 if ac_phases == 3 else 2]
    warnings: list[str] = []
    out_groups: list[InverterGroupElectrical] = []
    multiple = len(groups) > 1

    for index, (cfg, n_inverters) in enumerate(groups, start=1):
        n_strings = cfg.strings_per_inverter * n_inverters
        parallel = cfg.max_strings_per_mppt  # en la entrada MPPT más cargada
        string_voc = voc_cold * cfg.panels_per_string
        string_vmp = panel.v_mp_ref * cfg.panels_per_string
        fuse_needed = requires_string_overcurrent_protection(parallel)
        fuse_a = size_dc_string_fuse_a(panel.i_sc_ref) if fuse_needed else None
        dc_design = max(CONTINUOUS_DUTY_FACTOR * panel.i_sc_ref, fuse_a or 0.0)
        dc = _size_cable(
            "DC: string → inversor", dc_design, panel.i_mp_ref, string_vmp, inputs.dc_length_m, 1,
            inputs.dc_max_drop_pct, REFERENCE_AMPACITY_COPPER_A, inputs.derating, MIN_DC_SECTION_MM2, n_strings,
            SOLAR_CABLE_MAX_DC_V, "Cable solar H1Z2Z2-K",
        )
        breaker_a = size_breaker_a(i_ac)
        ac = _size_cable(
            "AC: inversor → tablero", breaker_a, i_ac, inverter.vac_nominal_v, inputs.ac_length_m, ac_phases,
            inputs.ac_max_drop_pct, ac_table, inputs.derating, MIN_AC_SECTION_MM2, n_inverters,
            1000.0, "Cable IRAM NM 247-3" if ac_phases == 1 else "Cable IRAM NM 247-3 (3F+N)",
        )
        if string_fuse_exceeds_module_rating(fuse_a, panel.max_series_fuse_a):
            warnings.append(string_fuse_conflict_message(panel.i_sc_ref, fuse_a, panel.max_series_fuse_a))
        elif fuse_a is not None and panel.max_series_fuse_a is None:
            warnings.append(
                f"Fusible de string {num_trim(fuse_a)} A: verificá que no supere el fusible serie máximo de la ficha del "
                "panel (el catálogo no tiene ese dato)"
            )
        if string_voc > panel.design_max_system_voltage_v:
            origen = " (supuesta: la ficha no trae el dato)" if panel.max_system_voltage_assumed else ""
            warnings.append(
                f"La Voc del string en frío ({num(string_voc)} V) supera la tensión máxima del sistema del panel "
                f"({num(panel.design_max_system_voltage_v)} V{origen})"
            )
        if string_voc > SOLAR_CABLE_MAX_DC_V:
            warnings.append(
                f"La Voc del string en frío ({num(string_voc)} V) supera los {num(SOLAR_CABLE_MAX_DC_V)} V del cable "
                "solar habitual"
            )

        protections: list[ProtectionSizing] = []
        if fuse_a is not None:
            protections.append(ProtectionSizing(
                "Lado DC, por polo de cada string",
                ProtectionDevice(name=f"Fusible gPV {num_trim(fuse_a)} A", protection_type=ProtectionType.FUSE,
                                 rated_current_a=fuse_a, rated_voltage_v=_round_voltage(string_voc)),
                n_strings * 2,
                f"{parallel} strings en paralelo por MPPT: 1,5 × Isc ≤ In ≤ 2,4 × Isc y no más "
                "que el fusible máximo en serie de la ficha del panel",
            ))
        dc_switch_a = round_up_protection_rating(CONTINUOUS_DUTY_FACTOR * panel.i_sc_ref * parallel)
        inputs_text = f" por entrada ({cfg.mppt_inputs} entradas MPPT)" if cfg.mppt_inputs > 1 else ""
        protections.append(ProtectionSizing(
            "Lado DC, antes del inversor",
            ProtectionDevice(name=f"Seccionador DC bajo carga {num_trim(dc_switch_a)} A{inputs_text}",
                             protection_type=ProtectionType.DISCONNECT_SWITCH, rated_current_a=dc_switch_a,
                             rated_voltage_v=_round_voltage(string_voc)),
            n_inverters,
            "Puede venir integrado al inversor; tiene que cortar con carga",
        ))
        spd_dc_v = _round_voltage(SPD_DC_VOLTAGE_FACTOR * string_voc)
        protections.append(ProtectionSizing(
            "Lado DC, en la entrada del inversor",
            ProtectionDevice(name=f"DPS DC tipo 2, Ucpv ≥ {num(spd_dc_v)} V",
                             protection_type=ProtectionType.SURGE_PROTECTOR, rated_voltage_v=spd_dc_v),
            n_inverters,
            "Recomendado; obligatorio con pararrayos o líneas aéreas largas",
        ))
        protections.append(ProtectionSizing(
            "Lado AC, salida de cada inversor",
            ProtectionDevice(name=f"Interruptor termomagnético {num_trim(breaker_a)} A curva C, {4 if ac_phases == 3 else 2} polos",
                             protection_type=ProtectionType.CIRCUIT_BREAKER, rated_current_a=breaker_a,
                             rated_voltage_v=inverter.vac_nominal_v, breaking_capacity_ka=AC_BREAKER_BREAKING_KA),
            n_inverters,
            f"Ib = {num(i_ac, 1)} A ≤ In ≤ Iz = {num(ac.ampacity_a)} A; poder de corte ≥ {num_trim(AC_BREAKER_BREAKING_KA)} kA "
            "(verificar con la Icc del punto de conexión)",
        ))
        rcd_a = round_up_protection_rating(max(breaker_a, 25))
        protections.append(ProtectionSizing(
            "Lado AC, salida de cada inversor",
            ProtectionDevice(name=f"Interruptor diferencial {num_trim(rcd_a)} A {RCD_SENSITIVITY_MA} mA tipo A",
                             protection_type=ProtectionType.CIRCUIT_BREAKER, rated_current_a=rcd_a,
                             rated_voltage_v=inverter.vac_nominal_v),
            n_inverters,
            "Tipo B si el fabricante del inversor no garantiza que no inyecta corriente continua de falla",
        ))
        protections.append(ProtectionSizing(
            "Lado AC, tablero de conexión",
            ProtectionDevice(name=f"DPS AC tipo 2, Uc {num(SPD_AC_UC_V)} V",
                             protection_type=ProtectionType.SURGE_PROTECTOR, rated_voltage_v=SPD_AC_UC_V),
            1,
            "Recomendado",
        ))
        title = f"Grupo {index}: " if multiple else ""
        title += (
            f"{n_inverters} × inversor, {cfg.strings_per_inverter} string{'s' if cfg.strings_per_inverter != 1 else ''} × "
            f"{cfg.panels_per_string} paneles" + (f" en {cfg.mppt_inputs} MPPT" if cfg.mppt_inputs > 1 else "")
        )
        out_groups.append(InverterGroupElectrical(
            title, string_voc, dc, ac, protections, n_panels=cfg.n_panels * n_inverters, n_inverters=n_inverters))

    largest_phase = max(max(g.dc_cable.section_mm2, g.ac_cable.section_mm2) for g in out_groups)
    pe = max(required_grounding_conductor_mm2(largest_phase), MIN_FRAME_BONDING_MM2)
    return ElectricalDesign(inputs=inputs, groups=out_groups, pe_section_mm2=pe, warnings=warnings)


def _round_voltage(value: float) -> float:
    """Tensión de equipo hacia arriba a la decena (los catálogos traen 500, 600, 800, 1000 V)."""
    return float(math.ceil(value / 10.0) * 10)


__all__ = [
    "AC_AMPACITY_IN_CONDUIT_A",
    "CableSizing",
    "ElectricalDesign",
    "InverterGroupElectrical",
    "ProtectionSizing",
    "WiringInputs",
    "design_electrical_system",
]
