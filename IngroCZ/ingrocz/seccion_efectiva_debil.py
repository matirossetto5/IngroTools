"""
Sección EFECTIVA en flexión respecto del EJE DÉBIL (Iy) — orquestador
iterativo, análogo a `seccion_efectiva.py` (Bloque 2, eje fuerte) pero con
los roles de alma/alas/labios INVERTIDOS.

CIRSOC 303-2009 no da una figura ni un ejemplo explícito para este caso
(B.2.1/B.2.3/B.3.1 están redactados y ejemplificados pensando en el eje
fuerte). Este módulo extiende esos MISMOS artículos, generalizados, al eje
débil — lectura geométrica (ver `geometria_seccion.tramos_perfil`): el
alma y los DOS labios son, cada uno, tramos VERTICALES a x prácticamente
CONSTANTE (en el eje fuerte ese rol lo jugaba cada ALA, a y constante).
Girando la lectura 90°, alma/labio_sup/labio_inf pasan a ser los TRES
elementos candidatos a tensión UNIFORME, y las DOS alas (tramos
horizontales, x variando linealmente de punta a punta) pasan a ser los
elementos de tensión VARIABLE (B.2.3) — el rol que tenía el alma sola en
el eje fuerte.

Diferencia real con el eje fuerte, encontrada al implementar (no es una
generalización directa): en la C los DOS labios quedan del MISMO lado
(x máxima) y el alma sola del otro (x mínima) — la misma partición
"un lado / el otro lado" que ala_sup+labio_sup vs. ala_inf+labio_inf en
el eje fuerte. Pero en la Z (simetría PUNTUAL) el trazado con tortuga
pone los labios en los DOS EXTREMOS opuestos (uno a x máxima, el otro a
x mínima) y el ALMA queda en una posición INTERMEDIA — no en ningún
extremo. Por eso este módulo NO puede asumir "alma vs. labios" como una
partición fija de qué lado está comprimido: clasifica cada uno de los
tres candidatos (alma, labio_sup, labio_inf) de forma DINÁMICA, según el
signo de su propia tensión elástica en cada iteración (positivo =
comprimido -> se reduce con B.2.1 si es el alma o B.3.1 si es un labio;
negativo o cero = traccionado -> 100% efectivo), igual que ya hace
`seccion_efectiva.py` con f1/f2 del alma en el eje fuerte. El extremo
`lado_comprimido` ("izquierda"=x mínima | "derecha"=x máxima) solo fija
el signo de referencia (qué lado tiene f=+Fy); cuál candidato queda
exactamente en ese extremo lo decide la geometría real del perfil (C o
Z), no una regla fija por nombre de elemento.

Las ALAS (B.2.3) tampoco pueden asumir de antemano qué extremo (el de la
esquina con el alma, o el de la esquina con su labio) es el comprimido —
en la Z puede ser cualquiera de los dos según el ala. Se calculan las dos
tensiones de esquina y se ordenan (f1=la más comprimida, f2=la otra),
igual que exige el propio art. B.2.3 ("cuando f1 y f2 son de compresión,
f1 ≥ f2"). El parámetro `b0` de B.2.3 (ancho exterior del elemento
uniforme adyacente que queda del lado comprimido de ESA ala) se toma en
consecuencia: H (alma) o D (labio), según cuál esquina resultó ser f1.

Igual que en el eje fuerte (Procedimiento I, C.3.1.1): el elemento en el
extremo `x_extremo_comp` tiene f=Fy por construcción de la fórmula lineal
(no hace falta forzarlo aparte). Los arcos de esquina nunca se reducen
(B.1.1). Se itera sobre el baricentro x hasta que converge (las
reducciones de alma/labios/alas dependen de f, que depende de x_na, que
depende de cómo se reduce todo lo demás).
"""

from __future__ import annotations
import math
from dataclasses import dataclass

from .dominio import PerfilCZ, Acero, PropiedadesBrutas
from .geometria_seccion import (
    tramos_perfil, propiedades_desde_segmentos, reflejo_canal_b, reflejo_canal_b_tubo,
)
from .ancho_efectivo import ancho_efectivo_b21, ancho_efectivo_b31, anchos_efectivos_alma_b23
from .seccion_efectiva import _punto_a_distancia, _segmentos_arco


