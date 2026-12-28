"""Capacidad de corriente admisible (ampacidad) de conductores de cobre.

Los valores de referencia corresponden a cable solar PV (aislación XLPE/EPR,
90°C) al aire libre a 30°C ambiente, sin agrupamiento — valores típicos de
catálogo, usados como estimador de diseño preliminar. Las condiciones reales
(temperatura ambiente, agrupamiento, canalización) entran con el factor de
corrección de `engine.electrical.system_design`."""

from __future__ import annotations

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
