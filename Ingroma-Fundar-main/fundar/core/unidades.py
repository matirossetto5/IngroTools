"""
Sistema de unidades: canónico interno + conversión en la frontera.

El motor trabaja SIEMPRE en unidades canónicas internas:
    fuerza  -> kN
    longitud-> m
    tensión -> MPa (= N/mm² = 1000 kPa)
    momento -> kN·m

El usuario puede ingresar y leer resultados en otras unidades (kg/cm², t/m²,
cm, tonf, etc.). Esta capa convierte hacia/desde el canónico. Mezclar unidades
DENTRO del cálculo está prohibido; la conversión ocurre solo en los bordes.

Uso:
    >>> a_canonico(150, "kg/cm2", "tension")   # -> MPa
    >>> desde_canonico(0.25, "kg/cm2", "tension")  # MPa -> kg/cm2

Convención de gravedad: g = 9.80665 m/s²  ->  1 kgf = 9.80665e-3 kN.
"""

from __future__ import annotations

G = 9.80665  # m/s²

# Factor multiplicativo: (valor en 'unidad') * factor = (valor en canónico)
_FACTORES: dict[str, dict[str, float]] = {
    "fuerza": {          # canónico: kN
        "kN": 1.0,
        "N": 1e-3,
        "kgf": G * 1e-3,          # 1 kgf = 9.80665 N = 9.80665e-3 kN
        "kg": G * 1e-3,           # alias coloquial de kgf
        "tonf": G,                # 1 tonf (métrica) = 9.80665 kN
        "t": G,                   # alias
    },
    "longitud": {        # canónico: m
        "m": 1.0,
        "cm": 1e-2,
        "mm": 1e-3,
    },
    "tension": {         # canónico: MPa  (resistencias de material: f'c, fy)
        "MPa": 1.0,
        "kPa": 1e-3,
        "Pa": 1e-6,
        "kg/cm2": G * 1e-2,       # 1 kgf/cm² = 0.0980665 MPa
        "kgf/cm2": G * 1e-2,
        "t/m2": G * 1e-3,         # 1 tonf/m² = 9.80665 kPa = 9.80665e-3 MPa
        "tonf/m2": G * 1e-3,
        "kN/m2": 1e-3,            # = kPa
    },
    "presion": {         # canónico: kPa  (presiones de suelo/contacto: q_adm, σ, c)
        "kPa": 1.0,
        "MPa": 1e3,
        "Pa": 1e-3,
        "kN/m2": 1.0,             # = kPa (coherente con kN, m)
        "kg/cm2": G * 10.0,       # 1 kgf/cm² = 98.0665 kPa
        "kgf/cm2": G * 10.0,
        "t/m2": G,                # 1 tonf/m² = 9.80665 kPa
        "tonf/m2": G,
    },
    "momento": {         # canónico: kN·m
        "kN.m": 1.0,
        "kNm": 1.0,
        "N.m": 1e-3,
        "kgf.m": G * 1e-3,
        "kg.m": G * 1e-3,
        "tonf.m": G,
        "t.m": G,
    },
    "peso_especifico": {  # canónico: kN/m³
        "kN/m3": 1.0,
        "tonf/m3": G,
        "t/m3": G,
        "kgf/m3": G * 1e-3,
        "kg/m3": G * 1e-3,
    },
}


def _factor(unidad: str, magnitud: str) -> float:
    try:
        return _FACTORES[magnitud][unidad]
    except KeyError as exc:
        validas = sorted(_FACTORES.get(magnitud, {}))
        raise KeyError(
            f"Unidad {unidad!r} no reconocida para magnitud {magnitud!r}. "
            f"Válidas: {validas}"
        ) from exc


def a_canonico(valor: float, unidad: str, magnitud: str) -> float:
    """Convierte 'valor' expresado en 'unidad' al sistema canónico interno."""
    return valor * _factor(unidad, magnitud)


def desde_canonico(valor: float, unidad: str, magnitud: str) -> float:
    """Convierte 'valor' canónico interno a la 'unidad' de presentación."""
    return valor / _factor(unidad, magnitud)
