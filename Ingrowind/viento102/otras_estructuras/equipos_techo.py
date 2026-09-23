"""Fuerzas de viento sobre estructuras y equipamientos ubicados sobre
techos de edificios (SPRFV).

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.5.1 "Estructuras y
equipamientos ubicados sobre techos de edificios" (pág. Cap.4-104/105
del PDF), Ecs. (4.5-2) y (4.5-3). A diferencia de la mayoría de las
figuras del Cap. 4/5, este artículo no trae tabla ni figura propia: son
dos expresiones cerradas con reducción lineal del coeficiente (GCr).

No aplica a paneles solares sobre techo (Arts. 4.5.3/4.5.4, remitidos
explícitamente por este mismo artículo) ni a las demás "otras
estructuras" del Art. 4.5 (chimeneas, tanques, carteles abiertos,
entramados, torres reticuladas -- Figs. 4.5-1 a 4.5-3, no
implementadas en este bloque).

Resuelve la dependencia que había quedado pendiente en
``edificio_cr.parte4_accesorios`` (Art. 5.8 de C&R: "la fuerza lateral
Ff / fuerza vertical Fv calculada según el artículo 4.5.1" -- esas
funciones reciben la fuerza ya calculada acá como parámetro).
"""

from __future__ import annotations

GCR_LATERAL_MAXIMO: float = 1.9
"""Ec. (4.5-2), Fh: (GCr) para Af < 0,1*B*h."""

GCR_VERTICAL_MAXIMO: float = 1.5
"""Ec. (4.5-3), Fv: (GCr) para Ar < 0,1*B*L."""

GCR_MINIMO: float = 1.0
"""Ambas ecuaciones: (GCr) se reduce linealmente hasta 1,0 cuando el
área del equipamiento se aproxima al área del edificio (B*h o B*L)."""


def _gcr_reducido(area_equipamiento: float, area_umbral: float, area_edificio: float, gcr_maximo: float) -> float:
    if area_equipamiento <= 0:
        raise ValueError("El área del equipamiento debe ser positiva.")
    if area_edificio <= area_umbral:
        raise ValueError("El área del edificio debe ser mayor que el área umbral (0,1*área edificio).")
    if area_equipamiento <= area_umbral:
        return gcr_maximo
    if area_equipamiento >= area_edificio:
        return GCR_MINIMO
    t = (area_equipamiento - area_umbral) / (area_edificio - area_umbral)
    return gcr_maximo + t * (GCR_MINIMO - gcr_maximo)


def gcr_lateral(area_proyectada_af_m2: float, b: float, h: float) -> float:
    """(GCr) para la fuerza lateral Fh, Ec. (4.5-2).

    1,9 para Af < 0,1*B*h; se reduce linealmente hasta 1,0 cuando Af
    llega a B*h (área total de la fachada del edificio sobre la que
    se apoya el equipamiento).
    """

    if b <= 0 or h <= 0:
        raise ValueError("B y h deben ser positivos.")
    return _gcr_reducido(area_proyectada_af_m2, 0.1 * b * h, b * h, GCR_LATERAL_MAXIMO)


def gcr_vertical(area_proyectada_ar_m2: float, b: float, l: float) -> float:
    """(GCr) para la fuerza vertical de levantamiento Fv, Ec. (4.5-3).

    1,5 para Ar < 0,1*B*L; se reduce linealmente hasta 1,0 cuando Ar
    llega a B*L (área total de la planta del edificio).
    """

    if b <= 0 or l <= 0:
        raise ValueError("B y L deben ser positivos.")
    return _gcr_reducido(area_proyectada_ar_m2, 0.1 * b * l, b * l, GCR_VERTICAL_MAXIMO)


def calcular_fuerza_lateral(qh: float, gcr: float, area_proyectada_af_m2: float) -> float:
    """Fh: fuerza lateral de diseño, en N. Ec. (4.5-2): Fh = qh*(GCr)*Af.

    Se aplica a una altura sobre la superficie del techo igual o mayor
    que la del centroide de Af (Art. 4.5.1) -- ese punto de aplicación
    no lo deriva esta función, queda a cargo de quien ensambla el
    cálculo.
    """

    if qh <= 0 or area_proyectada_af_m2 <= 0:
        raise ValueError("qh y area_proyectada_af_m2 deben ser positivos.")
    return qh * gcr * area_proyectada_af_m2


def calcular_fuerza_vertical(qh: float, gcr: float, area_proyectada_ar_m2: float) -> float:
    """Fv: fuerza vertical de levantamiento de diseño, en N.
    Ec. (4.5-3): Fv = qh*(GCr)*Ar."""

    if qh <= 0 or area_proyectada_ar_m2 <= 0:
        raise ValueError("qh y area_proyectada_ar_m2 deben ser positivos.")
    return qh * gcr * area_proyectada_ar_m2
