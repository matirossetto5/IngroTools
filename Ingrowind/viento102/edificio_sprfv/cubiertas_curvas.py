"""Cubiertas curvas del SPRFV de edificios: cúpulas (Fig. 2.4-2) y abovedadas (Fig. 2.4-3).

Fuente normativa: CIRSOC 102-25, Art. 2.4.1, Figuras 2.4-2 (págs. 106 del PDF, Cap. 2-88) y 2.4-3 (pág. 107,
Cap. 2-89), «Edificios cerrados, parcialmente abiertos, parcialmente cerrados». Ambas figuras valen para todo h.

**Abovedadas (Fig. 2.4-3)**: tablas con valores literales, transcriptas de la página y verificadas contra la
calculadora web «CIRSOC Viento» (coinciden todas las celdas). Cp se multiplica por qh.

**Cúpulas (Fig. 2.4-2)**: es un gráfico de líneas rectas (Cp en función de f/D) para tres puntos del domo:
A (base a barlovento), B (clave) y C (base a sotavento). Los vértices se leyeron midiendo píxeles a 300 dpi,
calibrando los ejes con las líneas de la grilla (residuo < 0,03 en Cp); lectura de gráfico: ±0,03.
Notas de la figura que se implementan:

1. Dos casos de carga. Caso A: Cp se interpola linealmente a lo largo de arcos paralelos al viento entre A y B y
   entre B y C (θ = 0° en la línea de arranque, 90° en la clave). Caso B: Cp es el valor constante de A para
   θ ≤ 25°, e interpola linealmente de 25° a B y de B a C.
2. Los Cp se usan con q(hD + f), la altura de la parte superior del domo.
5. Para hD/D entre las curvas se interpola linealmente.
8. Para f/D < 0,05 se usa la Fig. 2.4-1 (no implementada acá: se rechaza).

Pendiente de revisión técnica: la lectura gráfica de la Fig. 2.4-2 y la altura h adoptada para las abovedadas.
"""

from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------------------------- abovedadas

R_MINIMO_ABOVEDADA = 0.0
R_MAXIMO_ABOVEDADA = 0.5


def _validar_r(r: float) -> None:
    if not (R_MINIMO_ABOVEDADA < r <= R_MAXIMO_ABOVEDADA):
        raise ValueError(
            f"r = flecha/luz = {r:g} fuera de (0, 0,5]: la Fig. 2.4-3 tabula hasta r = 0,5 (Art. 2.4.1)."
        )


@dataclass(frozen=True)
class CpAbovedadaNormal:
    """Viento normal a la cumbrera: zona I (tercio a barlovento), II (central), III (sotavento).

    ``zona1_positivo`` actúa solo sobre la mitad de la zona I más cercana al alero de barlovento (nota 2 y 3)."""

    zona1: float
    zona2: float
    zona3: float
    zona1_positivo: float


def cp_abovedada_normal(r: float) -> CpAbovedadaNormal:
    """Cp (SPRFV) de cubierta abovedada con viento normal a la cumbrera. Fig. 2.4-3, 1.ª tabla.

    Zona I: -1,2 (r < 0,1); -1,65 + 4,5·r (0,1 ≤ r ≤ 0,3); -0,3 (r > 0,3). Zona II: -0,75. Zona III: -0,5.
    Positivo en la mitad de barlovento de la zona I: 0,105 + 1,39·r (nota 2)."""

    _validar_r(r)
    if r < 0.1:
        zona1 = -1.2
    elif r <= 0.3:
        zona1 = -1.65 + 4.5 * r
    else:
        zona1 = -0.3
    return CpAbovedadaNormal(zona1, -0.75, -0.5, 0.105 + 1.39 * r)


@dataclass(frozen=True)
class FranjaParalelaAbovedada:
    nombre: str
    desde_m: float
    hasta_m: float
    cp: float


def cp_abovedada_paralelo(r: float, luz_b: float, longitud: float | None = None) -> list[FranjaParalelaAbovedada]:
    """Cp (SPRFV) con viento paralelo a la cumbrera. Fig. 2.4-3, 2.ª tabla.

    Las zonas 1, 2 y 3 se miden desde el borde de barlovento: 0 a B/10, B/10 a B/2 y más de B/2, con B = luz (la
    dimensión de planta normal al viento). Bandas de r: ≤ 0,1; (0,1; 0,3]; (0,3; 0,5]. Si se da ``longitud``
    (dimensión de planta paralela al viento), las franjas que empiezan más allá no se informan."""

    _validar_r(r)
    if luz_b <= 0:
        raise ValueError("La luz B debe ser positiva.")
    if r <= 0.1:
        cps = (-1.35, -0.8, -0.4)
    elif r <= 0.3:
        cps = (-1.1, -0.8, -0.4)
    else:
        cps = (-1.1, -1.0, -0.5)
    limites = [("1", 0.0, luz_b / 10.0), ("2", luz_b / 10.0, luz_b / 2.0), ("3", luz_b / 2.0, None)]
    fin = longitud if longitud is not None else float("inf")
    franjas = []
    for (nombre, x0, x1), cp in zip(limites, cps):
        if x0 >= fin - 1e-9:
            continue
        franjas.append(FranjaParalelaAbovedada(nombre, x0, min(x1, fin) if x1 is not None else fin, cp))
    return franjas


