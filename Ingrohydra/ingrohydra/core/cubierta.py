"""
Area de influencia a partir de la geometria de la cubierta.

Complementa a `lluvia.py`: mientras que `lluvia.aporte` convierte un area en
caudal, este modulo *deriva* ese area desde el techo y la reparte en tramos
(cada tramo descarga en una bajada).

Modelo geometrico
-----------------
La canaleta recoge el agua de un faldon (plano inclinado del techo):

    A_faldon = largo_faldon * ancho_faldon

La canaleta se divide en `n_tramos` tramos iguales; cada tramo descarga en una
bajada, de modo que:

    A_por_tramo = A_faldon / n_tramos
    n_bajadas   = n_tramos
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Cubierta:
    """Reparto del area de captacion de un faldon entre tramos/bajadas."""
    largo_faldon: float        # m (direccion del alero / cumbrera)
    ancho_faldon: float        # m (del alero a la cumbrera)
    n_tramos: int              # tramos = bajadas
    area_faldon: float         # A_faldon = largo * ancho  [m2]
    area_por_tramo: float      # area que descarga en cada bajada [m2]


def cubierta(largo_faldon: float, ancho_faldon: float,
             n_tramos: int = 1) -> Cubierta:
    """Deriva el area de influencia desde las medidas del faldon.

    `n_tramos` es la cantidad de tramos (= bajadas) en que se reparte la
    canaleta; el area que descarga en cada bajada es `A_faldon / n_tramos`.
    """
    if largo_faldon <= 0 or ancho_faldon <= 0:
        raise ValueError("Largo y ancho de faldon deben ser positivos.")
    if n_tramos < 1:
        raise ValueError("El numero de tramos debe ser >= 1.")

    area_faldon = largo_faldon * ancho_faldon
    return Cubierta(
        largo_faldon=largo_faldon,
        ancho_faldon=ancho_faldon,
        n_tramos=n_tramos,
        area_faldon=area_faldon,
        area_por_tramo=area_faldon / n_tramos,
    )
