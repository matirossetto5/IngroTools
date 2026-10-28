"""
Rugosidad absoluta (altura de grano) de materiales de tuberia [mm].

Fuente: hoja "Datos" de la planilla de origen. Se usa como rugosidad
relativa e/D en el calculo de perdidas de carga por friccion (Darcy-Weisbach,
diagrama de Moody); se reserva para el modulo de conducciones a presion.

Cuando la fuente indica un rango se guarda como tupla (min, max).
"""

from __future__ import annotations

# material -> rugosidad absoluta e [mm]  (float o (min, max))
RUGOSIDAD_ABSOLUTA = {
    "Acero remachado": 3.0,
    "Concreto": (0.3, 3.0),
    "Madera": 0.3,
    "Hierro galvanizado": 0.15,
    "Hierro colado": 0.26,
    "Hierro forjado": 0.046,
    "Tuberia estirada": 0.0015,
    # La planilla de origen (hoja "Datos") trae 1e-6 para el PVC, que no puede estar en mm
    # (equivale a 0,001 mm solo si fuera 1e-6 m): se adopta el valor habitual de tubo liso
    # (0,0015 mm, igual que la tuberia estirada). Hidraulicamente liso en ambos casos.
    "PVC": 0.0015,
}


def rugosidad(material: str) -> float | tuple[float, float]:
    """Rugosidad absoluta [mm] del material (float o rango)."""
    return RUGOSIDAD_ABSOLUTA[material]