# ------------------------------------------------------------------------------------------------ cúpulas

F_D_MINIMO_CUPULA = 0.05
F_D_MAXIMO_CUPULA = 0.5

# Vértices (f/D, Cp) de cada curva de la Fig. 2.4-2, de izquierda a derecha.
_A_HD_0 = [(0.05, 0.15), (0.5, 0.8)]
_A_HD_025 = [(0.05, -1.4), (0.5, 0.8)]
_A_HD_1 = [(0.05, -1.4), (0.1, -1.7), (0.325, -1.4), (0.5, 0.8)]
_B_HD_0 = [(0.05, -0.25), (0.5, -1.2)]
_B_HD_05 = [(0.05, -0.5), (0.1, -0.8), (0.25, -1.2), (0.5, -1.5)]
_C_HD_0 = [(0.05, 0.0), (0.5, 0.0)]
_C_HD_05 = [(0.05, -0.5), (0.5, -0.5)]


def _polilinea(vertices: list[tuple[float, float]], x: float) -> float:
    if x <= vertices[0][0]:
        return vertices[0][1]
    for (x0, y0), (x1, y1) in zip(vertices, vertices[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return vertices[-1][1]


def _lineal(t: float, a: float, b: float) -> float:
    return a + (b - a) * t


@dataclass(frozen=True)
class PuntosCupula:
    """Cp en los tres puntos de referencia del domo (Fig. 2.4-2): A (base a barlovento), B (clave), C (base a
    sotavento)."""

    a: float
    b: float
    c: float


def cp_cupula_puntos(f_d: float, hd_d: float) -> PuntosCupula:
    """Cp en A, B y C para una cúpula de flecha/diámetro ``f_d`` y altura de base/diámetro ``hd_d``.

    A interpola entre hD/D = 0, 0,25 y ≥ 1,0; B y C entre hD/D = 0 y ≥ 0,5 (nota 5)."""

    if not (F_D_MINIMO_CUPULA <= f_d <= F_D_MAXIMO_CUPULA):
        raise ValueError(
            f"f/D = {f_d:g} fuera de [0,05; 0,5]: la Fig. 2.4-2 solo vale en ese rango; para f/D < 0,05 se usa "
            "la Fig. 2.4-1 (nota 8)."
        )
    if hd_d < 0:
        raise ValueError("hD/D no puede ser negativa.")
    a0, a25, a1 = (_polilinea(c, f_d) for c in (_A_HD_0, _A_HD_025, _A_HD_1))
    if hd_d <= 0.25:
        a = _lineal(hd_d / 0.25, a0, a25)
    elif hd_d < 1.0:
        a = _lineal((hd_d - 0.25) / 0.75, a25, a1)
    else:
        a = a1
    t = min(hd_d / 0.5, 1.0)
    b = _lineal(t, _polilinea(_B_HD_0, f_d), _polilinea(_B_HD_05, f_d))
    c = _lineal(t, _polilinea(_C_HD_0, f_d), _polilinea(_C_HD_05, f_d))
    return PuntosCupula(a, b, c)


def cp_cupula_en_arco(puntos: PuntosCupula, theta: float, barlovento: bool, caso: str) -> float:
    """Cp sobre un arco paralelo al viento, a un ángulo ``theta`` (0° = arranque, 90° = clave), en la mitad de
    barlovento o de sotavento. ``caso`` es "A" o "B" (nota 1)."""

    if not (0.0 <= theta <= 90.0):
        raise ValueError("theta debe estar entre 0° (arranque) y 90° (clave).")
    if caso not in ("A", "B"):
        raise ValueError("El caso de carga debe ser 'A' o 'B'.")
    if barlovento:
        if caso == "A":
            return _lineal(theta / 90.0, puntos.a, puntos.b)
        if theta <= 25.0:
            return puntos.a
        return _lineal((theta - 25.0) / 65.0, puntos.a, puntos.b)
    return _lineal(theta / 90.0, puntos.c, puntos.b)
