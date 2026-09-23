"""Coeficientes de presión neta, CN, de cubierta aislada (edificios
abiertos), para Componentes y Revestimientos.

Fuente normativa: CIRSOC 102-25, Cap. 5, Parte 3 "Edificios abiertos",
Art. 5.5, Figuras 5.5-1 (vertiente única), 5.5-2 (dos aguas) y 5.5-3
(dos aguas con diedro negativo). Válido para 0,25 <= h/L <= 1,0 y
theta <= 45°.

Verificado renderizando las páginas Cap.5-184 a 186 del PDF (200 dpi):
las tres figuras traen tabla explícita de valores (no hace falta leer
curvas por píxeles, a diferencia de otros bloques del Cap. 5). Los
valores se transcriben literalmente, celda por celda.

A diferencia del resto del Cap. 5, acá el área efectiva de viento NO se
interpola: la Nota 3 de cada figura solo permite interpolación lineal
en theta; el área solo selecciona una de tres bandas fijas
(<=a², a²-4a², >4a², literalmente tabuladas, sin interpolar entre
ellas). CN trae, para cada celda, un caso positivo y uno negativo
(Nota 1: "denota presiones netas... contribuciones de ambas
superficies"; Nota 4: "los signos +/- significan presión hacia/alejándose
de la superficie superior") -- ambos se devuelven siempre, nunca se
descarta uno (mismo patrón que ``CasosCpCR`` de ``edificio_cr``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

_THETAS: list[float] = [0.0, 7.5, 15.0, 30.0, 45.0]


class ZonaCubiertaAislada(Enum):
    """Fuente: Diagramas de planta de las Figs. 5.5-1/5.5-2/5.5-3. Zona
    1 = franja central; Zona 2 = franja intermedia; Zona 3 = esquina/
    borde (dentro de la distancia 'a')."""

    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_3 = "3"


@dataclass(frozen=True)
class CasosCN:
    """Caso positivo y negativo de CN a verificar para la misma celda
    (Notas 1 y 4 de las Figs. 5.5-1/5.5-2/5.5-3)."""

    positivo: float
    negativo: float


# Cada tabla: theta -> banda de área (0=<=a², 1=a²-4a², 2=>4a²) ->
# Zona -> (CN positivo, CN negativo).

_Tabla = dict[float, list[dict[ZonaCubiertaAislada, tuple[float, float]]]]

Z1, Z2, Z3 = ZonaCubiertaAislada.ZONA_1, ZonaCubiertaAislada.ZONA_2, ZonaCubiertaAislada.ZONA_3

# --- Figura 5.5-1: vertiente única -------------------------------------

_VERTIENTE_UNICA_SIN_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (2.4, -3.3), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.8, -1.7), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.2, -1.1), Z2: (1.2, -1.1), Z1: (1.2, -1.1)},
    ],
    7.5: [
        {Z3: (3.2, -4.2), Z2: (2.4, -2.1), Z1: (1.6, -1.4)},
        {Z3: (2.4, -2.1), Z2: (2.4, -2.1), Z1: (1.6, -1.4)},
        {Z3: (1.6, -1.4), Z2: (1.6, -1.4), Z1: (1.6, -1.4)},
    ],
    15.0: [
        {Z3: (3.6, -3.8), Z2: (2.7, -2.9), Z1: (1.8, -1.9)},
        {Z3: (2.7, -2.9), Z2: (2.7, -2.9), Z1: (1.8, -1.9)},
        {Z3: (1.8, -1.9), Z2: (1.8, -1.9), Z1: (1.8, -1.9)},
    ],
    30.0: [
        {Z3: (5.2, -5.0), Z2: (3.9, -3.8), Z1: (2.6, -2.5)},
        {Z3: (3.9, -3.8), Z2: (3.9, -3.8), Z1: (2.6, -2.5)},
        {Z3: (2.6, -2.5), Z2: (2.6, -2.5), Z1: (2.6, -2.5)},
    ],
    45.0: [
        {Z3: (5.2, -4.6), Z2: (3.9, -3.5), Z1: (2.6, -2.3)},
        {Z3: (3.9, -3.5), Z2: (3.9, -3.5), Z1: (2.6, -2.3)},
        {Z3: (2.6, -2.3), Z2: (2.6, -2.3), Z1: (2.6, -2.3)},
    ],
}

_VERTIENTE_UNICA_CON_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (1.0, -3.6), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
    7.5: [
        {Z3: (1.6, -5.1), Z2: (1.2, -2.6), Z1: (0.8, -1.7)},
        {Z3: (1.2, -2.6), Z2: (1.2, -2.6), Z1: (0.8, -1.7)},
        {Z3: (0.8, -1.7), Z2: (0.8, -1.7), Z1: (0.8, -1.7)},
    ],
    15.0: [
        {Z3: (2.4, -4.2), Z2: (1.8, -3.2), Z1: (1.2, -2.1)},
        {Z3: (1.8, -3.2), Z2: (1.8, -3.2), Z1: (1.2, -2.1)},
        {Z3: (1.2, -2.1), Z2: (1.2, -2.1), Z1: (1.2, -2.1)},
    ],
    30.0: [
        {Z3: (3.2, -4.6), Z2: (2.4, -3.5), Z1: (1.6, -2.3)},
        {Z3: (2.4, -3.5), Z2: (2.4, -3.5), Z1: (1.6, -2.3)},
        {Z3: (1.6, -2.3), Z2: (1.6, -2.3), Z1: (1.6, -2.3)},
    ],
    45.0: [
        {Z3: (4.2, -3.8), Z2: (3.2, -2.9), Z1: (2.1, -1.9)},
        {Z3: (3.2, -2.9), Z2: (3.2, -2.9), Z1: (2.1, -1.9)},
        {Z3: (2.1, -1.9), Z2: (2.1, -1.9), Z1: (2.1, -1.9)},
    ],
}

# --- Figura 5.5-2: dos aguas ---------------------------------------------

_DOS_AGUAS_SIN_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (2.4, -3.3), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.8, -1.7), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.2, -1.1), Z2: (1.2, -1.1), Z1: (1.2, -1.1)},
    ],
    7.5: [
        {Z3: (2.2, -3.6), Z2: (1.7, -1.8), Z1: (1.1, -1.2)},
        {Z3: (1.7, -1.8), Z2: (1.7, -1.8), Z1: (1.1, -1.2)},
        {Z3: (1.1, -1.2), Z2: (1.1, -1.2), Z1: (1.1, -1.2)},
    ],
    15.0: [
        {Z3: (2.2, -2.2), Z2: (1.7, -1.7), Z1: (1.1, -1.1)},
        {Z3: (1.7, -1.7), Z2: (1.7, -1.7), Z1: (1.1, -1.1)},
        {Z3: (1.1, -1.1), Z2: (1.1, -1.1), Z1: (1.1, -1.1)},
    ],
    30.0: [
        {Z3: (2.6, -1.8), Z2: (2.0, -1.4), Z1: (1.3, -0.9)},
        {Z3: (2.0, -1.4), Z2: (2.0, -1.4), Z1: (1.3, -0.9)},
        {Z3: (1.3, -0.9), Z2: (1.3, -0.9), Z1: (1.3, -0.9)},
    ],
    45.0: [
        {Z3: (2.2, -1.6), Z2: (1.7, -1.2), Z1: (1.1, -0.8)},
        {Z3: (1.7, -1.2), Z2: (1.7, -1.2), Z1: (1.1, -0.8)},
        {Z3: (1.1, -0.8), Z2: (1.1, -0.8), Z1: (1.1, -0.8)},
    ],
}

_DOS_AGUAS_CON_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (1.0, -3.6), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
    7.5: [
        {Z3: (1.0, -5.1), Z2: (0.8, -2.6), Z1: (0.5, -1.7)},
        {Z3: (0.8, -2.6), Z2: (0.8, -2.6), Z1: (0.5, -1.7)},
        {Z3: (0.5, -1.7), Z2: (0.5, -1.7), Z1: (0.5, -1.7)},
    ],
    15.0: [
        {Z3: (1.0, -3.2), Z2: (0.8, -2.4), Z1: (0.5, -1.6)},
        {Z3: (0.8, -2.4), Z2: (0.8, -2.4), Z1: (0.5, -1.6)},
        {Z3: (0.5, -1.6), Z2: (0.5, -1.6), Z1: (0.5, -1.6)},
    ],
    30.0: [
        {Z3: (1.0, -2.4), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
    45.0: [
        {Z3: (1.0, -2.4), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
}

# --- Figura 5.5-3: dos aguas con diedro negativo --------------------------

_DOS_AGUAS_DIEDRO_NEGATIVO_SIN_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (2.4, -3.3), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.8, -1.7), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.2, -1.1), Z2: (1.2, -1.1), Z1: (1.2, -1.1)},
    ],
    7.5: [
        {Z3: (2.4, -3.3), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.8, -1.7), Z2: (1.8, -1.7), Z1: (1.2, -1.1)},
        {Z3: (1.2, -1.1), Z2: (1.2, -1.1), Z1: (1.2, -1.1)},
    ],
    15.0: [
        {Z3: (2.2, -2.2), Z2: (1.7, -1.7), Z1: (1.1, -1.1)},
        {Z3: (1.7, -1.7), Z2: (1.7, -1.7), Z1: (1.1, -1.1)},
        {Z3: (1.1, -1.1), Z2: (1.1, -1.1), Z1: (1.1, -1.1)},
    ],
    30.0: [
        {Z3: (1.8, -2.6), Z2: (1.4, -2.0), Z1: (0.9, -1.3)},
        {Z3: (1.4, -2.0), Z2: (1.4, -2.0), Z1: (0.9, -1.3)},
        {Z3: (0.9, -1.3), Z2: (0.9, -1.3), Z1: (0.9, -1.3)},
    ],
    45.0: [
        {Z3: (1.6, -2.2), Z2: (1.2, -1.7), Z1: (0.8, -1.1)},
        {Z3: (1.2, -1.7), Z2: (1.2, -1.7), Z1: (0.8, -1.1)},
        {Z3: (0.8, -1.1), Z2: (0.8, -1.1), Z1: (0.8, -1.1)},
    ],
}

_DOS_AGUAS_DIEDRO_NEGATIVO_CON_BLOQUEO: _Tabla = {
    0.0: [
        {Z3: (1.0, -3.6), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
    7.5: [
        {Z3: (1.0, -4.8), Z2: (0.8, -2.4), Z1: (0.5, -1.6)},
        {Z3: (0.8, -2.4), Z2: (0.8, -2.4), Z1: (0.5, -1.6)},
        {Z3: (0.5, -1.6), Z2: (0.5, -1.6), Z1: (0.5, -1.6)},
    ],
    15.0: [
        {Z3: (1.0, -2.4), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
    30.0: [
        {Z3: (1.0, -2.8), Z2: (0.8, -2.1), Z1: (0.5, -1.4)},
        {Z3: (0.8, -2.1), Z2: (0.8, -2.1), Z1: (0.5, -1.4)},
        {Z3: (0.5, -1.4), Z2: (0.5, -1.4), Z1: (0.5, -1.4)},
    ],
    45.0: [
        {Z3: (1.0, -2.4), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.8, -1.8), Z2: (0.8, -1.8), Z1: (0.5, -1.2)},
        {Z3: (0.5, -1.2), Z2: (0.5, -1.2), Z1: (0.5, -1.2)},
    ],
}


def _banda_area(area_efectiva_m2: float, a: float) -> int:
    """Banda de área efectiva de viento (0=<=a², 1=a²-4a², 2=>4a²).

    Fuente: encabezado 'Área efectiva de viento' de las Figs.
    5.5-1/5.5-2/5.5-3: la banda se selecciona, no se interpola (a
    diferencia del área tributaria del resto del Cap. 5)."""

    if a <= 0 or area_efectiva_m2 <= 0:
        raise ValueError("a y area_efectiva_m2 deben ser positivos.")
    if area_efectiva_m2 <= a**2:
        return 0
    if area_efectiva_m2 <= 4.0 * a**2:
        return 1
    return 2


def _cn_interpolado(theta: float, tabla: _Tabla, banda: int, zona: ZonaCubiertaAislada) -> CasosCN:
    if not (_THETAS[0] <= theta <= _THETAS[-1]):
        raise ValueError(
            f"theta={theta}° fuera del rango de validez 0-45° de esta figura (Art. 5.5.1)."
        )
    for t0, t1 in zip(_THETAS, _THETAS[1:]):
        if t0 <= theta <= t1:
            pos0, neg0 = tabla[t0][banda][zona]
            pos1, neg1 = tabla[t1][banda][zona]
            frac = 0.0 if t1 == t0 else (theta - t0) / (t1 - t0)
            return CasosCN(
                positivo=pos0 + frac * (pos1 - pos0),
                negativo=neg0 + frac * (neg1 - neg0),
            )
    raise AssertionError("theta fuera de rango no contemplado")  # pragma: no cover


def cn_vertiente_unica(
    theta: float,
    area_efectiva_m2: float,
    a: float,
    zona: ZonaCubiertaAislada,
    bloqueo: bool = False,
) -> CasosCN:
    """CN de cubierta aislada de vertiente única (Fig. 5.5-1).

    Interpolación lineal en theta (Nota 3) entre los puntos tabulados
    (0°, 7,5°, 15°, 30°, 45°); el área efectiva selecciona una de las
    tres bandas tabuladas, sin interpolar.
    """

    banda = _banda_area(area_efectiva_m2, a)
    tabla = _VERTIENTE_UNICA_CON_BLOQUEO if bloqueo else _VERTIENTE_UNICA_SIN_BLOQUEO
    return _cn_interpolado(theta, tabla, banda, zona)


def cn_dos_aguas(
    theta: float,
    area_efectiva_m2: float,
    a: float,
    zona: ZonaCubiertaAislada,
    bloqueo: bool = False,
) -> CasosCN:
    """CN de cubierta aislada a dos aguas (Fig. 5.5-2). Ver
    ``cn_vertiente_unica`` para el criterio de interpolación."""

    banda = _banda_area(area_efectiva_m2, a)
    tabla = _DOS_AGUAS_CON_BLOQUEO if bloqueo else _DOS_AGUAS_SIN_BLOQUEO
    return _cn_interpolado(theta, tabla, banda, zona)


def cn_dos_aguas_diedro_negativo(
    theta: float,
    area_efectiva_m2: float,
    a: float,
    zona: ZonaCubiertaAislada,
    bloqueo: bool = False,
) -> CasosCN:
    """CN de cubierta aislada a dos aguas con diedro negativo (Fig.
    5.5-3). Ver ``cn_vertiente_unica`` para el criterio de
    interpolación."""

    banda = _banda_area(area_efectiva_m2, a)
    tabla = _DOS_AGUAS_DIEDRO_NEGATIVO_CON_BLOQUEO if bloqueo else _DOS_AGUAS_DIEDRO_NEGATIVO_SIN_BLOQUEO
    return _cn_interpolado(theta, tabla, banda, zona)
