"""Paneles solares de bajo perfil sobre techos planos, a dos o cuatro
aguas con inclinaciones <=7°, en edificios cerrados, parcialmente
cerrados o parcialmente abiertos de todas las alturas.

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.5.3, Ecs. (4.5-5) y
(4.5-6), Fig. 4.5-7 (págs. Cap.4-108 a 111 y Cap.4-129/130 del PDF).
Verificado leyendo el texto completo del artículo y renderizando la
Fig. 4.5-7 a 600 dpi.

Campo de aplicación (Art. 4.5.3, no validado por este módulo -- son
límites de instalación, no de cálculo): Lp<=2,10 m; omega<=35°;
h1<=0,65 m; h2<=1,25 m; huelgo>=6 mm entre paneles, con separación
entre huelgos<=2,1 m; distancia libre horizontal mínima entre los
paneles y el borde del techo = máx(2(h2-hpt); 1,25 m).

--------------------------------------------------------------------
Art. 5.11 (Cap. 5, C&R): "Las presiones de viento de diseño para
módulos y paneles solares ubicados en cubiertas [planas o a dos aguas
con inclinaciones <7°] se calculan de acuerdo con el artículo 4.5.3
para conjuntos que cumplan los requerimientos geométricos del
artículo 4.5.3." -- remite 100% a este módulo, sin coeficientes
propios (mismo patrón que el Art. 4.4.2 del Bloque Cartel-1: no hay
función nueva, solo este dispatch documentado).
--------------------------------------------------------------------

NOTA sobre la lectura de la Fig. 4.5-7 (curvas de (GCrn)nom): a
diferencia de las figuras log-x de otros bloques (silos, Figs.
5.10-2/3/4), acá el reglamento IMPRIME como texto los valores en los
2 quiebres de cada curva (recuadros punteados con las cifras exactas
junto a cada curva, ej. "0,50/0,45/0,35" en el quiebre de An=500 y
"0,15/0,10" en el extremo An=5000) -- no hizo falta pixel-conteo para
esos puntos, solo identificar a qué curva apunta cada acollador (se
verificó con zoom que el quiebre cae exactamente sobre la grilla
vertical de An=500 en las 6 curvas). El punto inicial (An<=1) SÍ se
leyó por inspección visual directa contra la grilla horizontal (cada
curva arranca exactamente sobre una línea de grilla, mayor o menor):
confirmado con zoom, no por pixel-conteo, porque coincide exacto con
grilla en los 6 casos.
"""

from __future__ import annotations

import math
from enum import Enum

from ..edificio_cr.coeficientes_presion_cr import CasosCpCR, gcp_multitramo_log


class ZonaPanelTecho(Enum):
    """Fig. 4.5-7, Planta del techo del edificio: Zona 1 = interior;
    Zona 2 = franja perimetral de ancho 2h; Zona 3 = esquinas,
    cuadrados de 2h x 2h. La derivación de estas franjas en la planta
    real del edificio no está implementada (mismo criterio que el
    resto del proyecto para geometría derivada): se recibe la zona ya
    identificada."""

    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_3 = "3"


class BandaInclinacionPanel(Enum):
    """Fig. 4.5-7: dos curvas de (GCrn)nom según el ángulo omega entre
    el panel y el techo (Nota 2: interpolación lineal permitida para
    5°<omega<15°, ver ``gcrn_nom``)."""

    BAJA = "0<=omega<=5"
    ALTA = "15<=omega<=35"


_GCRN_NOM: dict[BandaInclinacionPanel, dict[ZonaPanelTecho, list[tuple[float, float]]]] = {
    BandaInclinacionPanel.BAJA: {
        ZonaPanelTecho.ZONA_1: [(1.0, 1.5), (500.0, 0.35), (5000.0, 0.10)],
        ZonaPanelTecho.ZONA_2: [(1.0, 2.0), (500.0, 0.45), (5000.0, 0.10)],
        ZonaPanelTecho.ZONA_3: [(1.0, 2.3), (500.0, 0.50), (5000.0, 0.15)],
    },
    BandaInclinacionPanel.ALTA: {
        ZonaPanelTecho.ZONA_1: [(1.0, 2.0), (500.0, 0.56), (5000.0, 0.30)],
        ZonaPanelTecho.ZONA_2: [(1.0, 2.9), (500.0, 0.65), (5000.0, 0.40)],
        ZonaPanelTecho.ZONA_3: [(1.0, 3.5), (500.0, 0.80), (5000.0, 0.50)],
    },
}
"""(GCrn)nom por zona y banda de omega (Fig. 4.5-7), como magnitud
positiva -- Nota 1 de la figura: el mismo valor se aplica hacia (+) y
alejándose (-) de la superficie del panel (a diferencia de las
figuras de C&R de edificios, acá NO hay un par asimétrico
positivo/negativo tabulado aparte). Cada lista son los 3 puntos
impresos en la figura (An<=1, quiebre en An=500, extremo en
An=5000); interpolación log-lineal entre ellos, plateau fuera de ese
rango (``gcp_multitramo_log``, ya usado para el mismo patrón de curva
en otros bloques)."""


