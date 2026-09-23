"""Sección del conductor de protección (puesta a tierra / equipotencial),
según la regla simplificada estándar (mismo material que el conductor de
fase) usada en IEC 60364-5-54 y adoptada en la normativa AEA argentina."""

from __future__ import annotations

from engine.electrical.standard_sizes import round_up_cross_section


def required_grounding_conductor_mm2(phase_cross_section_mm2: float) -> float:
    """Sección mínima del conductor de protección (PE) [mm2] para una
    sección de conductor de fase dada, misma naturaleza de material:

    - S_fase <= 16 mm2  → S_PE = S_fase
    - 16 < S_fase <= 35 → S_PE = 16 mm2
    - S_fase > 35 mm2   → S_PE = S_fase / 2
    """
    if phase_cross_section_mm2 <= 0:
        raise ValueError("phase_cross_section_mm2 debe ser positivo")

    if phase_cross_section_mm2 <= 16:
        raw = phase_cross_section_mm2
    elif phase_cross_section_mm2 <= 35:
        raw = 16
    else:
        raw = phase_cross_section_mm2 / 2

    return round_up_cross_section(raw)
