"""Dimensionamiento de protecciones DC/AC (fusibles de string, interruptores,
corriente de cortocircuito) según criterios estándar de diseño FV.

Las reglas usadas (factores 1.25, umbral de 3 strings en paralelo, etc.)
son las habituales en IEC 60364-7-712 / NEC 690 y se usan aquí como buenas
prácticas de diseño generales; la verificación puntual contra la normativa
de cada país se resuelve en la Etapa 8."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.cabling import ProtectionDevice, ProtectionType
from engine.electrical.standard_sizes import round_up_protection_rating

CONTINUOUS_DUTY_FACTOR = 1.25
DC_STRING_FUSE_SAFETY_FACTOR = CONTINUOUS_DUTY_FACTOR * CONTINUOUS_DUTY_FACTOR  # 1.5625
MIN_PARALLEL_STRINGS_REQUIRING_OCPD = 3


def requires_string_overcurrent_protection(strings_per_mppt: int) -> bool:
    """Un string individual no necesita fusible propio si hay a lo sumo 2
    strings en paralelo por MPPT (la corriente de falla que puede aportarle
    el resto del arreglo no supera su propia Isc). Con 3 o más strings en
    paralelo sí se requiere protección por string. `strings_per_mppt` son los
    strings en paralelo en UNA entrada MPPT: los de entradas distintas no se
    aportan corriente inversa entre sí."""
    return strings_per_mppt >= MIN_PARALLEL_STRINGS_REQUIRING_OCPD


def size_dc_string_fuse_a(
    i_sc_module_a: float,
    safety_factor: float = DC_STRING_FUSE_SAFETY_FACTOR,
    round_to_standard: bool = True,
) -> float:
    """Corriente nominal de fusible de string [A] a partir de la Isc del
    panel, aplicando el factor de seguridad combinado (irradiancia >1000
    W/m2 + servicio continuo)."""
    raw = i_sc_module_a * safety_factor
    return round_up_protection_rating(raw) if round_to_standard else raw


def string_fuse_exceeds_module_rating(fuse_a: float | None, max_series_fuse_a: float | None) -> bool:
    """IEC 60364-7-712: el fusible de string no puede superar el fusible serie
    máximo de la ficha del panel (su corriente inversa admisible). `False` si
    no hay fusible o la ficha no trae el dato (no se puede verificar)."""
    return fuse_a is not None and max_series_fuse_a is not None and fuse_a > max_series_fuse_a


def string_fuse_conflict_message(i_sc_module_a: float, fuse_a: float, max_series_fuse_a: float) -> str:
    """Explicación para el usuario cuando el fusible de string necesario no
    entra bajo el fusible serie máximo del panel."""
    return (
        f"El fusible de string necesario ({fuse_a:g} A, ≥ 1,56 × Isc = {i_sc_module_a * DC_STRING_FUSE_SAFETY_FACTOR:.1f} A) "
        f"supera el fusible serie máximo de la ficha del panel ({max_series_fuse_a:g} A) (IEC 60364-7-712): "
        "no hay fusible que proteja el string sin dañar el panel. Usá como máximo 2 strings en paralelo por MPPT "
        "(no llevan fusible) o un panel con mayor fusible serie admisible."
    )


def max_dc_short_circuit_current_a(
    i_sc_module_a: float,
    strings_in_parallel: int,
    safety_factor: float = CONTINUOUS_DUTY_FACTOR,
) -> float:
    """Corriente de cortocircuito máxima esperada en el lado DC [A]: la
    suma de la Isc de todos los strings en paralelo, con el factor de
    seguridad por irradiancia sobre 1000 W/m2."""
    if strings_in_parallel <= 0:
        raise ValueError("strings_in_parallel debe ser positivo")
    return i_sc_module_a * strings_in_parallel * safety_factor


def size_breaker_a(
    nominal_current_a: float,
    safety_factor: float = CONTINUOUS_DUTY_FACTOR,
    round_to_standard: bool = True,
) -> float:
    """Corriente nominal de interruptor/termomagnética [A] a partir de la
    corriente nominal del circuito a proteger (DC principal o AC de salida)."""
    raw = nominal_current_a * safety_factor
    return round_up_protection_rating(raw) if round_to_standard else raw


def compute_ac_short_circuit_current_a(
    nominal_voltage_v: float,
    source_impedance_ohm: float,
    phases: int = 3,
) -> float:
    """Corriente de cortocircuito prospectiva en el punto de conexión AC,
    a partir de la impedancia de la fuente (transformador + acometida)
    vista desde ese punto. Trifásica: Icc = V / (√3 · Z); monofásica
    (lazo fase-neutro): Icc = V / Z."""
    if source_impedance_ohm <= 0:
        raise ValueError("source_impedance_ohm debe ser positivo")
    if phases not in (1, 3):
        raise ValueError("phases debe ser 1 o 3")
    denominator = math.sqrt(3) * source_impedance_ohm if phases == 3 else source_impedance_ohm
    return nominal_voltage_v / denominator


def select_protection_device(
    candidates: list[ProtectionDevice],
    protection_type: ProtectionType,
    required_current_a: float,
    required_voltage_v: float | None = None,
    required_breaking_capacity_ka: float | None = None,
) -> ProtectionDevice:
    """Elige, entre `candidates`, el dispositivo del tipo pedido con menor
    corriente nominal que cumpla los tres requisitos (corriente, tensión y
    poder de corte). Si se pide tensión o poder de corte, los dispositivos sin ese
    dato en el catálogo se descartan. Lanza `ValueError` si ninguno alcanza."""
    # Un dato que falta en la ficha (tensión nominal o poder de corte en None) NO
    # cumple un requisito que sí se pidió: un fusible sin tensión cargada no debe
    # elegirse para un string de 1000 V solo porque no se sabe su tensión.
    matches = [
        device
        for device in candidates
        if device.protection_type == protection_type
        and device.rated_current_a is not None
        and device.rated_current_a >= required_current_a
        and (
            required_voltage_v is None
            or (device.rated_voltage_v is not None and device.rated_voltage_v >= required_voltage_v)
        )
        and (
            required_breaking_capacity_ka is None
            or (device.breaking_capacity_ka is not None
                and device.breaking_capacity_ka >= required_breaking_capacity_ka)
        )
    ]
    if not matches:
        raise ValueError(
            f"Ningún dispositivo de tipo '{protection_type}' en el catálogo cumple "
            f"I>={required_current_a}A, V>={required_voltage_v}, Icc>={required_breaking_capacity_ka}kA"
        )
    return min(matches, key=lambda device: device.rated_current_a)


@dataclass(frozen=True)
class ReferenceProtections:
    """Valores de referencia de las protecciones de un grupo de inversores
    (preliminar, buenas prácticas IEC 60364-7-712 / NEC 690)."""

    string_fuse_a: float | None
    """Fusible de string [A] (gPV, 1,56·Isc); `None` si no se requiere (≤ 2 strings)."""
    max_dc_short_circuit_a: float
    """Corriente de cortocircuito DC máxima por entrada MPPT [A] (1,25·Isc·strings)."""
    ac_breaker_a: float
    """Interruptor AC de salida [A] (1,25 × corriente nominal del inversor)."""
    ac_nominal_current_a: float
    ac_phases: int
    module_max_series_fuse_a: float | None = None
    """Fusible serie máximo de la ficha del panel [A]; `None` si no se conoce."""

    @property
    def string_fuse_exceeds_module(self) -> bool:
        """El fusible de string supera el fusible serie máximo del panel."""
        return string_fuse_exceeds_module_rating(self.string_fuse_a, self.module_max_series_fuse_a)


def recommend_reference_protections(
    i_sc_module_a: float, strings_per_mppt: int, inverter_ac_power_w: float, inverter_ac_voltage_v: float,
    module_max_series_fuse_a: float | None = None,
) -> ReferenceProtections:
    """Calcula los valores de referencia a partir de datos que el diseño ya tiene.
    La red AC se supone trifásica si la tensión nominal del inversor es de línea
    (≥ 300 V) y monofásica en caso contrario."""
    phases = 3 if inverter_ac_voltage_v >= 300.0 else 1
    i_ac = inverter_ac_power_w / (math.sqrt(3) * inverter_ac_voltage_v if phases == 3 else inverter_ac_voltage_v)
    return ReferenceProtections(
        string_fuse_a=size_dc_string_fuse_a(i_sc_module_a) if requires_string_overcurrent_protection(strings_per_mppt) else None,
        max_dc_short_circuit_a=max_dc_short_circuit_current_a(i_sc_module_a, strings_per_mppt),
        ac_breaker_a=size_breaker_a(i_ac),
        ac_nominal_current_a=i_ac,
        ac_phases=phases,
        module_max_series_fuse_a=module_max_series_fuse_a,
    )