@dataclass(frozen=True)
class ResultadoSeccionEfectivaDebil:
    """Resultado de `propiedades_efectivas_flexion_debil`."""
    propiedades: PropiedadesBrutas   # de la sección EFECTIVA (mismo formato que Bloque 1)
    lado_comprimido: str             # "izquierda" (x mínima) | "derecha" (x máxima)
    iteraciones: int
    convergio: bool
    segmentos: list
    f_alma: float             # tensión elástica del alma (>0 comprimida, reducida vía B.2.1)
    f_labio_sup: float
    f_labio_inf: float
    be1_ala_sup: float
    be2_ala_sup: float
    be1_ala_inf: float
    be2_ala_inf: float
    f1_ala_sup: float
    f2_ala_sup: float
    f1_ala_inf: float
    f2_ala_inf: float


def _f_en_x(x: float, x_na: float, x_extremo_comp: float, Fy: float) -> float:
    """Tensión lineal en un punto de coordenada x, forzando f=+Fy en
    `x_extremo_comp` (Procedimiento I, C.3.1.1) y f<0 (tracción) del otro
    lado del eje neutro — misma lógica que `f1_alma`/`f2_alma` de
    `seccion_efectiva.py`, girada a x."""
    return Fy * (x - x_na) / (x_extremo_comp - x_na)


def _reducir_elemento_uniforme(tramo, x, f, t, E, mu, rigidizado: bool):
    """
    Reduce un elemento a tensión UNIFORME (alma: `rigidizado=True`, B.2.1
    k=4; labio: `rigidizado=False`, B.3.1 k=0,43) si está comprimido
    (f>0); si está traccionado (f<=0) lo devuelve 100% efectivo. Devuelve
    (segmento_lista, be_o_None).

    El alma (rigidizada) reparte be/2 en cada borde longitudinal (Figura
    B.2-1: hueco al medio). El labio (no rigidizado, un borde libre —
    ver `tramos_perfil`) reduce desde la punta libre hacia el borde
    apoyado, igual que en `seccion_efectiva.py`.
    """
    if f <= 0.0:
        return [(tramo[0], tramo[-1])], None

    b = math.hypot(tramo[-1][0] - tramo[0][0], tramo[-1][1] - tramo[0][1])
    if rigidizado:
        r = ancho_efectivo_b21(b=b, t=t, f=f, k=4.0, E=E, mu=mu)
        mitad = r.be / 2.0
        pt1 = _punto_a_distancia(tramo, desde_inicio=True, distancia=mitad)
        pt2 = _punto_a_distancia(tramo, desde_inicio=False, distancia=mitad)
        return [(tramo[0], pt1), (pt2, tramo[-1])], r.be
    else:
        r = ancho_efectivo_b31(b=b, t=t, f=f, E=E, mu=mu)
        return [(tramo[0], tramo[-1])], r.be   # colocado por el llamador (borde libre conocido)


