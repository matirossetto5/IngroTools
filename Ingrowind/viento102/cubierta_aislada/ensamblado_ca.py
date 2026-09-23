"""Ensamblado final de la presión de viento de diseño para C&R de
cubierta aislada (edificios abiertos).

Fuente normativa: CIRSOC 102-25, Art. 5.5.2, Ec. (5.5-1):
p = qh * G * CN

donde qh es la presión dinámica a la altura media de cubierta (Art.
1.13.2, ya implementado en ``edificio_sprfv.presion_dinamica``) y G es
el factor de efecto de ráfaga (Art. 1.9, ya implementado en
``edificio_sprfv.factor_rafaga``). A diferencia del resto del Cap. 5,
esta ecuación NO resta presión interna (GCpi): el propio CN ya es una
presión neta que incluye ambas superficies de la cubierta (Nota 1 de
las Figs. 5.5-1/5.5-2/5.5-3).
"""

from __future__ import annotations

from dataclasses import dataclass

from .coeficientes_presion_ca import CasosCN

_H_L_MINIMO = 0.25
_H_L_MAXIMO = 1.0
_THETA_MAXIMO = 45.0


def es_aplicable(h: float, l: float, theta: float) -> bool:
    """Condiciones del Art. 5.5.1 para poder aplicar el Art. 5.5.2:
    0,25 <= h/L <= 1,0 y theta <= 45°."""

    if h <= 0 or l <= 0:
        raise ValueError("h y L deben ser positivos.")
    razon = h / l
    return _H_L_MINIMO <= razon <= _H_L_MAXIMO and theta <= _THETA_MAXIMO


@dataclass(frozen=True)
class PresionesCN:
    """Presión de viento de diseño (N/m2) para los casos positivo y
    negativo de CN, Ec. (5.5-1)."""

    positiva: float
    negativa: float


def calcular_presion_cn(qh: float, g: float, cn: CasosCN) -> PresionesCN:
    """Presión de viento de diseño, Ec. (5.5-1): p = qh*G*CN.

    Se aplica por separado a ``cn.positivo`` y ``cn.negativo`` (ambos
    casos de carga deben verificarse, Nota 4 de las figuras de CN).
    """

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return PresionesCN(positiva=qh * g * cn.positivo, negativa=qh * g * cn.negativo)
