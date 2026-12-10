"""(GCp) de componentes y revestimientos, CIRSOC 102-2005. Curvas leídas de las figuras del PDF 2005 (ampliadas y
contrastadas contra los valores impresos al borde de cada gráfico). Cada curva es lineal en log(área efectiva) entre sus
vértices y constante fuera de ellos (``gcp_multitramo_log``).

- Figura 5A (paredes, h ≤ 20 m): p. Figuras-34.
- Figura 5B (cubiertas a dos y cuatro aguas, h ≤ 20 m; cubierta y alero): págs. Figuras-35 a -37.
- Figura 8 (paredes y cubiertas, h > 20 m, cubiertas θ ≤ 10°): p. Figuras-43.
"""

from __future__ import annotations

from ..edificio_cr.coeficientes_presion_cr import CasosCpCR, ZonaCubierta, ZonaPared, gcp_multitramo_log

Curva = list[tuple[float, float]]

# --- Figura 5A: paredes --------------------------------------------------------------------------------------------
_PARED_POSITIVO: Curva = [(1.0, 1.0), (50.0, 0.7)]
_PARED_NEGATIVO: dict[ZonaPared, Curva] = {
    ZonaPared.ZONA_4: [(1.0, -1.1), (50.0, -0.8)],
    ZonaPared.ZONA_5: [(1.0, -1.4), (50.0, -0.8)],
}
REDUCCION_PARED_THETA_BAJO = 0.9   # Nota 5: −10 % cuando θ ≤ 10°
THETA_REDUCCION_PARED = 10.0

# --- Figura 5B: cubiertas ------------------------------------------------------------------------------------------
# rango de θ → (positivo común a 1, 2 y 3, negativo por zona)
_CUBIERTA: dict[str, tuple[Curva, dict[ZonaCubierta, Curva]]] = {
    "0-10": ([(1.0, 0.3), (10.0, 0.2)], {
        ZonaCubierta.ZONA_1: [(1.0, -1.0), (10.0, -0.9)],
        ZonaCubierta.ZONA_2: [(1.0, -1.8), (10.0, -1.1)],
        ZonaCubierta.ZONA_3: [(1.0, -2.8), (10.0, -1.1)]}),
    "10-30": ([(1.0, 0.5), (10.0, 0.3)], {
        ZonaCubierta.ZONA_1: [(1.0, -0.9), (10.0, -0.8)],
        ZonaCubierta.ZONA_2: [(1.0, -2.1), (10.0, -1.4)],
        ZonaCubierta.ZONA_3: [(1.0, -2.1), (10.0, -1.4)]}),
    "30-45": ([(1.0, 0.9), (10.0, 0.8)], {
        ZonaCubierta.ZONA_1: [(1.0, -1.0), (10.0, -0.8)],
        ZonaCubierta.ZONA_2: [(1.0, -1.2), (10.0, -1.0)],
        ZonaCubierta.ZONA_3: [(1.0, -1.2), (10.0, -1.0)]}),
}
# alero (incluye superficie superior e inferior, Nota 5/6): sin caso positivo
_ALERO: dict[str, dict[ZonaCubierta, Curva]] = {
    "0-10": {
        ZonaCubierta.ZONA_1: [(1.0, -1.7), (10.0, -1.6), (50.0, -1.1)],
        ZonaCubierta.ZONA_2: [(1.0, -1.7), (10.0, -1.6), (50.0, -1.1)],
        ZonaCubierta.ZONA_3: [(1.0, -2.8), (10.0, -0.8)]},
    "10-30": {
        ZonaCubierta.ZONA_2: [(1.0, -2.2), (10.0, -2.2)],
        ZonaCubierta.ZONA_3: [(1.0, -3.7), (10.0, -2.5)]},
    "30-45": {
        ZonaCubierta.ZONA_2: [(1.0, -2.0), (10.0, -1.8)],
        ZonaCubierta.ZONA_3: [(1.0, -2.0), (10.0, -1.8)]},
}

# --- Figura 8: h > 20 m --------------------------------------------------------------------------------------------
_H20_PARED_NEGATIVO: dict[ZonaPared, Curva] = {
    ZonaPared.ZONA_4: [(2.0, -0.9), (50.0, -0.7)],
    ZonaPared.ZONA_5: [(2.0, -1.8), (50.0, -1.0)],
}
_H20_PARED_POSITIVO: Curva = [(2.0, 0.9), (50.0, 0.6)]
_H20_CUBIERTA_NEGATIVO: dict[ZonaCubierta, Curva] = {
    ZonaCubierta.ZONA_1: [(1.0, -1.4), (50.0, -0.9)],
    ZonaCubierta.ZONA_2: [(1.0, -2.3), (50.0, -1.6)],
    ZonaCubierta.ZONA_3: [(1.0, -3.2), (50.0, -2.3)],
}

THETA_MAXIMO_2005 = 45.0
THETA_BAJA = 10.0


def rango_theta(theta: float) -> str:
    """Rango de la Figura 5B que corresponde a θ: «0-10», «10-30» o «30-45» (límite superior incluido)."""
    if theta < 0 or theta > THETA_MAXIMO_2005:
        raise ValueError(f"θ = {theta:g}° fuera del rango de la Figura 5B (0° a 45°).")
    return "0-10" if theta <= 10 else "10-30" if theta <= 30 else "30-45"


