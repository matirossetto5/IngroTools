"""Constantes de CIRSOC 102-2005 para el SPRFV de edificios.

Fuente: Tabla 1 (factor de importancia), Tabla 4 (constantes de exposición), Tabla 6 (Kd), Tabla 7 (GCpi),
Figura 1B (velocidades en ciudades) y Art. 1.4 (carga mínima).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..edificio_sprfv.tipos import CategoriaRiesgo, ClasificacionCerramiento


class ExposicionA05(Enum):
    """Categorías de exposición del Art. 5.6.1 de la edición 2005 (incluye la A, que la 2025 eliminó)."""

    A = "A"
    B = "B"
    C = "C"
    D = "D"


@dataclass(frozen=True)
class ConstantesExposicion05:
    """Fila de la Tabla 4 usada por el SPRFV: α y zg (Kz), c, ℓ, ε y zmin (factor de ráfaga, Art. 5.8.1)."""

    alpha: float
    zg: float
    c: float
    l: float
    epsilon: float
    zmin: float


TABLA_4: dict[ExposicionA05, ConstantesExposicion05] = {
    ExposicionA05.A: ConstantesExposicion05(5.0, 457.0, 0.45, 55.0, 1 / 2.0, 18.3),
    ExposicionA05.B: ConstantesExposicion05(7.0, 366.0, 0.30, 98.0, 1 / 3.0, 9.2),
    ExposicionA05.C: ConstantesExposicion05(9.5, 274.0, 0.20, 152.0, 1 / 5.0, 4.6),
    ExposicionA05.D: ConstantesExposicion05(11.5, 213.0, 0.15, 198.0, 1 / 8.0, 2.1),
}
"""Tabla 4 «Constantes de exposición del terreno» (columnas α, zg, c, ℓ, ε̄ y zmin)."""

KZ_MAXIMO_2005: float = 2.01
"""Coeficiente de la Tabla 5, Nota 2: Kz = 2,01 (z/zg)^(2/α). La edición 2025 lo recalibró a 2,41."""

KD_EDIFICIOS_2005: float = 0.85
"""Tabla 6: factor de direccionalidad de edificios (SPRFV y C&R). Solo vale con las combinaciones del Apéndice B."""

FACTOR_IMPORTANCIA_2005: dict[CategoriaRiesgo, float] = {
    CategoriaRiesgo.I: 0.87,
    CategoriaRiesgo.II: 1.00,
    CategoriaRiesgo.III: 1.15,
    CategoriaRiesgo.IV: 1.15,
}
"""Tabla 1: factor de importancia I (categorías de la Tabla A-1 del Apéndice A)."""

GCPI_2005: dict[ClasificacionCerramiento, tuple[float, float]] = {
    ClasificacionCerramiento.ABIERTO: (0.0, 0.0),
    ClasificacionCerramiento.PARCIALMENTE_CERRADO: (0.55, -0.55),
    ClasificacionCerramiento.CERRADO: (0.18, -0.18),
}
"""Tabla 7: (GCpi positivo, GCpi negativo). La edición 2005 NO tiene la clasificación «parcialmente abierto»
(la agrega la 2025); ``gcpi_2005`` la trata como parcialmente cerrado."""

PRESION_MINIMA_KN_M2: float = 0.50
"""Art. 1.4.1 y 1.4.2: presión mínima de 0,50 kN/m² (la 2025 usa valores distintos para pared y cubierta)."""

VELOCIDADES_CIUDADES_2005: dict[str, float] = {
    "Bahía Blanca": 55.0, "Bariloche": 46.0, "Buenos Aires": 45.0, "Catamarca": 43.0,
    "Comodoro Rivadavia": 67.5, "Córdoba": 45.0, "Corrientes": 46.0, "Formosa": 45.0, "La Plata": 46.0,
    "La Rioja": 44.0, "Mar del Plata": 51.0, "Mendoza": 39.0, "Neuquén": 48.0, "Paraná": 52.0,
    "Posadas": 45.0, "Rawson": 60.0, "Resistencia": 45.0, "Río Gallegos": 60.0, "Rosario": 50.0,
    "Salta": 35.0, "Santa Fe": 51.0, "San Juan": 40.0, "San Luis": 45.0,
    "San Miguel de Tucumán": 40.0, "San Salvador de Jujuy": 34.0, "Santa Rosa": 50.0,
    "Santiago del Estero": 43.0, "Ushuaia": 60.0, "Viedma": 60.0,
}
"""Figura 1B: velocidad básica V (ráfaga de 3 s, 10 m, exposición C, probabilidad anual 0,02)."""


def gcpi_2005(clasificacion: ClasificacionCerramiento) -> tuple[float, float]:
    """(GCpi+, GCpi−) de la Tabla 7; «parcialmente abierto» (solo 2025) se trata como parcialmente cerrado."""

    if clasificacion == ClasificacionCerramiento.PARCIALMENTE_ABIERTO:
        clasificacion = ClasificacionCerramiento.PARCIALMENTE_CERRADO
    return GCPI_2005[clasificacion]