def _reducir_ala_b23(
    tramo_ala: list[tuple[float, float]], x_na: float, x_extremo_comp: float, Fy: float,
    H_ext: float, B_propia: float, D_ext: float, t: float, E: float, mu: float,
):
    """
    Reduce UNA ala como elemento de tensión variable (B.2.3). No asume de
    antemano cuál esquina (la del lado del alma, o la del lado del labio)
    es la más comprimida — la Z puede tener cualquiera de las dos según
    el ala (ver encabezado del módulo); se calculan ambas tensiones y se
    ordenan f1 (más comprimida) / f2.
    """
    p_a, p_b = tramo_ala[0], tramo_ala[-1]   # p_a: esquina labio; p_b: esquina alma (ver tramos_perfil)
    f_a = _f_en_x(p_a[0], x_na, x_extremo_comp, Fy)
    f_b = _f_en_x(p_b[0], x_na, x_extremo_comp, Fy)

    if f_a >= f_b:
        p_f1, p_f2, f1, f2, b0 = p_a, p_b, f_a, f_b, D_ext   # f1 del lado del labio
    else:
        p_f1, p_f2, f1, f2, b0 = p_b, p_a, f_b, f_a, H_ext   # f1 del lado del alma
    extremo_f1_es_inicio = (p_f1 is p_a)
    b_ala = math.hypot(p_b[0] - p_a[0], p_b[1] - p_a[1])

    if f1 <= 0.0:
        # Toda el ala queda del lado TRACCIONADO (posible en la Z asimétrica,
        # donde el alma queda intermedia -- ver encabezado del módulo):
        # el acero no abolla a tracción, 100% efectiva, sin pasar por B.2.3.
        return [(tramo_ala[0], tramo_ala[-1])], b_ala, 0.0, f1, f2

    f2_es_traccion = (f1 > 0) != (f2 > 0)

    r = anchos_efectivos_alma_b23(
        b_alma=b_ala, t=t, f1=abs(f1), f2=f2, h0=B_propia, b0=b0, E=E, mu=mu,
        f2_es_traccion=f2_es_traccion,
    )
    be1, be2 = r.be1, r.be2

    hc = abs(p_f1[0] - x_na)
    if be1 + be2 > hc:
        be2 = max(hc - be1, 0.0)

    pt_be1_fin = _punto_a_distancia(tramo_ala, desde_inicio=extremo_f1_es_inicio, distancia=be1)
    pt_hc = _punto_a_distancia(tramo_ala, desde_inicio=extremo_f1_es_inicio, distancia=hc)
    pt_be2_ini = _punto_a_distancia(tramo_ala, desde_inicio=extremo_f1_es_inicio, distancia=hc - be2)

    segmento = [(p_f1, pt_be1_fin), (pt_be2_ini, pt_hc), (pt_hc, p_f2)]
    return segmento, be1, be2, f1, f2


