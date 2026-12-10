"""Presión dinámica qz/qh y factor de ráfaga de CIRSOC 102-2005.

Fuente: Art. 5.10 (Ec. 13), Tabla 5 y su Nota 2 (Kz, «Caso 2» = SPRFV con la Figura 3), Art. 5.8.1 (G rígido).
"""

from __future__ import annotations

import math

from ..edificio_sprfv.tipos import GeometriaEdificio
from .constantes import KZ_MAXIMO_2005, TABLA_4, ExposicionA05

Z_MINIMO_KZ = 5.0
"""Tabla 5, Nota 2: para z < 5 m se usa z = 5 m."""


Z_MINIMO_CASO_1 = {ExposicionA05.A: 30.0, ExposicionA05.B: 10.0}
"""Tabla 5, Nota 2 (Observación): «No se debe tomar z menor que 30 m para el Caso 1 en exposición A, ni menos que 10 m
para el Caso 1 en exposición B»."""


def calcular_kz_2005(z: float, exposicion: ExposicionA05, caso: int = 2) -> float:
    """Kz de la Tabla 5. Nota 2: 2,01 (z/zg)^(2/α), con z = 5 m si z < 5 m y el tope 2,01 desde z = zg.

    ``caso=2`` (por defecto): sistema principal resistente con la Figura 3 (SPRFV de edificios). ``caso=1``: componentes
    y revestimientos y SPRFV de baja altura con la Figura 4; además z no baja de 30 m (exposición A) ni de 10 m (B).
    Verificado contra la tabla: C, z = 10 m → 1,00; A, z = 10 m → 0,44 (Caso 2) y 0,68 (Caso 1)."""

    if z < 0:
        raise ValueError("z debe ser >= 0.")
    if caso not in (1, 2):
        raise ValueError("caso debe ser 1 o 2 (Tabla 5).")
    c = TABLA_4[exposicion]
    ze = max(z, Z_MINIMO_KZ)
    if caso == 1:
        ze = max(ze, Z_MINIMO_CASO_1.get(exposicion, 0.0))
    if ze >= c.zg:
        return KZ_MAXIMO_2005
    return KZ_MAXIMO_2005 * (ze / c.zg) ** (2.0 / c.alpha)


def calcular_qz_2005(z: float, v: float, kzt: float, kd: float, i: float, exposicion: ExposicionA05, caso: int = 2) -> float:
    """qz = 0,613 Kz Kzt Kd V² I [N/m²] (Art. 5.10, Ec. 13). Nótese I (2005) en lugar de Ke (2025). ``caso``: ver
    ``calcular_kz_2005`` (1 = componentes y revestimientos)."""

    return 0.613 * calcular_kz_2005(z, exposicion, caso) * kzt * kd * v**2 * i


def calcular_g_rigido_2005(geom: GeometriaEdificio, exposicion: ExposicionA05) -> float:
    """G de una estructura rígida (Art. 5.8.1, Ec. 2 a 5): 0,925 (1 + 1,7 gQ Iz̄ Q)/(1 + 1,7 gv Iz̄), con gQ = gv = 3,4,
    Iz̄ = c (10/z̄)^(1/6), z̄ = máx(0,6 h; zmin), Lz̄ = ℓ (z̄/10)^ε y Q = √(1/(1 + 0,63 ((B+h)/Lz̄)^0,63)). Se permite
    adoptar 0,85 en su lugar (``G_RIGIDO_POR_DEFECTO_2005``)."""

    c = TABLA_4[exposicion]
    z_barra = max(0.6 * geom.h, c.zmin)
    iz = c.c * (10.0 / z_barra) ** (1.0 / 6.0)
    lz = c.l * (z_barra / 10.0) ** c.epsilon
    q = math.sqrt(1.0 / (1.0 + 0.63 * ((geom.B + geom.h) / lz) ** 0.63))
    return 0.925 * (1.0 + 1.7 * 3.4 * iz * q) / (1.0 + 1.7 * 3.4 * iz)


G_RIGIDO_POR_DEFECTO_2005: float = 0.85
"""Art. 5.8.1: «el factor de efecto de ráfaga se debe adoptar igual a 0,85 o se debe determinar mediante la expresión»."""
