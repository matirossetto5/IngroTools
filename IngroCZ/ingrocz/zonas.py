"""
Zonas de la correa: vanos extremos e intermedios, zonas de solape y segmentos entre
arriostramientos. Un «rango» es un par (x inicial, x final) [m] medido desde el primer
apoyo; una lista de rangos en `None` significa toda la correa.
"""

from __future__ import annotations

import numpy as np

from .dominio import GeometriaPortico

Rangos = list[tuple[float, float]]
_TOL = 1e-9


def en_rangos(x: np.ndarray, rangos: Rangos | None) -> np.ndarray:
    """Máscara de los puntos de `x` que caen en alguno de los `rangos` (bordes incluidos)."""
    if rangos is None:
        return np.ones_like(x, dtype=bool)
    m = np.zeros_like(x, dtype=bool)
    for x_ini, x_fin in rangos:
        m |= (x >= x_ini - _TOL) & (x <= x_fin + _TOL)
    return m


def interseccion(a: Rangos | None, b: Rangos | None) -> Rangos | None:
    if a is None:
        return b
    if b is None:
        return a
    pares = [(max(a0, b0), min(a1, b1)) for a0, a1 in a for b0, b1 in b]
    return [(ini, fin) for ini, fin in pares if ini < fin]


# --- Vanos ----------------------------------------------------------------------------
def rangos_de_vano(geo: GeometriaPortico, tipo: str) -> Rangos:
    """Vanos "extremo" (el primero y el último) o "intermedio" (los demás). Con dos luces
    o menos no hay intermedios."""
    L, n = geo.separacion_porticos, geo.n_luces
    if tipo == "extremo":
        return [(0.0, n * L)] if n <= 2 else [(0.0, L), ((n - 1) * L, n * L)]
    if tipo == "intermedio":
        return [] if n <= 2 else [(L, (n - 1) * L)]
    raise ValueError(f"tipo de vano inválido: {tipo!r} (usar 'extremo'/'intermedio')")


def apoyos_de_vano(geo: GeometriaPortico, tipo: str) -> list[int]:
    """Apoyos (0..n_luces) que delimitan los vanos de ese `tipo`."""
    n = geo.n_luces
    if tipo == "extremo":
        return sorted({0, 1, n - 1, n})
    if tipo == "intermedio":
        return [] if n <= 2 else list(range(1, n))
    raise ValueError(f"tipo de vano inválido: {tipo!r} (usar 'extremo'/'intermedio')")


# --- Solapes --------------------------------------------------------------------------
def zonas_de_solape(geo: GeometriaPortico) -> Rangos:
    """Zonas con dos perfiles superpuestos, uniendo las que se tocan. En un apoyo interior
    el solape va centrado; en uno extremo, entero hacia adentro."""
    L, zonas = geo.separacion_porticos, []
    for s in geo.solapes:
        if s.longitud <= 0:
            continue
        x = s.apoyo_id * L
        izq = 0.0 if s.apoyo_id == 0 else s.longitud / (1.0 if s.apoyo_id == geo.n_luces else 2.0)
        der = 0.0 if s.apoyo_id == geo.n_luces else s.longitud / (1.0 if s.apoyo_id == 0 else 2.0)
        zonas.append((x - izq, x + der))
    unidas: Rangos = []
    for ini, fin in sorted(zonas):
        if unidas and ini <= unidas[-1][1] + _TOL:
            unidas[-1] = (unidas[-1][0], max(unidas[-1][1], fin))
        else:
            unidas.append((ini, fin))
    return unidas


def rangos_fuera_de_solapes(geo: GeometriaPortico) -> Rangos | None:
    """El resto de la correa, donde trabaja un perfil solo (`None` si no hay solapes)."""
    zonas = zonas_de_solape(geo)
    if not zonas:
        return None
    bordes = [0.0, *(x for zona in zonas for x in zona), geo.n_luces * geo.separacion_porticos]
    return [(ini, fin) for ini, fin in zip(bordes[::2], bordes[1::2]) if ini < fin - _TOL]


def apoyos_con_solape(geo: GeometriaPortico) -> set[int]:
    return {s.apoyo_id for s in geo.solapes if s.longitud > 0}


# --- Arriostramientos -----------------------------------------------------------------
def x_tillas(geo: GeometriaPortico) -> list[float]:
    """Posición [m] de cada tilla, luz por luz de izquierda a derecha."""
    L, n = geo.separacion_porticos, geo.n_tillas + 1
    return [round(luz * L + k * L / n, 9) for luz in range(geo.n_luces) for k in range(1, n)]


def segmentos_no_arriostrados(geo: GeometriaPortico) -> Rangos:
    """Tramos entre apoyos y tillas, de longitud `geo.longitud_no_arriostrada`."""
    L, n = geo.separacion_porticos, geo.n_tillas + 1
    return [(luz * L + k * L / n, luz * L + (k + 1) * L / n) for luz in range(geo.n_luces) for k in range(n)]
