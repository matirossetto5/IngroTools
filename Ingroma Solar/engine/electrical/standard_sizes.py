"""Series normalizadas de secciones de cable (IEC 60228) e intensidades de
interruptores y fusibles (valores habituales de mercado), usadas para redondear
los resultados de cálculo a productos realmente disponibles."""

from __future__ import annotations

STANDARD_CROSS_SECTIONS_MM2: list[float] = [
    1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400,
]

STANDARD_PROTECTION_RATINGS_A: list[float] = [
    1, 2, 4, 6, 10, 13, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500,
]
"""Interruptores termomagnéticos, diferenciales y seccionadores."""

STANDARD_GPV_FUSE_RATINGS_A: list[float] = [
    1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 16, 20, 25, 30, 32, 35, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400,
]
"""Fusibles gPV. Tienen calibres que los interruptores no (15 y 30 A, los que suelen
figurar como fusible serie máximo en la ficha de los paneles)."""


def round_up_to_standard(value: float, series: list[float]) -> float:
    """Redondea `value` hacia arriba al primer valor de la serie normalizada.
    Si supera el mayor valor de la serie, se devuelve `value` sin redondear
    (queda fuera de catálogo estándar y debe resolverse con equipos especiales)."""
    for size in series:
        if size >= value:
            return size
    return value


def round_up_cross_section(value_mm2: float) -> float:
    return round_up_to_standard(value_mm2, STANDARD_CROSS_SECTIONS_MM2)


def round_up_protection_rating(value_a: float) -> float:
    return round_up_to_standard(value_a, STANDARD_PROTECTION_RATINGS_A)


def round_up_fuse_rating(value_a: float) -> float:
    return round_up_to_standard(value_a, STANDARD_GPV_FUSE_RATINGS_A)
