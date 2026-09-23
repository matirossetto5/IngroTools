"""
Catálogo chico de aceros normalizados — IngroCZ (roadmap punto 6).

Hasta ahora `Acero` (ver `dominio.py`) se instanciaba a mano en cada
test/uso (p.ej. `demo.py`: `Acero(Fy=23.5, Fu=41.0)`). Este módulo da
nombre a esos pares Fy/Fu para los aceros que el usuario realmente usa en
sus proyectos, en vez de repetir los números sueltos en cada lugar.

Valores confirmados por el usuario (2026-08-05), NO derivados de tabla por
este código — evita que una tabla mal transcripta introduzca un Fy/Fu
incorrecto en una herramienta auditada:
    F-24: Fy=23,5 kN/cm² (235 MPa), Fu=41,0 kN/cm² (410 MPa) — el par que
          ya usaba `demo.py` a mano.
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
