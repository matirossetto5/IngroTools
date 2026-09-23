"""Caída de tensión en cableado DC y AC, y sección mínima de conductor para
no superar una caída de tensión objetivo. Se ignora la reactancia (aproximación
estándar habitual para circuitos de baja tensión y longitudes moderadas);
el cálculo detallado de reactancia queda fuera del alcance de esta etapa."""

from __future__ import annotations

import math

from engine.catalog.cabling import (
    ALUMINUM_RESISTIVITY_OHM_MM2_PER_M,
    COPPER_RESISTIVITY_OHM_MM2_PER_M,
)
from engine.electrical.standard_sizes import round_up_cross_section


def compute_voltage_drop_v(
    current_a: float,
    length_m: float,
    cross_section_mm2: float,
    resistivity_ohm_mm2_per_m: float = COPPER_RESISTIVITY_OHM_MM2_PER_M,
    phases: int = 1,
    power_factor: float = 1.0,
) -> float:
    """Caída de tensión [V] en un circuito DC o AC monofásico (`phases=1`,
    considera ida y vuelta) o AC trifásico (`phases=3`).

    `length_m` es la distancia entre el origen y la carga (longitud de un
    conductor, no la longitud total de cable tendido)."""
    if phases not in (1, 3):
        raise ValueError("phases debe ser 1 (DC o AC monofásico) o 3 (AC trifásico)")
    if cross_section_mm2 <= 0:
        raise ValueError("cross_section_mm2 debe ser positivo")

    resistance_per_conductor_ohm = resistivity_ohm_mm2_per_m * length_m / cross_section_mm2
    factor = 2.0 if phases == 1 else math.sqrt(3)
    return factor * current_a * resistance_per_conductor_ohm * power_factor


def compute_voltage_drop_percent(
    current_a: float,
    length_m: float,
    cross_section_mm2: float,
    nominal_voltage_v: float,
    resistivity_ohm_mm2_per_m: float = COPPER_RESISTIVITY_OHM_MM2_PER_M,
    phases: int = 1,
    power_factor: float = 1.0,
) -> float:
    """Caída de tensión como porcentaje de la tensión nominal del circuito."""
    if nominal_voltage_v <= 0:
        raise ValueError("nominal_voltage_v debe ser positivo")
    drop_v = compute_voltage_drop_v(
        current_a, length_m, cross_section_mm2, resistivity_ohm_mm2_per_m, phases, power_factor
    )
    return drop_v / nominal_voltage_v * 100.0


def required_cross_section_mm2(
    current_a: float,
    length_m: float,
    max_drop_percent: float,
    nominal_voltage_v: float,
    resistivity_ohm_mm2_per_m: float = COPPER_RESISTIVITY_OHM_MM2_PER_M,
    phases: int = 1,
    power_factor: float = 1.0,
    round_to_standard: bool = True,
) -> float:
    """Sección mínima de conductor [mm2] para que la caída de tensión no
    supere `max_drop_percent` de la tensión nominal. Por defecto redondea
    hacia arriba a la sección normalizada más próxima."""
    if max_drop_percent <= 0:
        raise ValueError("max_drop_percent debe ser positivo")
    if nominal_voltage_v <= 0:
        raise ValueError("nominal_voltage_v debe ser positivo")

    max_drop_v = nominal_voltage_v * max_drop_percent / 100.0
    factor = 2.0 if phases == 1 else math.sqrt(3)
    raw_cross_section = factor * current_a * length_m * resistivity_ohm_mm2_per_m * power_factor / max_drop_v

    return round_up_cross_section(raw_cross_section) if round_to_standard else raw_cross_section


__all__ = [
    "ALUMINUM_RESISTIVITY_OHM_MM2_PER_M",
    "COPPER_RESISTIVITY_OHM_MM2_PER_M",
    "compute_voltage_drop_percent",
    "compute_voltage_drop_v",
    "required_cross_section_mm2",
]
