"""Orientación con brújula: rotula con puntos cardinales los ejes del edificio y las direcciones de viento.

El edificio se orienta con UN dato: el rumbo del eje de la cumbrera, en grados desde el Norte hacia el Este
(0° = N, 90° = E). Como el SPRFV evalúa cada dirección en ambos sentidos (Fig. 2.4-1: «normal» y «paralela a la
cumbrera»), se rotulan ejes, no sentidos: «N–S», «ENE–OSO», etc. Solo presentación: no cambia ningún cálculo."""

from __future__ import annotations

import math

PUNTOS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO")


def rumbo_cardinal(grados: float) -> str:
    """Punto cardinal de 16 vientos (N, NNE, …, NNO) más cercano a un rumbo en grados desde el Norte."""
    return PUNTOS[round((grados % 360.0) / 22.5) % 16]


def eje_cardinal(grados: float) -> str:
    """Rótulo del eje de un rumbo: «N–S», «NE–SO», «ENE–OSO»…"""
    return f"{rumbo_cardinal(grados)}–{rumbo_cardinal(grados + 180.0)}"


def rumbo_normal(rumbo_cumbrera: float) -> float:
    """Rumbo (en [0, 180)) del eje normal a la cumbrera."""
    return (rumbo_cumbrera + 90.0) % 180.0


def eje_viento(rumbo_cumbrera: float, normal_a_cumbrera: bool) -> str:
    """Eje cardinal del viento: normal a la cumbrera (rumbo + 90°) o paralelo a ella."""
    return eje_cardinal(rumbo_normal(rumbo_cumbrera) if normal_a_cumbrera else rumbo_cumbrera % 180.0)


def vector_norte(rumbo_cumbrera: float) -> tuple[float, float]:
    """Dirección del Norte en el plano de la planta con +x a lo largo de la cumbrera e +y normal a ella (antihorario
    desde +x): con la cumbrera hacia el Norte (0°) el Norte es +x; con la cumbrera E–O (90°) es +y."""
    a = math.radians(rumbo_cumbrera)
    return math.cos(a), math.sin(a)


def validar_rumbo(valor: float) -> float:
    if not math.isfinite(valor):
        raise ValueError("El rumbo debe ser un número finito.")
    return valor % 360.0
