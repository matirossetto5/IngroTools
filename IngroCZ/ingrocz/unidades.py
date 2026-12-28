"""
Conversión de unidades en el BORDE del sistema — IngroCZ.

El motor de cálculo trabaja siempre en el sistema canónico interno: kN, m,
kN/m, kN/m² (ver encabezado de `dominio.py`). El usuario, en cambio, ingresa
las cargas en TONELADAS (Ton, Ton/m, Ton/m²), igual que en Ingroma Fundar.

Este módulo es la única frontera donde se hace esa conversión, para que el
factor Ton->kN no quede repetido en distintos lugares del código.

Convención de gravedad: g = 9.80665 m/s²  ->  1 tonf = 9.80665 kN.
"""

from __future__ import annotations

GRAVEDAD_NORMAL = 9.80665  # m/s² — aceleración de la gravedad normal
# Nombre completo (no "G") a propósito: `dominio.Acero.G` es el módulo de
# corte del acero (kN/cm²), un significado totalmente distinto — evitar la
# colisión de identificadores entre ambos módulos.
TON_A_KN = GRAVEDAD_NORMAL          # 1 Ton (tonf, fuerza) = 9.80665 kN


def ton_a_kN(valor_ton: float) -> float:
    """Convierte una carga (o carga distribuida, Ton/m o Ton/m²) a kN."""
    return valor_ton * TON_A_KN
