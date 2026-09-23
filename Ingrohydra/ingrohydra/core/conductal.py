"""
Hidraulica de un conducto (cano) pluvial a seccion llena.

A diferencia de una canaleta (canal abierto) o de una bajante vertical (flujo
anular), un conductal enterrado de la red pluvial se dimensiona **a seccion
llena**: el cano corre completo y se compara su capacidad de transporte con el
caudal a evacuar del tramo.

Geometria de la seccion circular llena (diametro d):

    A = pi * d^2 / 4        area hidraulica          [m2]
    P = pi * d              perimetro mojado          [m]
    R = A / P = d / 4       radio hidraulico          [m]

La velocidad y el caudal salen de Manning (ver `core.manning`):

    V  = (1/n) * R^(2/3) * S^(1/2)                    [m/s]
    Qc = cantidad * V * A                             [m3/s]

`cantidad` es el numero de conductales en paralelo del tramo (la planilla lo
llama "cantidad de conductales"); por defecto 1.

El caudal a evacuar se obtiene por el **metodo racional** a partir de la
superficie de evacuacion acumulada del tramo:

    Qbi = Sta * I / (1000 * 3600)                     [m3/s]

con `Sta` la superficie acumulada [m2] e `I` la intensidad de lluvia [mm/h]
(1 mm/h sobre 1 m2 = 1 lt/h; de ahi el divisor 1000*3600 para pasar a m3/s).

Fuente: planilla `PC - Pluvial.xlsx`, hoja "Conductuales".
"""

from __future__ import annotations
from dataclasses import dataclass
import math

from . import manning


@dataclass
class SeccionLlena:
    """Geometria de un cano circular a seccion llena."""
    diametro: float           # d [m]
    area: float               # A [m2]
    perimetro: float          # P [m]
    radio_hidraulico: float   # R [m]


def seccion_llena(diametro_m: float) -> SeccionLlena:
    """Geometria de un cano circular lleno de diametro `diametro_m` [m]."""
    if diametro_m <= 0:
        raise ValueError("El diametro debe ser mayor que cero.")
    area = math.pi * diametro_m ** 2 / 4.0
    perimetro = math.pi * diametro_m
    radio = area / perimetro          # = d / 4
    return SeccionLlena(diametro_m, area, perimetro, radio)


def capacidad(diametro_m: float, pendiente: float, n: float,
              cantidad: int = 1) -> tuple[float, float]:
    """Capacidad de transporte del tramo a seccion llena.

    Devuelve `(velocidad, caudal)` en (m/s, m3/s). `cantidad` es el numero de
    conductales en paralelo (el caudal total es cantidad veces el de uno).
    """
    if cantidad < 1:
        raise ValueError("La cantidad de conductales debe ser >= 1.")
    s = seccion_llena(diametro_m)
    v = manning.velocidad(s.radio_hidraulico, pendiente, n)
    q = cantidad * v * s.area
    return v, q


def caudal_racional(superficie_acumulada_m2: float,
                    intensidad_mmh: float) -> float:
    """Caudal a evacuar por el metodo racional [m3/s].

        Qbi = Sta * I / (1000 * 3600)
    """
    if superficie_acumulada_m2 < 0:
        raise ValueError("La superficie de evacuacion no puede ser negativa.")
    if intensidad_mmh < 0:
        raise ValueError("La intensidad de lluvia no puede ser negativa.")
    return superficie_acumulada_m2 * intensidad_mmh / (1000.0 * 3600.0)