def propiedades_efectivas_flexion_debil(
    perfil: PerfilCZ, lado_comprimido: str, tol: float = 1e-5, max_iter: int = 30,
    f_diseno: float | None = None,
) -> ResultadoSeccionEfectivaDebil:
    """
    Propiedades de la sección EFECTIVA de un perfil C/Z en flexión respecto
    del eje DÉBIL, con el lado `lado_comprimido` ("izquierda"=x mínima o
    "derecha"=x máxima) en compresión. Ver el encabezado del módulo para
    la correspondencia de elementos y por qué la clasificación de
    alma/labios es dinámica (no fija) a diferencia del eje fuerte.

    `f_diseno`: igual que en `seccion_efectiva.propiedades_efectivas_flexion`
    (default: Fy del acero — Procedimiento I de C.3.1.1).
    """
    if lado_comprimido not in ("izquierda", "derecha"):
        raise ValueError("lado_comprimido debe ser 'izquierda' o 'derecha'")

    acero: Acero = perfil.acero
    Fy = f_diseno if f_diseno is not None else acero.Fy
    t = perfil.t
    tramos = tramos_perfil(perfil)

    tramo_alma = tramos["alma"]
    tramo_labio_sup = tramos["labio_sup"]
    tramo_labio_inf = tramos["labio_inf"]
    tramo_ala_sup = tramos["ala_sup"]
    tramo_ala_inf = tramos["ala_inf"]

    seg_arcos = (
        _segmentos_arco(tramos["arco1"]) + _segmentos_arco(tramos["arco2"])
        + _segmentos_arco(tramos["arco3"]) + _segmentos_arco(tramos["arco4"])
    )

    x_alma = tramo_alma[0][0]
    candidatos_x = [x_alma, tramo_labio_sup[0][0], tramo_labio_sup[-1][0],
                     tramo_labio_inf[0][0], tramo_labio_inf[-1][0]]
    x_extremo_comp = max(candidatos_x) if lado_comprimido == "derecha" else min(candidatos_x)

    x_na = sum(candidatos_x) / len(candidatos_x)   # arranque: promedio simple de referencias
    convergio = False
    iteracion = 0
    f_alma = f_labio_sup = f_labio_inf = 0.0
    be1_sup = be2_sup = f1_sup = f2_sup = 0.0
    be1_inf = be2_inf = f1_inf = f2_inf = 0.0

    for iteracion in range(1, max_iter + 1):
        f_alma = _f_en_x(x_alma, x_na, x_extremo_comp, Fy)
        f_labio_sup = _f_en_x(tramo_labio_sup[-1][0], x_na, x_extremo_comp, Fy)   # esquina con ala
        f_labio_inf = _f_en_x(tramo_labio_inf[0][0], x_na, x_extremo_comp, Fy)    # esquina con ala

        seg_alma, _ = _reducir_elemento_uniforme(tramo_alma, x_alma, f_alma, t, acero.E, acero.nu, rigidizado=True)

        if f_labio_sup > 0.0:
            b_ls = math.hypot(tramo_labio_sup[-1][0] - tramo_labio_sup[0][0],
                               tramo_labio_sup[-1][1] - tramo_labio_sup[0][1])
            be_ls = ancho_efectivo_b31(b=b_ls, t=t, f=f_labio_sup, E=acero.E, mu=acero.nu).be
            # borde libre = la punta (inicio); borde apoyado = esquina con ala (fin) -> reduce desde el fin.
            pt = _punto_a_distancia(tramo_labio_sup, desde_inicio=False, distancia=be_ls)
            seg_labio_sup = [(pt, tramo_labio_sup[-1])]
        else:
            seg_labio_sup = [(tramo_labio_sup[0], tramo_labio_sup[-1])]

        if f_labio_inf > 0.0:
            b_li = math.hypot(tramo_labio_inf[-1][0] - tramo_labio_inf[0][0],
                               tramo_labio_inf[-1][1] - tramo_labio_inf[0][1])
            be_li = ancho_efectivo_b31(b=b_li, t=t, f=f_labio_inf, E=acero.E, mu=acero.nu).be
            pt = _punto_a_distancia(tramo_labio_inf, desde_inicio=True, distancia=be_li)
            seg_labio_inf = [(tramo_labio_inf[0], pt)]
        else:
            seg_labio_inf = [(tramo_labio_inf[0], tramo_labio_inf[-1])]

        seg_ala_sup, be1_sup, be2_sup, f1_sup, f2_sup = _reducir_ala_b23(
            tramo_ala_sup, x_na, x_extremo_comp, Fy,
            H_ext=perfil.H, B_propia=perfil.B, D_ext=perfil.D, t=t, E=acero.E, mu=acero.nu,
        )
        seg_ala_inf, be1_inf, be2_inf, f1_inf, f2_inf = _reducir_ala_b23(
            tramo_ala_inf, x_na, x_extremo_comp, Fy,
            H_ext=perfil.H, B_propia=perfil.B2, D_ext=perfil.D, t=t, E=acero.E, mu=acero.nu,
        )

        segmentos = (seg_alma + seg_labio_sup + seg_labio_inf + seg_arcos
                     + seg_ala_sup + seg_ala_inf)
        propiedades = propiedades_desde_segmentos(segmentos, t)

        x_na_nuevo = propiedades.xg
        if abs(x_na_nuevo - x_na) < tol:
            x_na = x_na_nuevo
            convergio = True
            break
        x_na = x_na_nuevo

    return ResultadoSeccionEfectivaDebil(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=iteracion, convergio=convergio, segmentos=segmentos,
        f_alma=f_alma, f_labio_sup=f_labio_sup, f_labio_inf=f_labio_inf,
        be1_ala_sup=be1_sup, be2_ala_sup=be2_sup,
        be1_ala_inf=be1_inf, be2_ala_inf=be2_inf,
        f1_ala_sup=f1_sup, f2_ala_sup=f2_sup,
        f1_ala_inf=f1_inf, f2_ala_inf=f2_inf,
    )


