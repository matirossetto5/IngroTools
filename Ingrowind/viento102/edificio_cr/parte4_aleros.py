"""C&R de Edificio, Parte 4: aleros adosados a paredes de edificios
(CIRSOC 102-25, Cap. 5, Art. 5.9).

Un alero adosado ("attached canopy") es distinto de un voladizo de
cubierta (Art. 5.7, ``parte4_accesorios.py``): el voladizo es una
extensión de la cubierta con igual pendiente, mientras que el alero
adosado es un elemento aparte adherido a una pared, con su propia
estructura (típicamente marquesinas de entrada, aleros de retail,
etc.), restringido a pendiente <=2% (Art. 5.9, comentario).

Fuente normativa: Art. 5.9, Ec. (5.9-1), Tabla 5.9-1 (pasos), Tablas
C 5.9-1 a C 5.9-4 (pág. Cap.5-156 a 158 del PDF, texto con fórmulas
explícitas -- a diferencia de la mayoría de las figuras del capítulo,
esta SÍ tiene tabla de ecuaciones, no hubo que leer gráficos).

Cada tabla de ecuaciones se verificó recalculando manualmente el valor
en cada punto de quiebre impreso (p. ej. Tabla C 5.9-1, superficie
superior: en A=10, -1,15+0,4*log10(10) = -0,75, coincide con el
extremo dado) antes de transcribirla como lista de puntos
(``gcp_multitramo_log``), igual que en ``coeficientes_presion_cr.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .coeficientes_presion_cr import CasosCpCR, gcp_multitramo_log


class SuperficieAlero(Enum):
    """Fuente: Fig. 5.9-1A / 5.9-2A, que dan (GCp) por separado para
    cada superficie física del alero (usadas para dimensionar las
    fijaciones de los elementos de cada superficie, Art. 5.9
    comentario)."""

    SUPERIOR = "superior"
    INFERIOR = "inferior"


# --- Edificios h<=20 m: Fig. 5.9-1A (por superficie) y 5.9-1B (neto) -------

_ALERO_H20_POR_SUPERFICIE: dict[SuperficieAlero, list[tuple[float, float]]] = {
    SuperficieAlero.SUPERIOR: [(1.0, -1.15), (10.0, -0.75)],
    SuperficieAlero.INFERIOR: [(1.0, -0.8), (10.0, -0.65)],
}
_ALERO_H20_POSITIVO: list[tuple[float, float]] = [(1.0, 0.8), (10.0, 0.6)]
"""Tabla C 5.9-1: positivo, común a ambas superficies."""

_ALERO_H20_NETO_NEGATIVO_ALTA: list[tuple[float, float]] = [(1.0, -1.4), (10.0, -1.1)]
"""0,9<=hc/he<=1 (Tabla C 5.9-2)."""
_ALERO_H20_NETO_NEGATIVO_MEDIA: list[tuple[float, float]] = [(1.0, -0.9), (10.0, -0.65)]
"""0,5<hc/he<0,9 (Tabla C 5.9-2)."""
_ALERO_H20_NETO_NEGATIVO_BAJA: list[tuple[float, float]] = [(1.0, -0.6), (10.0, -0.5)]
"""hc/he<=0,5 (Tabla C 5.9-2)."""
_ALERO_H20_NETO_POSITIVO: list[tuple[float, float]] = [(1.0, 0.9), (10.0, 0.65)]
"""Tabla C 5.9-2: positivo, para todo hc/he."""


def gcp_alero_adosado_por_superficie_h20(superficie: SuperficieAlero, area_m2: float) -> CasosCpCR:
    """GCp por superficie de un alero adosado, edificios h<=20 m (Fig.
    5.9-1A / Tabla C 5.9-1). Usar para dimensionar las fijaciones de
    los elementos de cada superficie por separado."""

    negativo = gcp_multitramo_log(area_m2, _ALERO_H20_POR_SUPERFICIE[superficie])
    positivo = gcp_multitramo_log(area_m2, _ALERO_H20_POSITIVO)
    return CasosCpCR(positivo=positivo, negativo=negativo)


def gcp_alero_adosado_neto_h20(hc_he: float, area_m2: float) -> CasosCpCR:
    """(GCpn) neto combinado de un alero adosado, edificios h<=20 m
    (Fig. 5.9-1B / Tabla C 5.9-2). Usar para dimensionar la estructura
    del alero (vigas, columnas, fijaciones al edificio) -- o como único
    valor aplicable si el alero tiene una sola superficie física.

    ``hc_he`` es la relación entre la altura del alero en el borde
    exterior (hc) y en el borde adosado a la pared (he) -- Fig. 5.9-1B.
    """

    if hc_he < 0:
        raise ValueError("hc_he debe ser >= 0.")
    if hc_he >= 0.9:
        tabla = _ALERO_H20_NETO_NEGATIVO_ALTA
    elif hc_he > 0.5:
        tabla = _ALERO_H20_NETO_NEGATIVO_MEDIA
    else:
        tabla = _ALERO_H20_NETO_NEGATIVO_BAJA
    negativo = gcp_multitramo_log(area_m2, tabla)
    positivo = gcp_multitramo_log(area_m2, _ALERO_H20_NETO_POSITIVO)
    return CasosCpCR(positivo=positivo, negativo=negativo)


# --- Edificios h>20 m: Fig. 5.9-2A (por superficie) y 5.9-2B (neto) --------

_ALERO_H_MAYOR_20_POR_SUPERFICIE: dict[SuperficieAlero, list[tuple[float, float]]] = {
    SuperficieAlero.SUPERIOR: [(1.0, -1.9), (10.0, -1.7), (100.0, -1.0)],
    SuperficieAlero.INFERIOR: [(1.0, -1.0), (10.0, -0.8), (100.0, -0.5)],
}
_ALERO_H_MAYOR_20_POSITIVO: list[tuple[float, float]] = [(1.0, 0.8), (10.0, 0.6)]
"""Tabla C 5.9-3: positivo, común a ambas superficies (sin tramo
adicional hasta A=100: se satura en 0,6 desde A=10, igual que la tabla
de h<=20 m)."""

_ALERO_H_MAYOR_20_NETO_NEGATIVO_ALTA: list[tuple[float, float]] = [(1.0, -2.3), (10.0, -2.1), (100.0, -1.2)]
"""0,9<=hc/he<=1 (Tabla C 5.9-4)."""
_ALERO_H_MAYOR_20_NETO_NEGATIVO_MEDIA: list[tuple[float, float]] = [(1.0, -1.3), (10.0, -0.75)]
"""0,1<hc/he<0,9 (Tabla C 5.9-4). El reglamento no define un tercer
tramo para hc/he<=0,1 en esta tabla (a diferencia de la Tabla C 5.9-2
para h<=20 m, que sí cubre hc/he<=0,5) -- ver ValueError en
``gcp_alero_adosado_neto_h_mayor_20`` para ese caso."""
_ALERO_H_MAYOR_20_NETO_POSITIVO: list[tuple[float, float]] = [(1.0, 0.9), (10.0, 0.65)]
"""Tabla C 5.9-4: positivo, para todo hc/he."""


def gcp_alero_adosado_por_superficie_h_mayor_20(superficie: SuperficieAlero, area_m2: float) -> CasosCpCR:
    """GCp por superficie de un alero adosado, edificios h>20 m (Fig.
    5.9-2A / Tabla C 5.9-3)."""

    negativo = gcp_multitramo_log(area_m2, _ALERO_H_MAYOR_20_POR_SUPERFICIE[superficie])
    positivo = gcp_multitramo_log(area_m2, _ALERO_H_MAYOR_20_POSITIVO)
    return CasosCpCR(positivo=positivo, negativo=negativo)


def gcp_alero_adosado_neto_h_mayor_20(hc_he: float, area_m2: float) -> CasosCpCR:
    """(GCpn) neto combinado de un alero adosado, edificios h>20 m (Fig.
    5.9-2B / Tabla C 5.9-4).

    Fuente: la tabla solo define dos bandas de hc/he (0,9 a 1 y 0,1 a
    0,9); a diferencia de la tabla para h<=20 m, NO hay un valor
    definido para hc/he<=0,1 -- se lanza ValueError en ese caso en vez
    de asumir un valor no verificado.
    """

    if hc_he < 0:
        raise ValueError("hc_he debe ser >= 0.")
    if hc_he >= 0.9:
        tabla = _ALERO_H_MAYOR_20_NETO_NEGATIVO_ALTA
    elif hc_he > 0.1:
        tabla = _ALERO_H_MAYOR_20_NETO_NEGATIVO_MEDIA
    else:
        raise ValueError(
            "Tabla C 5.9-4 no define (GCpn) para hc_he<=0,1 en edificios h>20 m."
        )
    negativo = gcp_multitramo_log(area_m2, tabla)
    positivo = gcp_multitramo_log(area_m2, _ALERO_H_MAYOR_20_NETO_POSITIVO)
    return CasosCpCR(positivo=positivo, negativo=negativo)


# --- Excepción: interpolación para 20 m < h < 30 m -------------------------


def _interpolar_lineal(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    if x1 == x0:
        return y0
    t = (x - x0) / (x1 - x0)
    return y0 + t * (y1 - y0)


def gcp_alero_adosado_por_superficie_interpolado(h: float, superficie: SuperficieAlero, area_m2: float) -> CasosCpCR:
    """Excepción 1 del Art. 5.9: para 20 m < h < 30 m, alternativa a usar
    directamente la Fig. 5.9-2A -- interpolar linealmente en h entre el
    valor a h=20 m (Fig. 5.9-1A) y el valor a h=30 m (Fig. 5.9-2A).

    Esta función implementa esa alternativa explícitamente opcional
    (el reglamento dice "como alternativa al uso de..."); el método
    principal, sin excepción, es usar directamente
    ``gcp_alero_adosado_por_superficie_h20`` o
    ``gcp_alero_adosado_por_superficie_h_mayor_20`` según corresponda.
    """

    if not (20.0 < h < 30.0):
        raise ValueError("Esta interpolación solo aplica para 20 m < h < 30 m (Art. 5.9, Excepción 1).")
    caso_20 = gcp_alero_adosado_por_superficie_h20(superficie, area_m2)
    caso_30 = gcp_alero_adosado_por_superficie_h_mayor_20(superficie, area_m2)
    return CasosCpCR(
        positivo=_interpolar_lineal(h, 20.0, caso_20.positivo, 30.0, caso_30.positivo),
        negativo=_interpolar_lineal(h, 20.0, caso_20.negativo, 30.0, caso_30.negativo),
    )


def gcp_alero_adosado_neto_interpolado(h: float, hc_he: float, area_m2: float) -> CasosCpCR:
    """Excepción 2 del Art. 5.9: análoga a
    ``gcp_alero_adosado_por_superficie_interpolado`` pero para el
    (GCpn) neto combinado (Figs. 5.9-1B y 5.9-2B), para 20 m < h < 30 m.
    """

    if not (20.0 < h < 30.0):
        raise ValueError("Esta interpolación solo aplica para 20 m < h < 30 m (Art. 5.9, Excepción 2).")
    caso_20 = gcp_alero_adosado_neto_h20(hc_he, area_m2)
    caso_30 = gcp_alero_adosado_neto_h_mayor_20(hc_he, area_m2)
    return CasosCpCR(
        positivo=_interpolar_lineal(h, 20.0, caso_20.positivo, 30.0, caso_30.positivo),
        negativo=_interpolar_lineal(h, 20.0, caso_20.negativo, 30.0, caso_30.negativo),
    )


# --- Ensamblado: Ec. (5.9-1) -------------------------------------------


@dataclass(frozen=True)
class PresionAlero:
    positivo: float
    negativo: float


def calcular_presion_alero_adosado(qh: float, gcp: CasosCpCR) -> PresionAlero:
    """Presión de viento de diseño sobre un alero adosado, en N/m2.

    Fuente: CIRSOC 102-25, Art. 5.9, Ec. (5.9-1): p = qh*(GCp) -- sin
    término de (GCpi): el (GCp) de estas figuras ya es un coeficiente
    de presión NETA (incluye la diferencia entre ambas caras del alero,
    o la presión neta de una única superficie), a diferencia de las
    demás partes del capítulo. ``qh`` es la presión dinámica a la
    altura media de cubierta (del EDIFICIO, no del alero).
    """

    return PresionAlero(positivo=qh * gcp.positivo, negativo=qh * gcp.negativo)
