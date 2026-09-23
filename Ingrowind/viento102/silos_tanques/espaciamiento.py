"""Espaciamiento intermedio entre silos/tanques agrupados y aislados.

Fuente normativa: CIRSOC 102-25, Cap. 5, Art. 5.10 (párrafo introductorio,
pág. Cap.5-159): "Los silos, tanques y recipientes cilíndricos verticales
de similar tamaño con espaciamiento de centro a centro mayor que 2
diámetros se tratan como estructuras aisladas. Para espaciamientos
menores de 1,25 diámetros, las estructuras se tratan como agrupadas...
Para espaciamientos intermedios los valores de Cp o Cf se obtienen por
interpolación lineal." La misma regla aparece en el Cap. 4, Art. 4.5.2
(SPRFV) para Cf.

El reglamento no distingue la variable de interpolación entre Cp
(C&R) y Cf (SPRFV) ni da una fórmula explícita más allá de "lineal":
se adoptó interpolación lineal en el espaciamiento de centro a centro
``s``, entre el valor AGRUPADO en s=1,25D y el valor AISLADO en s=2D.
"""

from __future__ import annotations


def interpolar_espaciamiento_intermedio(valor_aislado: float, valor_agrupado: float, s: float, d: float) -> float:
    """Interpola linealmente entre el valor AGRUPADO (s<=1,25D) y el
    valor AISLADO (s>=2D) de un mismo Cp o Cf, para espaciamientos de
    centro a centro ``s`` intermedios (1,25D<s<2D).

    Aplica tanto a Cf de SPRFV (Art. 4.5.2) como a (GCp) de C&R (Art.
    5.10): el reglamento da la misma regla para ambos. Fuera de ese
    rango, satura al valor del caso correspondiente (agrupado por
    debajo de 1,25D, aislado por encima de 2D).
    """

    if s <= 0 or d <= 0:
        raise ValueError("s y d deben ser positivos.")
    limite_agrupado = 1.25 * d
    limite_aislado = 2.0 * d
    if s <= limite_agrupado:
        return valor_agrupado
    if s >= limite_aislado:
        return valor_aislado
    t = (s - limite_agrupado) / (limite_aislado - limite_agrupado)
    return valor_agrupado + t * (valor_aislado - valor_agrupado)
