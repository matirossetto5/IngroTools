"""Cf de carteles llenos y paredes libres llenas — CIRSOC 102-2005, Tabla 11 (Cap. 5, Art. 5.13).

Valores leídos de la Tabla 11 del PDF (Tablas-58), interpolación lineal y sin extrapolar (se mantiene el valor de los extremos)."""

from __future__ import annotations

# (relación, Cf) — «A nivel del terreno»: ν = altura / ancho
TABLA_11_A_NIVEL = ((3.0, 1.2), (5.0, 1.3), (8.0, 1.4), (10.0, 1.5), (20.0, 1.75), (30.0, 1.85), (40.0, 2.0))
# «Sobre el nivel del terreno»: M/N = mayor dimensión / menor dimensión
TABLA_11_SOBRE_NIVEL = ((6.0, 1.2), (10.0, 1.3), (16.0, 1.4), (20.0, 1.5), (40.0, 1.75), (60.0, 1.85), (80.0, 2.0))

FACTOR_ALTURA_A_NIVEL = 0.25          # Nota 3: separación al terreno < 0,25·(dimensión vertical) → «a nivel del terreno»
POROSIDAD_MINIMA_SOLIDEZ = 0.70       # Nota 2: aberturas < 30 % del área total → cartel lleno
EXCENTRICIDAD_RELATIVA = 0.2          # Nota 4, caso II: e = 0,2 · ancho promedio


def _interpolar(tabla, x: float) -> float:
    if x <= tabla[0][0]:
        return tabla[0][1]
    for (x0, y0), (x1, y1) in zip(tabla, tabla[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tabla[-1][1]


def esta_a_nivel_del_terreno(h: float, s: float) -> bool:
    """Nota 3: distancia del terreno al borde inferior (h − s) menor que 0,25·s."""
    return (h - s) < FACTOR_ALTURA_A_NIVEL * s


def cf_cartel_2005(B: float, s: float, h: float) -> tuple[float, str, float]:
    """(Cf, condición, relación usada). ``h`` es la altura del borde superior sobre el terreno."""
    if min(B, s) <= 0:
        raise ValueError("B y s deben ser positivos")
    if esta_a_nivel_del_terreno(h, s):
        nu = s / B
        return _interpolar(TABLA_11_A_NIVEL, nu), "a nivel del terreno (ν = s/B)", nu
    mn = max(B, s) / min(B, s)
    return _interpolar(TABLA_11_SOBRE_NIVEL, mn), "sobre el nivel del terreno (M/N)", mn


# --- Tabla 12: carteles abiertos y estructuras reticuladas ----------------------------------------------------------
LIMITE_D_RAIZ_QZ = 5.3          # D·√qz, con D en m y qz en N/m²
# (ε máximo de la fila, planas, circulares D√qz ≤ 5,3, circulares D√qz > 5,3)
TABLA_12 = ((0.1, 2.0, 1.2, 0.8), (0.3, 1.8, 1.3, 0.9), (0.7, 1.6, 1.5, 1.1))
EPSILON_MAXIMO_TABLA_12 = 0.7


def cf_abierto_2005(epsilon: float, circulares: bool = False, d_raiz_qz: float = 0.0) -> float:
    """Cf de la Tabla 12 por filas de ε (< 0,1; 0,1 a 0,29; 0,3 a 0,7), sin interpolar."""
    if not (0.0 < epsilon <= EPSILON_MAXIMO_TABLA_12):
        raise ValueError("ε debe estar entre 0 y 0,70 (Tabla 12).")
    for limite, planas, circ_bajo, circ_alto in TABLA_12:
        if epsilon < limite or (limite == 0.7 and epsilon <= limite):
            if not circulares:
                return planas
            return circ_bajo if d_raiz_qz <= LIMITE_D_RAIZ_QZ else circ_alto
    raise ValueError("ε fuera de la Tabla 12.")


# --- Tabla 13: torres reticuladas -----------------------------------------------------------------------------------
def cf_torre_2005(epsilon: float, seccion: str, diagonal: bool = False, circulares: bool = False) -> float:
    """Cf de la Tabla 13 (cuadrada o triangular) con los factores de las Notas 3 (elementos circulares) y 4 (viento en la
    diagonal de una torre cuadrada)."""
    if not (0.0 < epsilon <= 1.0):
        raise ValueError("ε debe estar entre 0 y 1.")
    if seccion == "cuadrada":
        cf = 4.0 * epsilon ** 2 - 5.9 * epsilon + 4.0
    elif seccion == "triangular":
        cf = 3.4 * epsilon ** 2 - 4.7 * epsilon + 3.4
        if diagonal:
            raise ValueError("El factor de diagonal (Nota 4) es solo para torres cuadradas.")
    else:
        raise ValueError(f"Sección de torre inválida: {seccion!r}")
    if diagonal:
        cf *= min(1.0 + 0.75 * epsilon, 1.2)
    if circulares:
        cf *= min(0.51 * epsilon ** 2 + 0.57, 1.0)
    return cf
