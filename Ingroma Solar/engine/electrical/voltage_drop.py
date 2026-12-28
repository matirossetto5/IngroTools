"""Caída de tensión en cableado DC y AC, y sección mínima de conductor para
no superar una caída de tensión objetivo, con la resistividad del cobre a la
temperatura de servicio. Se ignora la reactancia (aproximación habitual para
circuitos de baja tensión, longitudes moderadas y secciones de hasta unos 50 mm²)."""

from __future__ import annotations

import math

from engine.catalog.cabling import COPPER_RESISTIVITY_OHM_MM2_PER_M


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
