"""Distancia de borde 'a' que define las zonas de C&R (paredes y cubierta).

Fuente normativa: CIRSOC 102-25, Cap. 5, Figura 5.3-1 "Coeficientes de
presión externa (GCp) - Paredes", Notación (pág. Cap.5-166), aplicable
también a las Figuras 5.3-2 a 5.3-6 (todas remiten a la misma
definición de 'a').

Verificado renderizando la Figura 5.3-1 como imagen (pág. 184 del PDF).
"""

from __future__ import annotations

from ..edificio_sprfv.tipos import PlantaEdificio

_MULTIPLICADOR_H_BASE = 0.4
_MULTIPLICADOR_H_EXCEPCION = 0.8
_DIMENSION_MINIMA_EXCEPCION_M = 90.0
_THETA_MAXIMO_EXCEPCION = 7.0


def _calcular_a_generico(menor_dimension: float, h: float, multiplicador_h: float) -> float:
    if menor_dimension <= 0 or h <= 0:
        raise ValueError("La dimensión y h deben ser positivas.")
    a_candidato = min(0.10 * menor_dimension, multiplicador_h * h)
    piso = max(0.04 * menor_dimension, 1.0)
    return max(a_candidato, piso)


def calcular_a(planta: PlantaEdificio) -> float:
    """Distancia de borde 'a' (m), usada para definir el ancho de las
    zonas de esquina/borde en paredes y cubierta.

    Fuente: CIRSOC 102-25, Fig. 5.3-1, Notación:
    a = 10% de la menor dimensión horizontal, o 0,4h, lo que sea menor,
    pero no menos que 4% de la menor dimensión horizontal o 1 m.

    Excepción (misma figura): para edificios con theta entre 0° y 7° y
    una dimensión horizontal mínima superior a 90 m, la dimensión a se
    limita a un máximo de 0,8h.

    FLAG de interpretación: el reglamento no aclara si, en el caso de
    excepción, el multiplicador de h en la fórmula base (0,4h) se
    reemplaza por 0,8h, o si 0,8h actúa como un techo adicional aparte
    del mínimo(10%B, 0,4h). Este módulo adopta la primera lectura
    (reemplazar 0,4 por 0,8 en el mínimo), que es la única que hace que
    la excepción tenga efecto real -- con la lectura alternativa la
    excepción nunca podría activarse, porque 0,4h ya es siempre <= 0,8h.
    """

    if planta.dimension_cumbrera <= 0 or planta.dimension_normal_cumbrera <= 0:
        raise ValueError("Las dimensiones de planta deben ser positivas.")

    menor_dimension = min(planta.dimension_cumbrera, planta.dimension_normal_cumbrera)

    multiplicador_h = _MULTIPLICADOR_H_BASE
    if planta.theta <= _THETA_MAXIMO_EXCEPCION and menor_dimension > _DIMENSION_MINIMA_EXCEPCION_M:
        multiplicador_h = _MULTIPLICADOR_H_EXCEPCION

    return _calcular_a_generico(menor_dimension, planta.h, multiplicador_h)


def calcular_a_dos_aguas_multiple(menor_dimension_modulo: float, h: float) -> float:
    """Distancia de borde 'a' (m) para cubiertas a dos aguas múltiples.

    Fuente: CIRSOC 102-25, Fig. 5.3-4, Notación: misma fórmula que
    ``calcular_a``, pero 'menor dimensión horizontal' se refiere a UN
    MÓDULO de un solo vano (no al edificio completo), y esta figura no
    define una excepción para dimensiones grandes (a diferencia de la
    Fig. 5.3-1).
    """

    return _calcular_a_generico(menor_dimension_modulo, h, _MULTIPLICADOR_H_BASE)


def calcular_a_diente_sierra(menor_dimension_modulo: float, h: float) -> float:
    """Distancia de borde 'a' (m) para cubiertas en diente de sierra.

    Fuente: CIRSOC 102-25, Fig. 5.3-6, Notación: fórmula textualmente
    idéntica a la de ``calcular_a_dos_aguas_multiple`` (10% de la menor
    dimensión horizontal de un módulo de un solo vano, o 0,4h, la que
    sea menor, con piso de 4%/1m; sin excepción por dimensión grande).
    Se expone como función aparte (no un alias importado directamente)
    para que cada figura tenga su propia función nombrada, siguiendo la
    convención del resto de este módulo.
    """

    return _calcular_a_generico(menor_dimension_modulo, h, _MULTIPLICADOR_H_BASE)


def calcular_a_b(h_b: float, ancho_pared: float) -> float:
    """Distancia aB (m) de la Fig. 5.3-1A: ancho de la franja de presión
    positiva incrementada sobre la superficie horizontal inferior de un
    edificio elevado, adyacente a paredes de un espacio parcialmente
    cerrado.

    Fuente: CIRSOC 102-25, Art. 5.3.2.1, inciso 2: "El valor de aB es
    igual a 0,4hB o el ancho de la pared, lo que sea menor". A
    diferencia de la distancia 'a' de la Fig. 5.3-1 (``calcular_a``),
    esta fórmula NO tiene piso mínimo (4%/1m) ni excepción por
    dimensión grande -- es simplemente el mínimo entre los dos valores
    dados literalmente en el artículo.
    """

    if h_b <= 0 or ancho_pared <= 0:
        raise ValueError("h_b y ancho_pared deben ser positivos.")
    return min(0.4 * h_b, ancho_pared)
