"""
Coeficientes de rugosidad de Manning (n) segun el material de la superficie.

Fuente: tablas de hidraulica de canales (hoja "Datos" de la planilla de
origen). Valores tipicos; ante rangos se adopta el valor medio o el mas usual.

Nota: si el radio hidraulico supera los 3 m, se recomienda aumentar el
coeficiente entre un 10% y un 15%.
"""

# material -> coeficiente n de Manning
COEFICIENTES = {
    "Concreto terminado": 0.012,
    "Concreto no terminado": 0.014,
    "Madera cepillada": 0.012,
    "Madera no cepillada": 0.013,
    "Tubo de drenaje": 0.013,
    "Ladrillo": 0.016,
    "Hierro colado o forjado": 0.015,
    "Tubo de concreto": 0.015,
    "Acero remachado": 0.017,
    "Tierra comun": 0.022,
    "Canalones de metal corrugado": 0.025,
    "Metal galvanizado": 0.016,
    "Tierra con piedra y yerbas": 0.035,
    "Arroyos de montana": 0.05,
    # Valores habituales para conductos plasticos lisos (no estaban en la
    # planilla, pero son los usados en los ejemplos de conductales):
    "PVC / PEAD (liso)": 0.009,
}

# Aumento recomendado del coeficiente cuando R > 3 m.
UMBRAL_RADIO_HIDRAULICO = 3.0
AUMENTO_MIN, AUMENTO_MAX = 0.10, 0.15


def coeficiente(material: str) -> float:
    """Devuelve n para un material dado (lanza KeyError si no existe)."""
    return COEFICIENTES[material]


def materiales() -> list[str]:
    """Lista ordenada de materiales disponibles."""
    return list(COEFICIENTES)
