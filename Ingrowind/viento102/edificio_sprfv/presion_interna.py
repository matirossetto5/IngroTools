"""Coeficiente de presión interna, (GCpi).

Fuente normativa: CIRSOC 102-25, Art. 1.11 "Coeficientes de presión
interna" y Tabla 1.11-1 "Coeficientes de presión interna para edificios
(SPRFV, Componentes y Revestimientos), (GCpi)" (Cap. 1, pág. 58).

Se incluye en este bloque (1f) porque el ensamblado final (Ec. 2.4-1)
lo necesita directamente; al igual que Ke (Art. 1.12, incluido en el
Bloque 1d), no tenía un bloque asignado explícitamente en el plan
1a-1f original.

Ver también la corrección de alcance en ``tipos.ClasificacionCerramiento``:
la Tabla 1.11-1 define 4 clasificaciones, no 3.
"""

from __future__ import annotations

from dataclasses import dataclass

from .tipos import ClasificacionCerramiento


@dataclass(frozen=True)
class GCpi:
    """Par de valores (GCpi) a verificar (Nota 3 de la Tabla 1.11-1:
    'se deben considerar dos casos: un valor positivo... y un valor
    negativo... aplicado a todas las superficies internas')."""

    positivo: float
    negativo: float


_TABLA_1_11_1: dict[ClasificacionCerramiento, GCpi] = {
    ClasificacionCerramiento.ABIERTO: GCpi(positivo=0.00, negativo=0.00),
    ClasificacionCerramiento.PARCIALMENTE_ABIERTO: GCpi(positivo=0.18, negativo=-0.18),
    ClasificacionCerramiento.PARCIALMENTE_CERRADO: GCpi(positivo=0.55, negativo=-0.55),
    ClasificacionCerramiento.CERRADO: GCpi(positivo=0.18, negativo=-0.18),
}


def obtener_gcpi(clasificacion: ClasificacionCerramiento) -> GCpi:
    """Coeficiente de presión interna (GCpi) según la clasificación de
    cerramiento.

    Fuente: CIRSOC 102-25, Tabla 1.11-1, transcripta literalmente:
    abiertos -> 0,00; parcialmente abiertos -> ±0,18; parcialmente
    cerrados -> ±0,55; cerrados -> ±0,18.
    """

    return _TABLA_1_11_1[clasificacion]
