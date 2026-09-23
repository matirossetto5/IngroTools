"""Ensamblado final de presión de diseño para C&R (Parte 1, h<=20 m) y
presión de viento de diseño mínima.

Fuente normativa: CIRSOC 102-25, Cap. 5:
- Art. 5.3.2, Ec. (5.3-1): p = qh*[(GCp) - (GCpi)].
- Art. 5.2.2: presión de viento de diseño mínima, 0,80 kN/m2 neto, en
  cualquier dirección normal a la superficie.

A diferencia de la carga mínima del SPRFV (Art. 2.1.5, ver
``edificio_sprfv/carga_minima.py``, que es una advertencia de fuerza
total y NO recorta el cálculo), el Art. 5.2.2 es un piso aplicado
directamente a la presión de diseño de cada elemento de C&R: "no debe
ser menor que". Este módulo sí aplica el recorte.
"""

from __future__ import annotations

import math

PRESION_MINIMA_CR_N_M2: float = 800.0
"""Art. 5.2.2: 0,80 kN/m2 = 800 N/m2."""


def calcular_presion_cr(qh: float, gcp: float, gcpi: float) -> float:
    """Presión de viento de diseño para un elemento de C&R, en N/m2.

    Fuente: CIRSOC 102-25, Art. 5.3.2, Ec. (5.3-1): p = qh*[(GCp)-(GCpi)].
    ``qh`` en N/m2 (presión dinámica a la altura media de cubierta,
    Art. 1.13, evaluada una única vez para todo el edificio en la Parte
    1 -- a diferencia del SPRFV, acá no hay estratificación por z).
    """

    return qh * (gcp - gcpi)


def aplicar_presion_minima(presion_n_m2: float) -> float:
    """Aplica el piso de presión neta mínima del Art. 5.2.2 (800 N/m2 en
    valor absoluto), preservando el signo de ``presion_n_m2``.

    Si ``presion_n_m2`` es 0,0 (caso degenerado, GCp=GCpi), se devuelve
    el mínimo con signo positivo por convención, ya que el Art. 5.2.2
    exige que actúe "en cualquier dirección normal a la superficie".
    """

    if abs(presion_n_m2) >= PRESION_MINIMA_CR_N_M2:
        return presion_n_m2
    if presion_n_m2 == 0.0:
        return PRESION_MINIMA_CR_N_M2
    return math.copysign(PRESION_MINIMA_CR_N_M2, presion_n_m2)
