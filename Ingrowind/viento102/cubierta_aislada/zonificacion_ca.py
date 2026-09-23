"""Distancia de borde 'a' que define las zonas de C&R de cubierta
aislada (edificios abiertos).

Fuente normativa: CIRSOC 102-25, Cap. 5, Figuras 5.5-1, 5.5-2 y 5.5-3,
Notación (idéntica en las tres figuras, pág. Cap.5-184 a 186 del PDF):
"a = 10% de la menor dimensión horizontal, o 0,4h, lo que sea menor,
pero no menos del 4% de la menor dimensión horizontal ni menos de 1 m."

A diferencia de ``edificio_cr.zonificacion.calcular_a`` (Fig. 5.3-1),
esta Parte 3 no define ninguna excepción para edificios grandes de baja
pendiente -- se usa siempre la fórmula base.
"""

from __future__ import annotations


def calcular_a_cubierta_aislada(menor_dimension: float, h: float) -> float:
    """Distancia de borde 'a' (m) para las zonas de C&R de cubierta
    aislada (Figs. 5.5-1/5.5-2/5.5-3, Notación).

    ``menor_dimension`` es la menor dimensión horizontal en planta del
    edificio abierto, en m.
    """

    if menor_dimension <= 0 or h <= 0:
        raise ValueError("menor_dimension y h deben ser positivas.")
    a_candidato = min(0.10 * menor_dimension, 0.4 * h)
    piso = max(0.04 * menor_dimension, 1.0)
    return max(a_candidato, piso)
