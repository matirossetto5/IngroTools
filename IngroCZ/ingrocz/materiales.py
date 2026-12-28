"""
Aceros normalizados que se usan en los proyectos — IngroCZ.

Valores confirmados por el autor del proyecto (2026-08-05):
    F-24: Fy=23,5 kN/cm² (235 MPa), Fu=41,0 kN/cm² (410 MPa).
    F-22: Fy=21,5 kN/cm² (215 MPa), Fu=31,0 kN/cm² (310 MPa).

E, G, nu quedan en los defaults de `Acero` (E≈20000 kN/cm², G≈7700 kN/cm²,
nu=0,3 — acero estructural común, no varía entre grados de Fy).
"""

from __future__ import annotations

from .dominio import Acero

F_24 = Acero(Fy=23.5, Fu=41.0)
F_22 = Acero(Fy=21.5, Fu=31.0)

CATALOGO_ACEROS: dict[str, Acero] = {
    "F-24": F_24,
    "F-22": F_22,
}


def acero(nombre: str) -> Acero:
    """Devuelve el `Acero` normalizado por nombre (p.ej. 'F-24')."""
    if nombre not in CATALOGO_ACEROS:
        raise ValueError(
            f"acero {nombre!r} no está en el catálogo. Disponibles: {sorted(CATALOGO_ACEROS)}."
        )
    return CATALOGO_ACEROS[nombre]
