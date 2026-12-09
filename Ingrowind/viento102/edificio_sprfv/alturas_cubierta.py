"""Conversión entre las formas de dar la altura de una nave a dos aguas.

El núcleo de cálculo trabaja con ``h`` (altura media de cubierta, Art. 1.3) y ``θ``. En obra lo habitual
es conocer la altura de columna (alero) y la altura de cumbrera, o la pendiente. Este módulo convierte
entre esas formas con la misma convención que ``reportes.visual_edificio.geometria_valida``:

    cumbrera − alero = (B / 2)·tan θ          (B = dimensión normal a la cumbrera)
    h = alero                    si θ ≤ 10°    (Art. 1.3 / Fig. 2.4-1, Simbología)
    h = (alero + cumbrera) / 2   si θ > 10°

Solo vale para cubierta a dos aguas simétrica.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

THETA_H_ALERO_GRADOS = 10.0
"""Para θ ≤ 10° la altura h de cálculo es la del alero."""


@dataclass(frozen=True)
class AlturasNave:
    alero: float
    cumbrera: float
    h: float
    theta: float


def _validar(alero: float, normal_cumbrera: float) -> None:
    if normal_cumbrera <= 0:
        raise ValueError("La dimensión normal a la cumbrera debe ser positiva.")
    if alero <= 0:
        raise ValueError("La altura de columna debe ser positiva.")


def _h(alero: float, cumbrera: float, theta: float) -> float:
    return alero if theta <= THETA_H_ALERO_GRADOS else (alero + cumbrera) / 2.0


def desde_columna_y_theta(alero: float, theta: float, normal_cumbrera: float) -> AlturasNave:
    """Altura de columna (alero) y pendiente θ [°] → cumbrera y h."""
    _validar(alero, normal_cumbrera)
    if not 0 <= theta < 90:
        raise ValueError("La pendiente θ debe estar entre 0° y 90°.")
    cumbrera = alero + (normal_cumbrera / 2.0) * math.tan(math.radians(theta))
    return AlturasNave(alero, cumbrera, _h(alero, cumbrera, theta), theta)


def desde_columna_y_cumbrera(alero: float, cumbrera: float, normal_cumbrera: float) -> AlturasNave:
    """Altura de columna (alero) y altura de cumbrera → θ [°] y h."""
    _validar(alero, normal_cumbrera)
    if cumbrera < alero:
        raise ValueError("La altura de cumbrera no puede ser menor que la de columna.")
    theta = math.degrees(math.atan2(2.0 * (cumbrera - alero), normal_cumbrera))
    return AlturasNave(alero, cumbrera, _h(alero, cumbrera, theta), theta)


def desde_h_y_theta(h: float, theta: float, normal_cumbrera: float) -> AlturasNave:
    """Altura media h y pendiente θ [°] → alero y cumbrera (inversa de ``_h``)."""
    if normal_cumbrera <= 0:
        raise ValueError("La dimensión normal a la cumbrera debe ser positiva.")
    if h <= 0:
        raise ValueError("La altura h debe ser positiva.")
    if not 0 <= theta < 90:
        raise ValueError("La pendiente θ debe estar entre 0° y 90°.")
    tangente = math.tan(math.radians(theta))
    if theta <= THETA_H_ALERO_GRADOS:
        alero, cumbrera = h, h + (normal_cumbrera / 2.0) * tangente
    else:
        alero, cumbrera = h - (normal_cumbrera / 4.0) * tangente, h + (normal_cumbrera / 4.0) * tangente
    if alero <= 0:
        raise ValueError("La altura media es incompatible con la pendiente (el alero quedaría bajo cero).")
    return AlturasNave(alero, cumbrera, h, theta)
