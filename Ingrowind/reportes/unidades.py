"""Unidad de presión con la que se rotulan los gráficos (3D, esquemas en planta, tarjetas).

El cálculo trabaja siempre en N/m² (Pa); acá solo se convierte para mostrar. tn y kg son fuerza
(tonelada-fuerza y kilogramo-fuerza, 1 kgf = 9,80665 N). La memoria de cálculo normativa sigue en kN/m².
"""

from __future__ import annotations

G = 9.80665
# nombre -> (factor desde N/m², decimales extra respecto de los que se pedirían en kN/m²)
UNIDADES = {
    "kN/m²": (1e-3, 0),
    "tn/m²": (1.0 / (1000.0 * G), 1),
    "kg/m²": (1.0 / G, -2),
}
_actual = "kN/m²"


def poner(nombre: str) -> None:
    global _actual
    if nombre not in UNIDADES:
        raise ValueError(f"Unidad de presión desconocida: {nombre!r}")
    _actual = nombre


def actual() -> str:
    return _actual


def valor(p_pa: float) -> float:
    """Presión en la unidad elegida."""
    return p_pa * UNIDADES[_actual][0]


def fmt(p_pa: float, dec: int = 2, signo: bool = True) -> str:
    """Texto de la presión; ``dec`` son los decimales que llevaría en kN/m² (se ajustan a la unidad)."""
    d = max(0, dec + UNIDADES[_actual][1])
    return f"{valor(p_pa):{'+' if signo else ''}.{d}f}"


def fmt_valor(v: float, dec: int = 2, signo: bool = False) -> str:
    """Texto de un valor que ya está en la unidad elegida (p. ej. las marcas de la barra de colores)."""
    d = max(0, dec + UNIDADES[_actual][1])
    return f"{v:{'+' if signo else ''}.{d}f}"


def fmt_unidad(valor: float, unidad: str, signo: bool = True) -> str:
    """Valor con su unidad de origen; las presiones en N/m² se llevan a la unidad elegida, el resto queda igual."""
    if unidad == "N/m²":
        return f"{fmt(valor, 3, signo)} {_actual}"
    return f"{valor:{'+' if signo else ''}.0f} {unidad}"


def rotular(texto: str) -> str:
    """Reemplaza la unidad «[N/m²]» de un encabezado por la elegida."""
    return texto.replace("[N/m²]", f"[{_actual}]")