def gcrn_nom(zona: ZonaPanelTecho, an: float, omega: float) -> float:
    """(GCrn)nom: magnitud del coeficiente de presión neta nominal
    (Fig. 4.5-7), por zona, área de viento normalizada ``an`` y ángulo
    ``omega`` entre el panel y el techo, en grados.

    Interpolación lineal en omega para 5°<omega<15° (Nota 2). Fuera
    de 0°<=omega<=35° se levanta ValueError (fuera del campo de
    aplicación de la figura)."""

    if an <= 0:
        raise ValueError("an debe ser > 0.")
    if not (0.0 <= omega <= 35.0):
        raise ValueError("omega debe estar en [0°, 35°] (Art. 4.5.3).")

    if omega <= 5.0:
        return gcp_multitramo_log(an, _GCRN_NOM[BandaInclinacionPanel.BAJA][zona])
    if omega >= 15.0:
        return gcp_multitramo_log(an, _GCRN_NOM[BandaInclinacionPanel.ALTA][zona])

    v_baja = gcp_multitramo_log(an, _GCRN_NOM[BandaInclinacionPanel.BAJA][zona])
    v_alta = gcp_multitramo_log(an, _GCRN_NOM[BandaInclinacionPanel.ALTA][zona])
    t = (omega - 5.0) / (15.0 - 5.0)
    return v_baja + t * (v_alta - v_baja)


def area_viento_normalizada(area_m2: float, h: float, w_l: float, w_s: float) -> float:
    """An = A*(1000/[máx(Lb;4,5 m)]^2), Nota 3 de la Fig. 4.5-7.

    Lb = mín(0,4*sqrt(h*WL), h, WS). ``area_m2`` es el área de viento
    efectiva del elemento estructural del panel considerado.
    """

    if area_m2 <= 0 or h <= 0 or w_l <= 0 or w_s <= 0:
        raise ValueError("area_m2, h, w_l y w_s deben ser positivos.")
    lb = min(0.4 * math.sqrt(h * w_l), h, w_s)
    lb = max(lb, 4.5)
    return area_m2 * (1000.0 / lb**2)


def factor_altura_parapeto(hpt: float, h: float) -> float:
    """gamma_p = mín(1,2; 0,9 + hpt/h), Ec. (4.5-6)."""

    if hpt < 0 or h <= 0:
        raise ValueError("hpt debe ser >= 0 y h debe ser positiva.")
    return min(1.2, 0.9 + hpt / h)


def factor_longitud_cuerda(lp: float) -> float:
    """gamma_c = máx(0,6 + 0,06*Lp; 0,8), Ec. (4.5-6), tal como está
    impresa en el reglamento. Dentro del campo de aplicación del
    artículo (Lp<=2,10 m), 0,6+0,06*Lp no supera 0,726, por lo que
    gamma_c resulta 0,8 para cualquier Lp válido -- se implementa la
    fórmula completa igual (sin asumir el resultado) por si se usa
    con un Lp fuera de ese límite a criterio del usuario.

    Que el primer término nunca gobierne hace pensar en una errata de
    unidades, ver ``factor_longitud_cuerda_en_pies``."""

    if lp < 0:
        raise ValueError("lp debe ser >= 0.")
    return max(0.6 + 0.06 * lp, 0.8)


_PIES_POR_METRO = 1 / 0.3048


