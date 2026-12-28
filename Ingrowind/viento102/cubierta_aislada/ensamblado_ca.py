"""Campo de aplicación del procedimiento de C&R de cubierta aislada
(edificios abiertos).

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
