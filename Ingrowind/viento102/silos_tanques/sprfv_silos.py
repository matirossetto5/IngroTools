"""SPRFV de silos, tanques y recipientes cilíndricos verticales
cerrados, con h<=40 m, D<=40 m y 0,25<=H/D<=4 (aislados y agrupados).

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.5.2 (págs. Cap.4-106 a
108 del PDF). Verificado leyendo el texto completo de 4.5.2.1 a
4.5.2.4 y renderizando las Figs. 4.5-4 (nomenclatura), 4.5-5 (techos
aislados) y 4.5-6 (techos/paredes agrupados) como imagen (250 dpi,
págs. 126-128).

Espaciamiento entre unidades (Art. 4.5.2): > 2D -> aislado (Arts.
4.5.2.1-4.5.2.3); < 1,25D -> agrupado (Art. 4.5.2.4); intermedio ->
interpolación lineal de Cp/Cf entre ambos casos (no implementada acá,
es responsabilidad de quien ensambla el cálculo combinar ambos
resultados).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

# --- Art. 4.5.2.1: paredes externas, aislado --------------------------

CF_PARED_AISLADO: float = 0.63
"""Coeficiente de arrastre Cf para paredes de silos/tanques aislados,
basado en el área proyectada D*H, para 0,25<=H/D<=4,0 (Art. 4.5.2.1)."""


def calcular_fuerza_pared_aislada(qz: float, g: float, area_m2: float, cf: float = CF_PARED_AISLADO) -> float:
    """Fuerza de arrastre global sobre la pared, en N.

    Fuente: Ec. (4.5-1): F = qz*G*Cf*Af. ``qz`` se evalúa a la altura Z
    del centroide del área proyectada D*H (Fig. 4.5-4); ``area_m2`` es
    D*H.
    """

    if qz <= 0 or area_m2 <= 0:
        raise ValueError("qz y area_m2 deben ser positivos.")
    return qz * g * cf * area_m2


# --- Art. 4.5.2.2: techos, aislado (Fig. 4.5-5) ------------------------


class ZonaTechoSilo(Enum):
    ZONA_1 = "1"
    ZONA_2 = "2"


CP_TECHO_AISLADO: dict[ZonaTechoSilo, float] = {
    ZonaTechoSilo.ZONA_1: -0.8,
    ZonaTechoSilo.ZONA_2: -0.5,
}
"""Fig. 4.5-5: Cp constante por zona, para techos planos/cónicos/
abovedados con theta<10°, y cónicos con 10°<theta<30°. Para domos con
theta>=10° se remite a la Fig. 2.4-2 (cúpulas, no implementada en
ningún bloque del proyecto)."""

_B_ZONA1_PUNTOS_H_D: list[float] = [0.25, 0.5, 1.0]


def dimension_b_zona1_techo(h_d: float, h: float, d: float) -> float:
    """b: ancho de la Zona 1 (medido desde el borde de barlovento) en
    techos con theta<10° (Fig. 4.5-5, Nota, tabla H/D -> b).

    b = 0,2D (H/D=0,25), 0,5D (H/D=0,5), 0,1h+0,6D (H/D>=1,0);
    interpolación lineal entre puntos, sin extrapolar por debajo de
    H/D=0,25 (se usa 0,2D) ni por encima de H/D=1,0 (se usa 0,1h+0,6D
    para cualquier H/D mayor).
    """

    if h_d <= 0 or h <= 0 or d <= 0:
        raise ValueError("h_d, h y d deben ser positivos.")
    valores = [0.2 * d, 0.5 * d, 0.1 * h + 0.6 * d]
    if h_d <= _B_ZONA1_PUNTOS_H_D[0]:
        return valores[0]
    if h_d >= _B_ZONA1_PUNTOS_H_D[-1]:
        return valores[-1]
    for x0, x1, y0, y1 in zip(_B_ZONA1_PUNTOS_H_D, _B_ZONA1_PUNTOS_H_D[1:], valores, valores[1:]):
        if x0 <= h_d <= x1:
            t = (h_d - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    raise AssertionError("h_d fuera de rango no contemplado")  # pragma: no cover


def calcular_presion_techo(qh: float, gcp: float, gcpi: float) -> float:
    """p = qh*(GCp - GCpi), Ec. (4.5-4).

    Sin factor G explícito en la ecuación impresa (a pesar de que G se
    lista como variable del artículo): se interpreta ``gcp`` como el
    valor tabulado de Cf ya utilizable directamente en la notación
    "(GCp)" de la ecuación, igual que en el resto del reglamento donde
    los símbolos "(GC..)" no se multiplican por G aparte.
    """

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * (gcp - gcpi)


# --- Art. 4.5.2.3: fondos, aislado, separados del suelo ----------------

CP_FONDO_AISLADO_POSITIVO: float = 0.8
CP_FONDO_AISLADO_NEGATIVO: float = -0.6


def cp_fondo_aislado(c: float, h: float, cp_pleno: float) -> float:
    """Cp del fondo de un silo/tanque aislado separado del suelo.

    Fuente: Art. 4.5.2.3: Cp = 0,8 y -0,6 (ambos casos) cuando la
    separación C > h/3. Para C<=h/3, interpolación lineal entre
    Cp=0,0 (en C=0) y el valor pleno (en C=h/3), según C/h.

    Llamar una vez por cada caso (``cp_pleno=CP_FONDO_AISLADO_POSITIVO``
    y de nuevo con ``CP_FONDO_AISLADO_NEGATIVO``): ambos deben
    verificarse por separado.
    """

    if c < 0 or h <= 0:
        raise ValueError("c debe ser >= 0 y h debe ser positiva.")
    umbral = h / 3.0
    if c >= umbral:
        return cp_pleno
    return (c / umbral) * cp_pleno


# --- Art. 4.5.2.4: techos y paredes, agrupados (Fig. 4.5-6) ------------

_CF_AGRUPADO_PUNTOS_H_D: list[float] = [1.0, 2.0, 4.0]
_CF_AGRUPADO_VALORES: list[float] = [1.3, 1.1, 1.0]


def cf_pared_agrupado(h_d: float) -> float:
    """Cf de paredes proyectadas para grupos de silos/tanques con
    espaciamiento entre centros <= 1,25D (Fig. 4.5-6). Para usar con
    qh (a diferencia del aislado, que usa qz). Plateau en 1,3 para
    H/D<=1 y en 1,0 para H/D>=4, interpolación lineal entre medio."""

    if h_d <= 0:
        raise ValueError("h_d debe ser positivo.")
    if h_d <= _CF_AGRUPADO_PUNTOS_H_D[0]:
        return _CF_AGRUPADO_VALORES[0]
    if h_d >= _CF_AGRUPADO_PUNTOS_H_D[-1]:
        return _CF_AGRUPADO_VALORES[-1]
    for x0, x1, y0, y1 in zip(
        _CF_AGRUPADO_PUNTOS_H_D, _CF_AGRUPADO_PUNTOS_H_D[1:], _CF_AGRUPADO_VALORES, _CF_AGRUPADO_VALORES[1:]
    ):
        if x0 <= h_d <= x1:
            t = (h_d - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    raise AssertionError("h_d fuera de rango no contemplado")  # pragma: no cover


class BandaTheta(Enum):
    MENOR_10 = "theta<10"
    ENTRE_10_Y_30 = "10<=theta<30"


_CP_TECHO_AGRUPADO_MENOR_10: dict[ZonaTechoSilo, list[tuple[float, float]]] = {
    ZonaTechoSilo.ZONA_1: [(0.5, -0.9), (1.0, -1.3)],
    ZonaTechoSilo.ZONA_2: [(0.5, -0.5), (1.0, -0.7)],
}
"""Fig. 4.5-6, theta<10°: Cp por Zona, interpolado linealmente en H/D
entre los 2 puntos tabulados (0,5 y 1,0); fuera de ese rango, valor del
extremo (sin extrapolar)."""

_CP_TECHO_AGRUPADO_10_30: dict[ZonaTechoSilo, float] = {
    ZonaTechoSilo.ZONA_1: -1.0,
    ZonaTechoSilo.ZONA_2: -0.6,
}
"""Fig. 4.5-6, 10°<=theta<30°: Cp constante por Zona (sin dependencia
de H/D dentro del rango tabulado, H/D<=4,0)."""


def cp_techo_agrupado(banda_theta: BandaTheta, zona: ZonaTechoSilo, h_d: float | None = None) -> float:
    """Cp de techo para grupos de silos/tanques (Fig. 4.5-6), a usar
    con qh."""

    if banda_theta == BandaTheta.ENTRE_10_Y_30:
        return _CP_TECHO_AGRUPADO_10_30[zona]

    if h_d is None:
        raise ValueError("h_d es obligatorio para banda_theta=MENOR_10.")
    if h_d <= 0:
        raise ValueError("h_d debe ser positivo.")
    puntos = _CP_TECHO_AGRUPADO_MENOR_10[zona]
    if h_d <= puntos[0][0]:
        return puntos[0][1]
    if h_d >= puntos[-1][0]:
        return puntos[-1][1]
    (x0, y0), (x1, y1) = puntos
    t = (h_d - x0) / (x1 - x0)
    return y0 + t * (y1 - y0)
