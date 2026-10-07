"""Carga de viento sobre estructuras FV, con la metodología general de
CIRSOC 102 / ASCE 7 (presión de velocidad por exposición y altura, más
coeficiente de presión sobre el arreglo).

Esto es una estimación preliminar de diseño para dimensionar anclajes y
comparar contra la capacidad admisible del fabricante de estructura
(Etapa 2). El cálculo estructural definitivo, con las zonas y coeficientes
exactos de la norma aplicable en cada país, debe validarlo un ingeniero
estructural matriculado — el detalle normativo por país se agrega en la
Etapa 8."""

from __future__ import annotations

import warnings

import numpy as np

DEFAULT_GUST_FACTOR = 0.85
VELOCITY_PRESSURE_CONSTANT = 0.613  # SI: qz [Pa] = 0.613 * Kz * Kzt * Kd * I * V[m/s]^2


def kmh_to_ms(speed_kmh: float) -> float:
    """km/h -> m/s. Este módulo trabaja en m/s (`basic_wind_speed_ms`),
    mientras que el catálogo de estructuras (`MountingStructure.max_wind_speed_kmh`)
    y `structural_check.py` trabajan en km/h — usar SIEMPRE esta conversión
    explícita al cruzar de un sistema a otro, nunca comparar los valores
    crudos (error de ×3.6 si se olvida)."""
    return speed_kmh / 3.6


def ms_to_kmh(speed_ms: float) -> float:
    """m/s -> km/h. Ver `kmh_to_ms`."""
    return speed_ms * 3.6

# Alturas de referencia [m] y coeficiente de exposición Kz por categoría de
# terreno (B: urbano/suburbano: C: abierto/rural; D: costero/planicie
# extendida), valores de referencia típicos de tablas ASCE7/CIRSOC 102.
_EXPOSURE_HEIGHTS_M = [4.6, 6.1, 7.6, 9.1, 12.2, 15.2, 18.0, 21.3, 24.4, 27.4, 30.5]
_EXPOSURE_KZ = {
    "B": [0.57, 0.62, 0.66, 0.70, 0.76, 0.81, 0.85, 0.89, 0.93, 0.96, 0.99],
    "C": [0.85, 0.90, 0.94, 0.98, 1.04, 1.09, 1.13, 1.17, 1.21, 1.24, 1.26],
    "D": [1.03, 1.08, 1.12, 1.16, 1.22, 1.27, 1.31, 1.34, 1.38, 1.40, 1.43],
}


def velocity_pressure_exposure_coefficient(height_m: float, exposure_category: str = "C") -> float:
    """Coeficiente Kz interpolado de la tabla de referencia para la altura
    y categoría de exposición dadas (`B`, `C` o `D`). Fuera del rango de la
    tabla se mantiene el valor del extremo más cercano."""
    if exposure_category not in _EXPOSURE_KZ:
        raise ValueError(f"exposure_category debe ser una de {sorted(_EXPOSURE_KZ)}")
    if height_m <= 0:
        raise ValueError("height_m debe ser positivo")
    return float(np.interp(height_m, _EXPOSURE_HEIGHTS_M, _EXPOSURE_KZ[exposure_category]))


def compute_velocity_pressure_pa(
    basic_wind_speed_ms: float,
    height_m: float,
    exposure_category: str = "C",
    topographic_factor: float = 1.0,
    directionality_factor: float = 0.85,
    importance_factor: float = 1.0,
) -> float:
    """Presión de velocidad qz [Pa] a la altura dada."""
    if basic_wind_speed_ms <= 0:
        raise ValueError("basic_wind_speed_ms debe ser positivo")
    kz = velocity_pressure_exposure_coefficient(height_m, exposure_category)
    return (
        VELOCITY_PRESSURE_CONSTANT
        * kz
        * topographic_factor
        * directionality_factor
        * importance_factor
        * basic_wind_speed_ms**2
    )


def compute_solar_array_pressure_coefficient(tilt_deg: float, is_edge_zone: bool = False) -> float:
    """OBSOLETA — usar `engine.structural.wind_cirsoc102`.

    Coeficiente de presión (Cp) simplificado para un arreglo FV inclinado,
    negativo (succión), con magnitud creciente con la inclinación y mayor en
    zonas de borde: la tendencia general de ASCE 7 cap. 29, sin reproducir sus
    zonas exactas. Comparado contra CIRSOC 102-25 resulta NO CONSERVADOR:
    subestima hasta ~35 % en esquinas de techo y entre 2 y 5 veces en paneles
    sobre terreno."""
    warnings.warn(
        "compute_solar_array_pressure_coefficient es obsoleta y no conservadora; "
        "usar engine.structural.wind_cirsoc102 (CIRSOC 102-25).",
        DeprecationWarning, stacklevel=2)
    if not 0 <= tilt_deg <= 90:
        raise ValueError("tilt_deg debe estar en el rango [0, 90]")
    base_cp = -0.9 - 0.015 * tilt_deg
    return base_cp * 1.5 if is_edge_zone else base_cp


def compute_design_wind_pressure_pa(
    velocity_pressure_pa: float,
    pressure_coefficient: float,
    gust_factor: float = DEFAULT_GUST_FACTOR,
) -> float:
    """Presión de diseño [Pa] sobre el arreglo: p = qz * G * Cp."""
    return velocity_pressure_pa * gust_factor * pressure_coefficient


def compute_wind_force_n(design_pressure_pa: float, tributary_area_m2: float) -> float:
    """Fuerza de viento [N] (valor absoluto) sobre el área tributaria dada."""
    if tributary_area_m2 <= 0:
        raise ValueError("tributary_area_m2 debe ser positivo")
    return abs(design_pressure_pa) * tributary_area_m2
