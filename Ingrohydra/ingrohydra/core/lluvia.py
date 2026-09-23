"""
Aporte pluvial: conversion de intensidad de lluvia a caudal a evacuar.

Metodo racional simplificado usado en la planilla de origen:

    i [lts/(min.m2)] = I [mm/h] / 60
    Q [lts/min]      = i * A_influencia [m2]
    Q [m3/s]         = Q [lts/min] / 60000

Nota sobre unidades: 1 mm/h sobre 1 m2 = 1 lt/h = 1/60 lt/min. De ahi el /60.
El coeficiente de escurrimiento (C) se toma = 1.0 por defecto (superficie
impermeable, cubierta); puede reducirse para superficies permeables.
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class AportePluvial:
    """Resultado del calculo de agua recolectada sobre un area."""
    intensidad_mmh: float          # I [mm/h]
    intensidad_lmin_m2: float      # i [lts/(min.m2)]
    area_m2: float                 # A [m2]
    coef_escurrimiento: float      # C [-]
    caudal_lmin: float             # Q [lts/min]
    caudal_m3s: float              # Q [m3/s]


def aporte(intensidad_mmh: float, area_m2: float,
           coef_escurrimiento: float = 1.0) -> AportePluvial:
    """Agua recolectada sobre un area dada una intensidad de lluvia."""
    if intensidad_mmh < 0:
        raise ValueError("La intensidad de lluvia no puede ser negativa.")
    if area_m2 < 0:
        raise ValueError("El area de influencia no puede ser negativa.")
    if not 0 < coef_escurrimiento <= 1:
        raise ValueError("El coeficiente de escurrimiento debe estar en (0, 1].")

    i = intensidad_mmh / 60.0
    q_lmin = i * area_m2 * coef_escurrimiento
    q_m3s = q_lmin / 60000.0
    return AportePluvial(intensidad_mmh, i, area_m2, coef_escurrimiento,
                         q_lmin, q_m3s)
