"""Factor de altitud, Ke.

Fuente normativa: CIRSOC 102-25, Art. 1.12 "Factor de altitud" (Cap. 1,
pág. 58-59) y Tabla 1.12-1 "Factor de altitud del terreno, Ke".

Se incluye en este bloque (1d) porque la Ec. 1.13-1 de presión dinámica
lo usa como factor directo (qz = 0,613 Kz Kzt Kd Ke V^2), aunque el
prompt de arranque no lo había asignado explícitamente a ningún bloque
1a-1f. Sin Ke, qz no se puede calcular.
"""

from __future__ import annotations

import math

KE_APROXIMACION_CONSERVADORA: float = 1.0
"""Art. 1.12, Nota 1: 'La aproximación conservadora Ke = 1,00 se permite
en todos los casos'. Ligeramente no conservador para altitudes bajo el
nivel del mar (diferencia máxima ~1,2% en Argentina, según el propio
comentario), pero explícitamente autorizado por el reglamento siempre."""

_COEFICIENTE_EXPONENCIAL = 0.000119
"""Art. 1.12, Nota 2: Ke = e^(-0,000119 * z), derivado de la fórmula
barométrica (Ec. C 1.12-1) con g=9,807 m/s2, R=287 N·m/(kg·K), T=288 K.
Verificado: g/(R*T) = 9,807/(287*288) = 0,0001186 ≈ 0,000119."""


def calcular_ke(altitud_terreno: float, usar_aproximacion_conservadora: bool = False) -> float:
    """Factor de altitud Ke.

    Fuente: CIRSOC 102-25, Art. 1.12, Nota 2: Ke = e^(-0,000119*z),
    válida para todas las altitudes (incluida bajo el nivel del mar,
    donde da Ke > 1). Verificada contra la Tabla 1.12-1: z=1800m ->
    Ke=0,807 (tabla: 0,80); z=900m -> Ke=0,898 (tabla: 0,90).

    Parameters
    ----------
    altitud_terreno:
        Altitud del terreno sobre el nivel del mar, en m (puede ser
        negativa).
    usar_aproximacion_conservadora:
        Si True, ignora ``altitud_terreno`` y devuelve 1,0 (Nota 1,
        siempre permitido, aunque levemente no conservador bajo el
        nivel del mar).
    """

    if usar_aproximacion_conservadora:
        return KE_APROXIMACION_CONSERVADORA
    return math.exp(-_COEFICIENTE_EXPONENCIAL * altitud_terreno)
