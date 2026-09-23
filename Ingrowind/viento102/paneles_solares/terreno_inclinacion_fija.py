"""Sistemas de paneles solares de inclinación fija montados sobre el
terreno (a nivel del suelo, estructuras rígidas -- no seguidores).

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.5.5, Arts. 4.5.5.1 a
4.5.5.4, Ecs. (4.5-8) a (4.5-12), Figs. 4.5-9 (geometría/notación) y
4.5-10 (coeficientes ESTÁTICOS de presión neta y momento) (págs.
Cap.4-113 a 118 y Cap.4-132/133 del PDF). Verificado leyendo el texto
completo del artículo y renderizando las Figs. 4.5-9/4.5-10 a 600 dpi.

--------------------------------------------------------------------
FUERA DE ALCANCE de este módulo: Fig. 4.5-11 (coeficientes DINÁMICOS
(GCgndinámico)/(GCgmdinámico), en función de la frecuencia reducida Ns
y ajustados por amortiguamiento -- requiere conocer la frecuencia
natural del sistema, un dato estructural que este proyecto no deriva
en ningún bloque, y la figura en sí es un conjunto de curvas
paramétricas en amortiguamiento, no una tabla simple). Por lo tanto
``calcular_fuerza_diseno``/``calcular_momento_diseno`` acá implementan
las Ecs. (4.5-8)/(4.5-9) usando SOLO el término estático de las Ecs.
(4.5-10)/(4.5-11) -- se documenta explícitamente como una
subestimación de Fn/Mc reales, no como el cálculo completo del
artículo. Se expone igualmente ``calcular_frecuencia_reducida`` (Ec.
4.5-12) porque es una fórmula cerrada simple, útil como paso previo
si en una sesión futura se aborda la Fig. 4.5-11.
--------------------------------------------------------------------
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..edificio_cr.coeficientes_presion_cr import gcp_multitramo_log


class ZonaPanelTerreno(Enum):
    """Fig. 4.5-9: Zona 1 = interior protegida; Zona 2 = perimetral
    (3 hileras de ancho en sentido transversal, Nota 3; ancho ``dp``
    en sentido longitudinal desde el borde de cada fila,
    ``dimension_dp``). La derivación de qué filas/paneles caen en cada
    zona para una planta real no está implementada (mismo criterio
    que el resto del proyecto para geometría derivada)."""

    ZONA_1 = "1"
    ZONA_2 = "2"


class BandaInclinacionTerreno(Enum):
    """Fig. 4.5-10: dos curvas según el ángulo omega entre el panel y
    el terreno (Nota 1: interpolación lineal para 5°<omega<15°, mismo
    patrón que la Fig. 4.5-7 del Art. 4.5.3)."""

    BAJA = "0<omega<=5"
    ALTA = "15<=omega<=60"


_GCGN_ESTATICO: dict[BandaInclinacionTerreno, dict[ZonaPanelTerreno, list[tuple[float, float]]]] = {
    BandaInclinacionTerreno.BAJA: {
        ZonaPanelTerreno.ZONA_1: [(1.0, 1.5), (1000.0, 0.8)],
        ZonaPanelTerreno.ZONA_2: [(1.0, 2.5), (1000.0, 1.5)],
    },
    BandaInclinacionTerreno.ALTA: {
        ZonaPanelTerreno.ZONA_1: [(1.0, 3.0), (1000.0, 1.0)],
        ZonaPanelTerreno.ZONA_2: [(1.0, 5.0), (1000.0, 1.5)],
    },
}
"""(GCgn_estático) por zona y banda de omega (Fig. 4.5-10, gráfico
superior), como magnitud -- Nota 2: el mismo valor se aplica con
signo +/- (presión y succión), sin par asimétrico. Plateau para
A<=1 m2, log-lineal hasta A=1000 m2, plateau más allá (mismo patrón
que ``gcp_multitramo_log`` de otros bloques)."""

_GCGM_ESTATICO: dict[BandaInclinacionTerreno, dict[ZonaPanelTerreno, list[tuple[float, float]]]] = {
    BandaInclinacionTerreno.BAJA: {
        ZonaPanelTerreno.ZONA_1: [(1.0, 0.20), (1000.0, 0.10)],
        ZonaPanelTerreno.ZONA_2: [(1.0, 0.30), (1000.0, 0.20)],
    },
    BandaInclinacionTerreno.ALTA: {
        ZonaPanelTerreno.ZONA_1: [(1.0, 0.45), (1000.0, 0.15)],
        ZonaPanelTerreno.ZONA_2: [(1.0, 0.70), (1000.0, 0.20)],
    },
}
"""(GCgm_estático) por zona y banda de omega (Fig. 4.5-10, gráfico
inferior), mismo patrón que ``_GCGN_ESTATICO`` (magnitud +/-, Nota 3:
momento respecto del centro del plano del panel, sobre la cuerda Lc)."""


def _interpolar_banda(
    tabla: dict[BandaInclinacionTerreno, dict[ZonaPanelTerreno, list[tuple[float, float]]]],
    zona: ZonaPanelTerreno,
    area_m2: float,
    omega: float,
) -> float:
    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    if not (0.0 <= omega <= 60.0):
        raise ValueError("omega debe estar en [0°, 60°] (Art. 4.5.5.1).")

    if omega <= 5.0:
        return gcp_multitramo_log(area_m2, tabla[BandaInclinacionTerreno.BAJA][zona])
    if omega >= 15.0:
        return gcp_multitramo_log(area_m2, tabla[BandaInclinacionTerreno.ALTA][zona])

    v_baja = gcp_multitramo_log(area_m2, tabla[BandaInclinacionTerreno.BAJA][zona])
    v_alta = gcp_multitramo_log(area_m2, tabla[BandaInclinacionTerreno.ALTA][zona])
    t = (omega - 5.0) / (15.0 - 5.0)
    return v_baja + t * (v_alta - v_baja)


def gcgn_estatico(zona: ZonaPanelTerreno, area_m2: float, omega: float) -> float:
    """(GCgn_estático): magnitud del coeficiente de presión neta
    estática (Fig. 4.5-10, gráfico superior)."""

    return _interpolar_banda(_GCGN_ESTATICO, zona, area_m2, omega)


def gcgm_estatico(zona: ZonaPanelTerreno, area_m2: float, omega: float) -> float:
    """(GCgm_estático): magnitud del coeficiente de momento estático
    respecto del centro del panel (Fig. 4.5-10, gráfico inferior)."""

    return _interpolar_banda(_GCGM_ESTATICO, zona, area_m2, omega)


@dataclass
class LimitesAplicabilidadPanelTerreno:
    """Límites geométricos del Art. 4.5.5.1 (notación de la Fig.
    4.5-9). Todas las longitudes en metros, omega en grados."""

    lc: float
    wg: float
    omega: float
    h: float
    s: float
    sp: float
    s_l: float
    s_t: float
    numero_filas: int


def es_aplicable(lims: LimitesAplicabilidadPanelTerreno) -> bool:
    """Verifica las 9 condiciones geométricas del Art. 4.5.5.1. No
    verifica las dos condiciones que este proyecto no deriva
    (longitud de cuerda igual en todas las filas; relación de área
    bloqueada por soportes <=8% en cualquier tramo de 4Lc) -- son
    condiciones de la instalación real, no calculables a partir de
    los parámetros de esta función."""

    l = lims
    if not (1.8 <= l.lc <= 4.4):
        return False
    if l.lc <= 0 or (l.wg / l.lc) < 7:
        return False
    if not (0.0 <= l.omega <= 60.0):
        return False
    if not (0.50 <= (l.h / l.lc) <= 0.80):
        return False
    if not (0.20 <= (l.lc / l.s) <= 0.60):
        return False
    if l.sp > 0.014 * l.lc:
        return False
    if l.s_l > 0.25 * l.lc:
        return False
    if l.s_t > 2.0 * l.s:
        return False
    if l.numero_filas < 3:
        return False
    return True


def dimension_dp(lc: float) -> float:
    """dp: distancia horizontal del borde de la Zona 1 al extremo de
    la fila (Fig. 4.5-9, Notación). dp = mín(4*Lc; 9 m)."""

    if lc <= 0:
        raise ValueError("lc debe ser positiva.")
    return min(4.0 * lc, 9.0)


def requiere_zona_2_en_todo_el_conjunto(lc: float, s: float, kzt: float) -> bool:
    """Dos condiciones del Art. 4.5.5.2 que fuerzan a usar los
    coeficientes de Zona 2 para TODAS las filas del conjunto, no solo
    el perímetro:

    1. 0,20 <= (Lc/S) < 0,25 (conjuntos muy compactos).
    2. Efectos topográficos significativos: Kzt (Ec. 1.8-1) > 1.
    """

    if lc <= 0 or s <= 0:
        raise ValueError("lc y s deben ser positivos.")
    if kzt <= 0:
        raise ValueError("kzt debe ser positivo.")
    razon = lc / s
    return (0.20 <= razon < 0.25) or (kzt > 1.0)


def calcular_frecuencia_reducida(n: float, lc: float, v: float) -> float:
    """Ns = n*Lc/V, Ec. (4.5-12). ``n`` = frecuencia natural más baja
    del modo de interés, en Hz; ``v`` = velocidad básica del viento,
    en m/s. Paso previo para seleccionar (GCgndinámico)/(GCgmdinámico)
    de la Fig. 4.5-11 -- NO implementada en este módulo (ver FLAG del
    docstring del módulo)."""

    if n <= 0 or lc <= 0 or v <= 0:
        raise ValueError("n, lc y v deben ser positivos.")
    return n * lc / v


def calcular_fuerza_diseno(qh: float, gcgn_est: float, area_m2: float) -> float:
    """Fn = qh*[+-(GCgn)]*A, Ec. (4.5-8), usando solo el término
    estático de la Ec. (4.5-10) -- ver FLAG del docstring del módulo:
    subestima Fn respecto del valor completo (que sumaría la
    componente dinámica de la Fig. 4.5-11, no implementada)."""

    if qh <= 0 or area_m2 <= 0:
        raise ValueError("qh y area_m2 deben ser positivos.")
    return qh * gcgn_est * area_m2


def calcular_momento_diseno(qh: float, gcgm_est: float, area_m2: float, lc: float) -> float:
    """Mc = qh*[+-(GCgm)]*A*Lc, Ec. (4.5-9), usando solo el término
    estático de la Ec. (4.5-11) -- misma salvedad que
    ``calcular_fuerza_diseno``."""

    if qh <= 0 or area_m2 <= 0 or lc <= 0:
        raise ValueError("qh, area_m2 y lc deben ser positivos.")
    return qh * gcgm_est * area_m2 * lc


def fuerza_horizontal_minima(fn_vertical: float) -> float:
    """Art. 4.5.5.3: el valor de diseño de la componente horizontal de
    Fn no será menor que 0,1 veces la componente vertical de Fn.
    Devuelve ese piso; el llamador decide si la horizontal calculada
    lo respeta o debe reemplazarse por este valor."""

    return 0.1 * abs(fn_vertical)
