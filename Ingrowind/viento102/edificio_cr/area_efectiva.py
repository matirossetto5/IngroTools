"""Área efectiva de viento de un componente (para entrar a las curvas de (GCp)).

Fuente normativa: CIRSOC 102-25, Cap. 1, definición de «área efectiva de viento» y su Comentario: en componentes
largos y angostos (correas, montantes, paneles de cubierta entre apoyos) el área efectiva es la longitud del tramo
multiplicada por un ancho efectivo que no debe ser menor que un tercio de la longitud del tramo; para sujetadores de
revestimientos no debe ser mayor que el área tributaria de un sujetador. Esa área se usa SOLO para elegir (GCp); la
carga se aplica luego sobre el área tributaria real del componente.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

TIPO_TRAMO = "tramo"           # correa, montante, panel entre apoyos: ancho efectivo ≥ luz / 3
TIPO_TRIBUTARIA = "tributaria"  # panel, vidrio, sujetador: el área efectiva es el área tributaria


@dataclass(frozen=True)
class AreaEfectiva:
    area_m2: float              # área efectiva para entrar a las figuras
    area_tributaria_m2: float   # luz × ancho tributario real
    ancho_efectivo_m: float
    ajustada: bool              # True si la regla de 1/3 amplió el ancho


def area_efectiva_viento(luz_m: float, ancho_tributario_m: float, tipo: str = TIPO_TRAMO) -> AreaEfectiva:
    """Área efectiva (m²) de un componente de ``luz_m`` entre apoyos y ``ancho_tributario_m`` de ancho tributario."""
    for nombre, v in (("luz", luz_m), ("ancho tributario", ancho_tributario_m)):
        if not math.isfinite(v) or v <= 0:
            raise ValueError(f"La {nombre} debe ser un número positivo.")
    if tipo not in (TIPO_TRAMO, TIPO_TRIBUTARIA):
        raise ValueError(f"Tipo de componente desconocido: {tipo!r}.")
    tributaria = luz_m * ancho_tributario_m
    if tipo == TIPO_TRIBUTARIA:
        return AreaEfectiva(tributaria, tributaria, ancho_tributario_m, False)
    ancho = max(ancho_tributario_m, luz_m / 3.0)
    return AreaEfectiva(luz_m * ancho, tributaria, ancho, ancho > ancho_tributario_m)
