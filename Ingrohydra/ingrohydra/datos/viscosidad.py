"""
Viscosidades cinematicas [m2/s] y densidades [kg/m3] de fluidos comunes, a ~20 C.

Fuente: hoja "Datos" de la planilla de origen.
"""

# fluido -> viscosidad cinematica nu [m2/s]
VISCOSIDAD_CINEMATICA = {
    "Agua": 1.007e-6,
    "Gasolina": 0.648e-6,
    "Aceite lubricante": 122e-6,
    "Glicerina": 663e-6,
    "Alcohol etílico": 1.54e-6,
}

# fluido -> densidad [kg/m3]: pasa la perdida de carga [m de columna de fluido] a presion [kPa].
# Valores de tabla habituales a 20 C (White, "Mecanica de fluidos", apendice A).
DENSIDAD = {
    "Agua": 998.0,
    "Gasolina": 680.0,
    "Aceite lubricante": 890.0,
    "Glicerina": 1260.0,
    "Alcohol etílico": 789.0,
}


def viscosidad(fluido: str) -> float:
    """Viscosidad cinematica [m2/s] del fluido indicado."""
    return VISCOSIDAD_CINEMATICA[fluido]


def densidad(fluido: str) -> float:
    """Densidad [kg/m3] del fluido indicado."""
    return DENSIDAD[fluido]
