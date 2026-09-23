"""Capacidad de corriente admisible (ampacidad) de conductores de cobre.

Los valores de referencia corresponden a cable solar PV (aislación XLPE/EPR,
90°C) al aire libre a 30°C ambiente, sin agrupamiento — valores típicos de
catálogo, usados como estimador de diseño preliminar. La verificación final
por norma/fabricante y las condiciones reales de instalación (temperatura
ambiente, agrupamiento, tipo de canalización) se resuelven en la Etapa 8
(cumplimiento normativo) mediante `derating_factor`."""

from __future__ import annotations

from engine.electrical.standard_sizes import STANDARD_CROSS_SECTIONS_MM2, round_up_cross_section

REFERENCE_AMPACITY_COPPER_A: dict[float, float] = {
    1.5: 30,
    2.5: 41,
    4: 55,
    6: 70,
    10: 98,
    16: 132,
    25: 176,
    35: 218,
    50: 276,
    70: 347,
    95: 416,
    120: 480,
    150: 552,
    185: 624,
    240: 730,
    300: 833,
    400: 963,
}


def reference_ampacity_a(cross_section_mm2: float) -> float:
    """Ampacidad de referencia [A] para la sección normalizada dada."""
    try:
        return REFERENCE_AMPACITY_COPPER_A[cross_section_mm2]
    except KeyError as exc:
        raise ValueError(
            f"{cross_section_mm2} mm2 no es una sección normalizada conocida"
        ) from exc


def minimum_cross_section_for_ampacity(
    design_current_a: float,
    derating_factor: float = 1.0,
) -> float:
    """Menor sección normalizada cuya ampacidad (ya afectada por
    `derating_factor`, que agrupa temperatura ambiente y agrupamiento de
    circuitos) es suficiente para `design_current_a`."""
    if design_current_a <= 0:
        raise ValueError("design_current_a debe ser positivo")
    if not 0 < derating_factor <= 1:
        raise ValueError("derating_factor debe estar en el rango (0, 1]")

    for cross_section in STANDARD_CROSS_SECTIONS_MM2:
        ampacity = REFERENCE_AMPACITY_COPPER_A.get(cross_section)
        if ampacity is not None and ampacity * derating_factor >= design_current_a:
            return cross_section

    largest = STANDARD_CROSS_SECTIONS_MM2[-1]
    raise ValueError(
        f"Ninguna sección normalizada (hasta {largest} mm2) alcanza para "
        f"{design_current_a} A con derating {derating_factor}; se requieren conductores en paralelo"
    )


def size_cable_cross_section_mm2(
    design_current_a: float,
    length_m: float,
    max_drop_percent: float,
    nominal_voltage_v: float,
    phases: int = 1,
    power_factor: float = 1.0,
    derating_factor: float = 1.0,
) -> float:
    """Sección de conductor [mm2] que satisface a la vez el criterio de
    ampacidad y el de caída de tensión (se adopta la mayor, el criterio
    que gobierna el dimensionamiento)."""
    from engine.electrical.voltage_drop import required_cross_section_mm2

    by_ampacity = minimum_cross_section_for_ampacity(design_current_a, derating_factor)
    by_voltage_drop = required_cross_section_mm2(
        design_current_a, length_m, max_drop_percent, nominal_voltage_v, phases=phases,
        power_factor=power_factor,
    )
    return round_up_cross_section(max(by_ampacity, by_voltage_drop))
