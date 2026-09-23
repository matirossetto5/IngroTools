"""
Viscosidades cinematicas de fluidos comunes [m2/s].

Fuente: hoja "Datos" de la planilla de origen. Para convertir a sistema
ingles (ft2/s) dividir el valor entre 0.0929.
"""

# fluido -> viscosidad cinematica nu [m2/s]
VISCOSIDAD_CINEMATICA = {
    "Agua": 1.007e-6,
    "Gasolina": 0.648e-6,
    "Aceite lubricante": 122e-6,
    "Glicerina": 663e-6,
    "Alcohol etilico": 1.54e-6,
}

_FACTOR_A_FT2S = 0.0929


def viscosidad(fluido: str) -> float:
    """Viscosidad cinematica [m2/s] del fluido indicado."""
    return VISCOSIDAD_CINEMATICA[fluido]


def a_sistema_ingles(nu_m2s: float) -> float:
    """Convierte viscosidad de m2/s a ft2/s."""
    return nu_m2s / _FACTOR_A_FT2S