def figura_cubierta(theta: float, alero: bool = False) -> str:
    rango = rango_theta(theta)
    texto = {"0-10": "θ ≤ 10°", "10-30": "10° < θ ≤ 30°", "30-45": "30° < θ ≤ 45°"}[rango]
    return f"Fig. 5B ({texto}{', alero' if alero else ''})"


def gcp_pared_2005(zona: ZonaPared, area_m2: float, theta: float) -> CasosCpCR:
    """Fig. 5A. Nota 5: con θ ≤ 10° los valores se reducen un 10 %."""
    pos = gcp_multitramo_log(area_m2, _PARED_POSITIVO)
    neg = gcp_multitramo_log(area_m2, _PARED_NEGATIVO[zona])
    if theta <= THETA_REDUCCION_PARED:
        pos, neg = pos * REDUCCION_PARED_THETA_BAJO, neg * REDUCCION_PARED_THETA_BAJO
    return CasosCpCR(positivo=pos, negativo=neg)


def gcp_cubierta_2005(theta: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """Fig. 5B, cubierta a dos o cuatro aguas (zonas 1, 2 y 3)."""
    if zona == ZonaCubierta.ZONA_1_PRIMA:
        raise ValueError("La zona 1' no existe en la edición 2005 (la agrega la 2025).")
    positivo, negativos = _CUBIERTA[rango_theta(theta)]
    return CasosCpCR(positivo=gcp_multitramo_log(area_m2, positivo), negativo=gcp_multitramo_log(area_m2, negativos[zona]))


def gcp_alero_2005(theta: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """Fig. 5B, alero (incluye superficie superior e inferior). Solo succión; con 10° < θ la zona 1 no toca el alero."""
    curvas = _ALERO[rango_theta(theta)]
    if zona not in curvas:
        raise ValueError(f"La zona {zona.value} no tiene valores de alero para θ = {theta:g}° (Fig. 5B).")
    return CasosCpCR(positivo=0.0, negativo=gcp_multitramo_log(area_m2, curvas[zona]))


def zonas_alero(theta: float) -> list[ZonaCubierta]:
    return list(_ALERO[rango_theta(theta)])


def gcp_pared_h20_2005(zona: ZonaPared, area_m2: float) -> CasosCpCR:
    """Fig. 8, paredes (h > 20 m). Positivo con qz; negativo con qh (Nota 4)."""
    return CasosCpCR(positivo=gcp_multitramo_log(area_m2, _H20_PARED_POSITIVO),
                     negativo=gcp_multitramo_log(area_m2, _H20_PARED_NEGATIVO[zona]))


def gcp_cubierta_h20_2005(zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """Fig. 8, cubiertas con θ ≤ 10° (h > 20 m). Sin curva positiva."""
    if zona not in _H20_CUBIERTA_NEGATIVO:
        raise ValueError("La Fig. 8 solo define las zonas 1, 2 y 3 de cubierta.")
    return CasosCpCR(positivo=0.0, negativo=gcp_multitramo_log(area_m2, _H20_CUBIERTA_NEGATIVO[zona]))


def zona_con_parapeto_2005(zona: ZonaCubierta, altura_parapeto_m: float, theta: float) -> ZonaCubierta:
    """Fig. 5B (Nota 5) y Fig. 8 (Nota 7): con parapeto de 1 m o más y θ ≤ 10°, la zona 3 se trata como zona 2."""
    if zona == ZonaCubierta.ZONA_3 and theta <= THETA_BAJA and altura_parapeto_m >= 1.0:
        return ZonaCubierta.ZONA_2
    return zona


def distancia_a_2005(menor_dimension: float, h: float, parte: int = 1) -> float:
    """Distancia de borde ``a`` (m). Fig. 5A/5B, Nota: 10 % de la menor dimensión horizontal o 0,4h, la menor, pero no menos
    que el 4 % de la menor dimensión ni 1 m. Fig. 8 (h > 20 m): 10 % de la menor dimensión, no menos que 1 m."""
    if menor_dimension <= 0 or h <= 0:
        raise ValueError("La dimensión y h deben ser positivas.")
    if parte == 2:
        return max(0.10 * menor_dimension, 1.0)
    return max(min(0.10 * menor_dimension, 0.4 * h), 0.04 * menor_dimension, 1.0)


PRESION_MINIMA_CR_2005_N_M2 = 500.0
"""Art. 1.4.2: presión neta mínima de 0,50 kN/m² en cualquier dirección normal a la superficie (la 2025: 0,80)."""


def aplicar_presion_minima_2005(p: float) -> float:
    """Piso del Art. 1.4.2 con el signo de ``p`` (si p = 0, positivo)."""
    if abs(p) >= PRESION_MINIMA_CR_2005_N_M2:
        return p
    return PRESION_MINIMA_CR_2005_N_M2 if p == 0 else (PRESION_MINIMA_CR_2005_N_M2 if p > 0 else -PRESION_MINIMA_CR_2005_N_M2)