def factor_longitud_cuerda_en_pies(lp: float) -> float:
    """El mismo gamma_c con el 0,06 aplicado a Lp en PIES, como lo define
    ASCE 7-16 (Sec. 29.4.3), norma de origen del Art. 4.5.3. En metros
    equivale a 0,6 + 0,197*Lp y sí supera 0,8 para Lp > 1,02 m.

    NO es el valor del reglamento argentino: se usa solo para avisar
    cuánto cambiaría el resultado."""

    return factor_longitud_cuerda(lp * _PIES_POR_METRO)


def panel_expuesto(d0: float, h: float, h2: float, d1: float | None = None, d2: float | None = None) -> bool:
    """Un panel se define como expuesto (Art. 4.5.3) si d0>0,5h Y
    (d1>máx(4h2;1,25m) O d2>máx(4h2;1,25m)).

    ``d1``/``d2`` en ``None`` cuando esa distancia no está definida
    (p. ej. una fila simple de paneles no tiene "fila siguiente"): el
    comentario del artículo aclara que en ese caso corresponde tratar
    la condición como cumplida (todos los paneles de una fila simple
    pueden definirse como expuestos).

    **Cubre solo el criterio d0/d1/d2** (si el panel está en el borde
    de la fila/conjunto). NO cubre el segundo criterio que exige
    ``calcular_gcrn`` para aplicar gamma_E=1,5 -- que el panel esté
    además dentro de 1,5*Lp del borde expuesto de la fila (distancia
    en planta a lo largo de la fila). Ese segundo criterio es
    geometría derivada (posición del panel dentro de su fila) que este
    proyecto no deriva automáticamente -- ver
    ESTADO_PROYECTO.md sección 8 y el patrón usado en
    ``edificio_cr.zonificacion``/``cubierta_aislada.zonificacion_ca``
    para el mismo tipo de limitación. Quien ensambla el cálculo debe
    verificar AMBOS criterios antes de pasar ``expuesto=True`` a
    ``calcular_gcrn`` -- pasar solo el resultado de esta función es
    incompleto y puede sobreestimar la succión (resultado conservador,
    no inseguro, pero puede sobredimensionar paneles que no están
    realmente dentro de 1,5*Lp del borde)."""

    if h <= 0 or h2 < 0:
        raise ValueError("h debe ser positiva y h2 >= 0.")
    if d0 <= 0.5 * h:
        return False
    umbral = max(4.0 * h2, 1.25)
    cond1 = d1 is None or d1 > umbral
    cond2 = d2 is None or d2 > umbral
    return cond1 or cond2


def calcular_gcrn(
    zona: ZonaPanelTecho,
    an: float,
    omega: float,
    hpt: float,
    h: float,
    lp: float,
    expuesto: bool,
) -> CasosCpCR:
    """(GCrn) = gamma_p * gamma_c * gamma_E * (GCrn)nom, Ec. (4.5-6).

    Devuelve ambos casos de carga (Nota 1 de la Fig. 4.5-7): igual
    magnitud con signo +/-, salvo que gamma_E solo vale 1,5 en el
    caso de LEVANTAMIENTO (succión) cuando el panel está expuesto Y
    dentro de 1,5*Lp del borde expuesto de la fila -- en cualquier
    otro caso (paneles no expuestos, o carga hacia abajo) gamma_E=1,0.
    Por eso el resultado no es simplemente +/- del mismo número, a
    diferencia de lo que sugiere la Nota 1 en aislamiento.

    ``expuesto`` es responsabilidad de quien llama: DEBE reflejar
    ambos criterios (``panel_expuesto`` cubre solo el primero, d0/d1/d2
    -- ver su docstring para el criterio de distancia al borde que
    falta). Pasar acá el resultado crudo de ``panel_expuesto`` sin
    verificar el segundo criterio sobreestima gamma_E (conservador,
    no inseguro, pero puede sobredimensionar).
    """

    p = factor_altura_parapeto(hpt, h)
    c = factor_longitud_cuerda(lp)
    nom = gcrn_nom(zona, an, omega)
    e_levantamiento = 1.5 if expuesto else 1.0
    positivo = p * c * 1.0 * nom
    negativo = -(p * c * e_levantamiento * nom)
    return CasosCpCR(positivo=positivo, negativo=negativo)


def calcular_presion_panel(qh: float, gcrn: float) -> float:
    """p = qh*(GCrn), Ec. (4.5-5). ``qh`` evaluada a la altura media
    de cubierta h (Art. 1.13, exposición del Art. 1.7.3)."""

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * gcrn
