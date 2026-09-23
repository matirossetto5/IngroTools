"""Coeficientes de presión neta, CN, del SPRFV de cubierta aislada
(edificios abiertos).

Fuente normativa: CIRSOC 102-25, Cap. 2, Art. 2.4.3 "Edificios
abiertos o cubiertas aisladas, de vertiente única o a dos aguas con
diedro positivo o negativo", Ec. (2.4-3): p = qh*G*CN. Válido para
0,25 <= h/L <= 1,0 y theta <= 45°. Figuras verificadas renderizando
las págs. Cap.2-90 a 93 del PDF (250 dpi): las 4 traen tabla explícita
completa.

Distinto del C&R de cubierta aislada ya implementado (Bloque CA-1,
Art. 5.5, Figs. 5.5-1/2/3): acá hay 4 figuras, no 3, porque el SPRFV
necesita además el caso de viento PARALELO a la cumbrera/generatriz
(Fig. 2.4-7, común a las 3 formas), y las figuras de viento normal
(2.4-4/5/6) dan CN separado para las mitades de barlovento (CNW) y
sotavento (CNL) de la cubierta -- no por zona 1/2/3 como el C&R.

Regla de interpolación en theta (Nota 3 de las 3 primeras figuras),
DISTINTA de la del Bloque CA-1 (que interpolaba en todo el rango
0-45°): "para valores de theta entre 7,5° y 45°, se permite
interpolación lineal. Para valores de theta menores a 7,5°, use
coeficientes de carga para 0°" -- es decir, plateau (constante) por
debajo de 7,5°, NO una interpolación entre 0° y 7,5°.

Las Figs. 2.4-5 (dos aguas) y 2.4-6 (diedro negativo) no tienen fila
propia de 0° (empiezan en 7,5°): su propia Nota 3 remite, para
theta<7,5°, a los coeficientes de la Fig. 2.4-4 (vertiente única) a
0°. Se verificó que esa fila de 0° de la Fig. 2.4-4 es idéntica para
gamma=0° y gamma=180° (el plano horizontal es simétrico), por lo que
no hay ambigüedad de qué columna de gamma usar en la delegación.

Fuera de alcance de este bloque (documentado, no implementado): Art.
2.4.3.1 (carga horizontal adicional de cenefas/parapetos y fuerza de
fricción para cubiertas aisladas con theta<=5°, Tabla 2.4-1) -- la
parte de parapetos reusaría ``edificio_sprfv.parapetos_voladizos``
(Art. 2.4.5) con qp=qh, ya implementado; la fuerza de fricción (Tabla
2.4-1) no está implementada en ningún bloque del proyecto todavía.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

_THETAS_INTERPOLABLES: list[float] = [7.5, 15.0, 22.5, 30.0, 37.5, 45.0]
_THETA_PLATEAU: float = 7.5


@dataclass(frozen=True)
class ParCN:
    """CN de las mitades de barlovento (windward) y sotavento
    (leeward) de la cubierta, para un caso de carga dado."""

    cnw: float
    cnl: float


@dataclass(frozen=True)
class CasosCargaSPRFV:
    """Casos de carga A y B a verificar (Nota 5: 'se aplicarán todos
    los casos de carga mostrados'), cada uno con su propio ParCN."""

    caso_a: ParCN
    caso_b: ParCN


def presion_de_cn(qh: float, g: float, cn: float) -> float:
    """p = qh*G*CN, Ec. (2.4-3). Aplicar a cada componente (CNW/CNL,
    caso A/B) por separado."""

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * g * cn


def _interpolar_theta(theta: float, fila_0: ParCN | None, tabla: dict[float, ParCN]) -> ParCN:
    if theta < 0 or theta > 45.0:
        raise ValueError("theta debe estar en [0°, 45°] (Art. 2.4.3).")
    if theta < _THETA_PLATEAU:
        if fila_0 is None:
            raise AssertionError("Esta tabla no tiene fila de 0°; delegar a vertiente única.")
        return fila_0
    if theta >= _THETAS_INTERPOLABLES[-1]:
        return tabla[_THETAS_INTERPOLABLES[-1]]
    for t0, t1 in zip(_THETAS_INTERPOLABLES, _THETAS_INTERPOLABLES[1:]):
        if t0 <= theta <= t1:
            v0, v1 = tabla[t0], tabla[t1]
            frac = (theta - t0) / (t1 - t0)
            return ParCN(
                cnw=v0.cnw + frac * (v1.cnw - v0.cnw),
                cnl=v0.cnl + frac * (v1.cnl - v0.cnl),
            )
    raise AssertionError("theta fuera de rango no contemplado")  # pragma: no cover


# --- Figura 2.4-4: vertiente única (gamma 0°/180°, con fila de 0°) -------

_VU_GAMMA_0_SIN: dict[float, ParCN] = {
    0.0: ParCN(1.2, 0.3),
    7.5: ParCN(-0.6, -1.0),
    15.0: ParCN(-0.9, -1.3),
    22.5: ParCN(-1.5, -1.6),
    30.0: ParCN(-1.8, -1.8),
    37.5: ParCN(-1.8, -1.8),
    45.0: ParCN(-1.6, -1.8),
}
_VU_GAMMA_0_CON: dict[float, ParCN] = {
    0.0: ParCN(-0.5, -1.2),
    7.5: ParCN(-1.0, -1.5),
    15.0: ParCN(-1.1, -1.5),
    22.5: ParCN(-1.5, -1.7),
    30.0: ParCN(-1.5, -1.8),
    37.5: ParCN(-1.5, -1.8),
    45.0: ParCN(-1.3, -1.8),
}
_VU_GAMMA_180_SIN: dict[float, ParCN] = {
    0.0: ParCN(1.2, 0.3),
    7.5: ParCN(0.9, 1.5),
    15.0: ParCN(1.3, 1.6),
    22.5: ParCN(1.7, 1.8),
    30.0: ParCN(2.1, 2.1),
    37.5: ParCN(2.1, 2.2),
    45.0: ParCN(2.2, 2.5),
}
_VU_GAMMA_180_CON: dict[float, ParCN] = {
    0.0: ParCN(-0.5, -1.2),
    7.5: ParCN(-0.2, -1.2),
    15.0: ParCN(0.4, -1.1),
    22.5: ParCN(0.5, -1.0),
    30.0: ParCN(0.6, -1.0),
    37.5: ParCN(0.7, -0.9),
    45.0: ParCN(0.8, -0.9),
}

_VU_GAMMA_0_SIN_B: dict[float, ParCN] = {
    0.0: ParCN(-1.1, -0.1),
    7.5: ParCN(-1.4, 0.0),
    15.0: ParCN(-1.9, 0.0),
    22.5: ParCN(-2.4, -0.3),
    30.0: ParCN(-2.5, -0.5),
    37.5: ParCN(-2.4, -0.6),
    45.0: ParCN(-2.3, -0.7),
}
_VU_GAMMA_0_CON_B: dict[float, ParCN] = {
    0.0: ParCN(-1.1, -0.6),
    7.5: ParCN(-1.7, -0.8),
    15.0: ParCN(-2.1, -0.6),
    22.5: ParCN(-2.3, -0.9),
    30.0: ParCN(-2.3, -1.1),
    37.5: ParCN(-2.2, -1.1),
    45.0: ParCN(-1.9, -1.2),
}
_VU_GAMMA_180_SIN_B: dict[float, ParCN] = {
    0.0: ParCN(-1.1, -0.1),
    7.5: ParCN(1.6, 0.3),
    15.0: ParCN(1.8, 0.6),
    22.5: ParCN(2.2, 0.7),
    30.0: ParCN(2.6, 1.0),
    37.5: ParCN(2.7, 1.1),
    45.0: ParCN(2.6, 1.4),
}
_VU_GAMMA_180_CON_B: dict[float, ParCN] = {
    0.0: ParCN(-1.1, -0.6),
    7.5: ParCN(0.8, -0.3),
    15.0: ParCN(1.2, -0.3),
    22.5: ParCN(1.3, 0.0),
    30.0: ParCN(1.6, 0.1),
    37.5: ParCN(1.9, 0.3),
    45.0: ParCN(2.1, 0.4),
}


class DireccionGamma(Enum):
    """Fuente: Figs. 2.4-4/2.4-7, Notación gamma (dirección del
    viento). GAMMA_0/GAMMA_180 son las direcciones normales de la Fig.
    2.4-4 (vertiente única, asimétrica -- CNW/CNL cambian con la
    dirección). GAMMA_90/GAMMA_270 son las de la Fig. 2.4-7 (viento
    paralelo a la generatriz/cumbrera)."""

    GAMMA_0 = 0.0
    GAMMA_180 = 180.0
    GAMMA_90 = 90.0
    GAMMA_270 = 270.0


def cn_vertiente_unica(theta: float, gamma: DireccionGamma, bloqueo: bool = False) -> CasosCargaSPRFV:
    """CN de cubierta aislada de vertiente única, viento normal a la
    generatriz (Fig. 2.4-4, gamma=0°/180°)."""

    if gamma not in (DireccionGamma.GAMMA_0, DireccionGamma.GAMMA_180):
        raise ValueError("gamma debe ser GAMMA_0 o GAMMA_180 para esta figura (usar cn_paralelo_generatriz para 90°/270°).")

    if gamma == DireccionGamma.GAMMA_0:
        tabla_a, tabla_b = (_VU_GAMMA_0_CON, _VU_GAMMA_0_CON_B) if bloqueo else (_VU_GAMMA_0_SIN, _VU_GAMMA_0_SIN_B)
    else:
        tabla_a, tabla_b = (
            (_VU_GAMMA_180_CON, _VU_GAMMA_180_CON_B) if bloqueo else (_VU_GAMMA_180_SIN, _VU_GAMMA_180_SIN_B)
        )

    caso_a = _interpolar_theta(theta, tabla_a[0.0], tabla_a)
    caso_b = _interpolar_theta(theta, tabla_b[0.0], tabla_b)
    return CasosCargaSPRFV(caso_a=caso_a, caso_b=caso_b)


def _fila_0_vertiente_unica(bloqueo: bool) -> tuple[ParCN, ParCN]:
    """Fila de theta=0° de la Fig. 2.4-4 (idéntica para gamma=0°/180°,
    verificado), usada por delegación de la Nota 3 de las Figs.
    2.4-5/2.4-6 para theta<7,5°."""

    tabla_a = _VU_GAMMA_0_CON if bloqueo else _VU_GAMMA_0_SIN
    tabla_b = _VU_GAMMA_0_CON_B if bloqueo else _VU_GAMMA_0_SIN_B
    return tabla_a[0.0], tabla_b[0.0]


# --- Figura 2.4-5: dos aguas (gamma 0°,180° combinado, sin fila de 0°) ---

_DA_SIN: dict[float, ParCN] = {
    7.5: ParCN(1.1, -0.3),
    15.0: ParCN(1.1, -0.4),
    22.5: ParCN(1.1, 0.1),
    30.0: ParCN(1.3, 0.3),
    37.5: ParCN(1.3, 0.6),
    45.0: ParCN(1.1, 0.9),
}
_DA_CON: dict[float, ParCN] = {
    7.5: ParCN(-1.6, -1.0),
    15.0: ParCN(-1.2, -1.0),
    22.5: ParCN(-1.2, -1.2),
    30.0: ParCN(-0.7, -0.7),
    37.5: ParCN(-0.6, -0.6),
    45.0: ParCN(-0.5, -0.5),
}
_DA_SIN_B: dict[float, ParCN] = {
    7.5: ParCN(0.2, -1.2),
    15.0: ParCN(0.1, -1.1),
    22.5: ParCN(-0.1, -0.8),
    30.0: ParCN(-0.1, -0.9),
    37.5: ParCN(-0.2, -0.6),
    45.0: ParCN(-0.3, -0.5),
}
_DA_CON_B: dict[float, ParCN] = {
    7.5: ParCN(-0.9, -1.7),
    15.0: ParCN(-0.6, -1.6),
    22.5: ParCN(-0.8, -1.7),
    30.0: ParCN(-0.2, -1.1),
    37.5: ParCN(-0.3, -0.9),
    45.0: ParCN(-0.3, -0.7),
}


def cn_dos_aguas(theta: float, bloqueo: bool = False) -> CasosCargaSPRFV:
    """CN de cubierta aislada a dos aguas, viento normal a la
    cumbrera (Fig. 2.4-5, gamma=0°/180°, misma tabla para ambas).

    Para theta<7,5°, delega en la fila de 0° de ``cn_vertiente_unica``
    (Nota 3 de la Fig. 2.4-5).
    """

    if theta < 0 or theta > 45.0:
        raise ValueError("theta debe estar en [0°, 45°] (Art. 2.4.3).")
    if theta < _THETA_PLATEAU:
        fila_a, fila_b = _fila_0_vertiente_unica(bloqueo)
        return CasosCargaSPRFV(caso_a=fila_a, caso_b=fila_b)

    tabla_a = _DA_CON if bloqueo else _DA_SIN
    tabla_b = _DA_CON_B if bloqueo else _DA_SIN_B
    caso_a = _interpolar_theta(theta, None, tabla_a)
    caso_b = _interpolar_theta(theta, None, tabla_b)
    return CasosCargaSPRFV(caso_a=caso_a, caso_b=caso_b)


# --- Figura 2.4-6: dos aguas con diedro negativo (sin fila de 0°) -------

_DN_SIN: dict[float, ParCN] = {
    7.5: ParCN(-1.1, 0.3),
    15.0: ParCN(-1.1, 0.4),
    22.5: ParCN(-1.1, -0.1),
    30.0: ParCN(-1.3, -0.3),
    37.5: ParCN(-1.3, -0.6),
    45.0: ParCN(-1.1, -0.9),
}
_DN_CON: dict[float, ParCN] = {
    7.5: ParCN(-1.6, -0.5),
    15.0: ParCN(-1.2, -0.5),
    22.5: ParCN(-1.2, -0.6),
    30.0: ParCN(-1.4, -0.4),
    37.5: ParCN(-1.4, -0.3),
    45.0: ParCN(-1.2, -0.3),
}
_DN_SIN_B: dict[float, ParCN] = {
    7.5: ParCN(-0.2, 1.2),
    15.0: ParCN(0.1, 1.1),
    22.5: ParCN(-0.1, 0.8),
    30.0: ParCN(-0.1, 0.9),
    37.5: ParCN(0.2, 0.6),
    45.0: ParCN(0.3, 0.5),
}
_DN_CON_B: dict[float, ParCN] = {
    7.5: ParCN(-0.9, -0.8),
    15.0: ParCN(-0.6, -0.8),
    22.5: ParCN(-0.8, -0.8),
    30.0: ParCN(-0.2, -0.5),
    37.5: ParCN(-0.3, -0.4),
    45.0: ParCN(-0.3, -0.4),
}


def cn_dos_aguas_diedro_negativo(theta: float, bloqueo: bool = False) -> CasosCargaSPRFV:
    """CN de cubierta aislada a dos aguas con diedro negativo, viento
    normal a la cumbrera (Fig. 2.4-6, gamma=0°/180°, misma tabla).

    Para theta<7,5°, delega en la fila de 0° de ``cn_vertiente_unica``
    (Nota 3 de la Fig. 2.4-6).
    """

    if theta < 0 or theta > 45.0:
        raise ValueError("theta debe estar en [0°, 45°] (Art. 2.4.3).")
    if theta < _THETA_PLATEAU:
        fila_a, fila_b = _fila_0_vertiente_unica(bloqueo)
        return CasosCargaSPRFV(caso_a=fila_a, caso_b=fila_b)

    tabla_a = _DN_CON if bloqueo else _DN_SIN
    tabla_b = _DN_CON_B if bloqueo else _DN_SIN_B
    caso_a = _interpolar_theta(theta, None, tabla_a)
    caso_b = _interpolar_theta(theta, None, tabla_b)
    return CasosCargaSPRFV(caso_a=caso_a, caso_b=caso_b)


# --- Figura 2.4-7: viento paralelo a la generatriz/cumbrera, las 3 formas -

class BandaDistanciaParalelo(Enum):
    """Fuente: Fig. 2.4-7. Banda de distancia horizontal x desde el
    borde de barlovento, en múltiplos de h. Igual para las 3 formas de
    cubierta (vertiente única, dos aguas, diedro negativo)."""

    X_MENOR_IGUAL_H = "x<=h"
    H_A_2H = "h<x<=2h"
    MAYOR_2H = "x>2h"


@dataclass(frozen=True)
class CasosCargaParalelo:
    """Casos de carga A y B a verificar (Fig. 2.4-7), un único CN por
    caso (no se distingue CNW/CNL: la figura da un valor por franja de
    distancia, aplicable a las 3 formas de cubierta por igual)."""

    caso_a: float
    caso_b: float


_PARALELO: dict[BandaDistanciaParalelo, dict[str, CasosCargaParalelo]] = {
    BandaDistanciaParalelo.X_MENOR_IGUAL_H: {
        "sin": CasosCargaParalelo(caso_a=-0.8, caso_b=0.8),
        "con": CasosCargaParalelo(caso_a=-1.2, caso_b=0.5),
    },
    BandaDistanciaParalelo.H_A_2H: {
        "sin": CasosCargaParalelo(caso_a=-0.6, caso_b=0.5),
        "con": CasosCargaParalelo(caso_a=-0.9, caso_b=0.5),
    },
    BandaDistanciaParalelo.MAYOR_2H: {
        "sin": CasosCargaParalelo(caso_a=-0.3, caso_b=0.3),
        "con": CasosCargaParalelo(caso_a=-0.6, caso_b=0.3),
    },
}


def banda_distancia_paralela(x: float, h: float) -> BandaDistanciaParalelo:
    """Selecciona la banda de distancia de la Fig. 2.4-7 a partir de
    la distancia x desde el borde de barlovento y la altura h."""

    if x < 0 or h <= 0:
        raise ValueError("x debe ser >= 0 y h debe ser positiva.")
    if x <= h:
        return BandaDistanciaParalelo.X_MENOR_IGUAL_H
    if x <= 2.0 * h:
        return BandaDistanciaParalelo.H_A_2H
    return BandaDistanciaParalelo.MAYOR_2H


def cn_paralelo_generatriz(banda: BandaDistanciaParalelo, bloqueo: bool = False) -> CasosCargaParalelo:
    """CN de cubierta aislada con viento paralelo a la generatriz o
    cumbrera (Fig. 2.4-7, gamma=90°/270°), válido para las 3 formas de
    cubierta (theta<=45°). Sin interpolación: la banda es una franja
    física discreta, no un punto continuo (Nota 4 no menciona
    interpolación de distancia para esta figura, a diferencia de theta
    en las Figs. 2.4-4/5/6)."""

    return _PARALELO[banda]["con" if bloqueo else "sin"]