def propiedades_efectivas_flexion_debil_espalda_espalda(
    perfil: PerfilCZ, lado_comprimido: str, separacion_almas: float = 0.0,
    tol: float = 1e-5, max_iter: int = 30, f_diseno: float | None = None,
) -> ResultadoSeccionEfectivaDebil:
    """
    Sección EFECTIVA en flexión respecto del EJE DÉBIL de la sección
    ARMADA "espalda con espalda" (ver `geometria_seccion.tramos_espalda_espalda`).
    Misma estrategia que
    `seccion_efectiva.propiedades_efectivas_flexion_espalda_espalda`: se
    calcula la sección efectiva UNA sola vez para el canal A (aislado, con
    su propia geometría y tensión de referencia), se reflejan sus
    segmentos YA reducidos (misma transformación que
    `geometria_seccion.reflejo_canal_b`) para obtener el canal B, y se
    combinan con `propiedades_desde_segmentos`.
    """
    ef_A = propiedades_efectivas_flexion_debil(
        perfil, lado_comprimido, tol=tol, max_iter=max_iter, f_diseno=f_diseno,
    )
    reflejar = reflejo_canal_b(perfil, separacion_almas)
    segmentos_B = [(reflejar(p1), reflejar(p2)) for p1, p2 in ef_A.segmentos]
    segmentos = ef_A.segmentos + segmentos_B
    propiedades = propiedades_desde_segmentos(segmentos, perfil.t)

    return ResultadoSeccionEfectivaDebil(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=ef_A.iteraciones, convergio=ef_A.convergio, segmentos=segmentos,
        f_alma=ef_A.f_alma, f_labio_sup=ef_A.f_labio_sup, f_labio_inf=ef_A.f_labio_inf,
        be1_ala_sup=ef_A.be1_ala_sup, be2_ala_sup=ef_A.be2_ala_sup,
        be1_ala_inf=ef_A.be1_ala_inf, be2_ala_inf=ef_A.be2_ala_inf,
        f1_ala_sup=ef_A.f1_ala_sup, f2_ala_sup=ef_A.f2_ala_sup,
        f1_ala_inf=ef_A.f1_ala_inf, f2_ala_inf=ef_A.f2_ala_inf,
    )


def propiedades_efectivas_flexion_debil_tubo(
    perfil: PerfilCZ, lado_comprimido: str,
    tol: float = 1e-5, max_iter: int = 30, f_diseno: float | None = None,
) -> ResultadoSeccionEfectivaDebil:
    """
    Sección EFECTIVA en flexión respecto del EJE DÉBIL de la sección ARMADA
    "tubo" (ver `geometria_seccion.tramos_tubo`). Misma estrategia que
    `propiedades_efectivas_flexion_debil_espalda_espalda`, reflejando con
    `reflejo_canal_b_tubo` (unión ala-con-ala) en vez de `reflejo_canal_b`
    (unión alma-con-alma) — ver `seccion_efectiva.propiedades_efectivas_flexion_tubo`
    y `verif_ltb.ADVERTENCIA_TUBO` para las mismas salvedades de aproximación.
    """
    ef_A = propiedades_efectivas_flexion_debil(
        perfil, lado_comprimido, tol=tol, max_iter=max_iter, f_diseno=f_diseno,
    )
    reflejar = reflejo_canal_b_tubo(perfil)
    segmentos_B = [(reflejar(p1), reflejar(p2)) for p1, p2 in ef_A.segmentos]
    segmentos = ef_A.segmentos + segmentos_B
    propiedades = propiedades_desde_segmentos(segmentos, perfil.t)

    return ResultadoSeccionEfectivaDebil(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=ef_A.iteraciones, convergio=ef_A.convergio, segmentos=segmentos,
        f_alma=ef_A.f_alma, f_labio_sup=ef_A.f_labio_sup, f_labio_inf=ef_A.f_labio_inf,
        be1_ala_sup=ef_A.be1_ala_sup, be2_ala_sup=ef_A.be2_ala_sup,
        be1_ala_inf=ef_A.be1_ala_inf, be2_ala_inf=ef_A.be2_ala_inf,
        f1_ala_sup=ef_A.f1_ala_sup, f2_ala_sup=ef_A.f2_ala_sup,
        f1_ala_inf=ef_A.f1_ala_inf, f2_ala_inf=ef_A.f2_ala_inf,
    )
