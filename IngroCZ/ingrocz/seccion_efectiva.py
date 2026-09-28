"""
Sección EFECTIVA en flexión — orquestador iterativo de Bloque 2.

CIRSOC 303-2009, art. C.3.1.1, Procedimiento I: "Cuando se alcanza la
fluencia en el elemento comprimido, f = Fy". Aplica B.4.2 (ala comprimida +
su labio) y B.2.3 (alma con tensión linealmente variable) a un perfil C/Z
real, y arma las propiedades de la SECCIÓN EFECTIVA con el mismo motor de
integración de Bloque 1 (`geometria_seccion.propiedades_desde_segmentos`).

Por qué hace falta ITERAR (y qué NO itera):
  - El ala y el labio COMPRIMIDOS: f=Fy queda FIJO por el Procedimiento I.
    B.4.2 se calcula UNA sola vez, sin iterar.
  - El ala y el labio TRACCIONADOS: el acero no abolla a tracción -> quedan
    siempre 100% efectivos (geometría bruta, sin reducir).
  - El ALMA (B.2.3): sus anchos efectivos be1/be2 dependen de las tensiones
    f1 (borde comprimido) y f2 (borde traccionado) EN LA SECCIÓN EFECTIVA
    (Figura B.2-2) — es decir, dependen de dónde cae el eje neutro de la
    sección ya reducida. Pero el eje neutro depende a su vez de cómo se
    reduce el propio alma. Por eso se itera: se arranca con el alma sin
    reducir, se calcula el eje neutro, se recalculan f1/f2 y los be1/be2
    del alma, se reconstruye la sección y se repite hasta que el eje
    neutro (baricentro y) deja de moverse.

Convención geométrica (ver `geometria_seccion.tramos_perfil`): las esquinas
(arcos) NUNCA se reducen (B.1.1 excluye las esquinas del ancho plano b) —
se mantienen siempre como en la sección bruta, en cualquier iteración.
"""

from __future__ import annotations
import math
from dataclasses import dataclass

from .dominio import PerfilCZ, Acero, PropiedadesBrutas
from .geometria_seccion import (
    tramos_perfil, propiedades_desde_segmentos, reflejo_canal_b, reflejo_canal_b_tubo,
)
from .ancho_efectivo import ancho_efectivo_b42, anchos_efectivos_alma_b23


@dataclass(frozen=True)
class ResultadoSeccionEfectiva:
    """Resultado de `propiedades_efectivas_flexion`."""
    propiedades: PropiedadesBrutas   # de la sección EFECTIVA (mismo formato que Bloque 1)
    lado_comprimido: str             # "superior" | "inferior"
    iteraciones: int
    convergio: bool
    segmentos: list                  # segmentos (p1,p2) que arman la sección efectiva final -- útil para graficar
    be_ala: float                    # ancho efectivo total del ala comprimida
    ds_labio: float                  # ancho efectivo reducido del labio comprimido
    be1_alma: float
    be2_alma: float
    hc_alma: float                   # altura comprimida del alma (última iteración)
    f1_alma: float
    f2_alma: float


def _punto_a_distancia(tramo: list[tuple[float, float]], desde_inicio: bool, distancia: float) -> tuple[float, float]:
    """
    Punto sobre un tramo RECTO (lista [inicio, fin]), a `distancia` medida
    desde el extremo indicado (desde_inicio=True: desde tramo[0]).
    La distancia se acota a [0, L] del tramo (no se puede salir del tramo).
    """
    p0, p1 = tramo[0], tramo[-1]
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if not desde_inicio:
        p0, p1 = p1, p0
    frac = 0.0 if L == 0.0 else max(0.0, min(distancia, L)) / L
    return (p0[0] + frac * (p1[0] - p0[0]), p0[1] + frac * (p1[1] - p0[1]))


def _segmentos_arco(tramo: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return list(zip(tramo[:-1], tramo[1:]))


def propiedades_efectivas_flexion(
    perfil: PerfilCZ, lado_comprimido: str, tol: float = 1e-5, max_iter: int = 30,
    f_diseno: float | None = None,
) -> ResultadoSeccionEfectiva:
    """
    Propiedades de la sección EFECTIVA de un perfil C/Z en flexión respecto
    del eje fuerte, con el ala `lado_comprimido` ("superior" o "inferior")
    trabajando a compresión (la otra, a tracción). Ver nota en el proyecto:
    para pandeo lateral-torsional hay que evaluar SIEMPRE ambos sentidos
    (gravedad: ala superior comprimida; succión: ala inferior comprimida) —
    por eso esta función recibe el lado como parámetro en vez de asumirlo.

    f (tensión del ala comprimida) = `f_diseno` si se indica, o Fy del acero
    del perfil por defecto (Procedimiento I de C.3.1.1, "cuando se alcanza
    la fluencia en el elemento comprimido"). `f_diseno` existe para
    C.3.1.2.1 (pandeo lateral-torsional, `verif_ltb.py`), que exige la
    sección efectiva calculada a f=Fc (tensión crítica de LTB, siempre
    Fc<=Fy) en vez de a f=Fy — la reducción B.4.2 del ala/labio y la
    iteración del alma (B.2.3) son las MISMAS, solo cambia la tensión de
    referencia.
    """
    if lado_comprimido not in ("superior", "inferior"):
        raise ValueError("lado_comprimido debe ser 'superior' o 'inferior'")

    acero: Acero = perfil.acero
    Fy = f_diseno if f_diseno is not None else acero.Fy
    t = perfil.t
    tramos = tramos_perfil(perfil)

    comp_es_sup = lado_comprimido == "superior"
    ala_comp, labio_comp = ("ala_sup", "labio_sup") if comp_es_sup else ("ala_inf", "labio_inf")
    ala_trac, labio_trac = ("ala_inf", "labio_inf") if comp_es_sup else ("ala_sup", "labio_sup")
    B_comp = perfil.B if comp_es_sup else perfil.B2

    # --- Ala + labio comprimidos: f=Fy fijo, se calcula UNA sola vez -------
    b_ala_comp = math.hypot(*(a - b for a, b in zip(tramos[ala_comp][0], tramos[ala_comp][-1])))
    d_labio_comp = math.hypot(*(a - b for a, b in zip(tramos[labio_comp][0], tramos[labio_comp][-1])))
    r_ala = ancho_efectivo_b42(
        b=b_ala_comp, t=t, d=d_labio_comp, D=perfil.D, f=Fy, f3=Fy, E=acero.E, mu=acero.nu,
    )

    # Segmentos del ala comprimida: be1 junto al labio, be2 junto al alma.
    # ala_sup: [corner-labio_sup(inicio) -> corner-alma(fin)]  => be1 desde inicio, be2 desde fin.
    # ala_inf: [corner-alma(inicio) -> corner-labio_inf(fin)]  => be1 desde fin,   be2 desde inicio.
    tramo_ala_comp = tramos[ala_comp]
    if comp_es_sup:
        pt_be1 = _punto_a_distancia(tramo_ala_comp, desde_inicio=True, distancia=r_ala.be1)
        pt_be2 = _punto_a_distancia(tramo_ala_comp, desde_inicio=False, distancia=r_ala.be2)
        seg_ala_comp = [(tramo_ala_comp[0], pt_be1), (pt_be2, tramo_ala_comp[-1])]
    else:
        pt_be2 = _punto_a_distancia(tramo_ala_comp, desde_inicio=True, distancia=r_ala.be2)
        pt_be1 = _punto_a_distancia(tramo_ala_comp, desde_inicio=False, distancia=r_ala.be1)
        seg_ala_comp = [(tramo_ala_comp[0], pt_be2), (pt_be1, tramo_ala_comp[-1])]

    # Segmento del labio comprimido: ds medido desde el extremo APOYADO
    # (la esquina con el ala), el resto (hacia la punta libre) se descarta.
    # labio_sup: [punta(inicio) -> corner(fin)]  => apoyado = fin.
    # labio_inf: [corner(inicio) -> punta(fin)]  => apoyado = inicio.
    tramo_labio_comp = tramos[labio_comp]
    if comp_es_sup:
        pt_ds = _punto_a_distancia(tramo_labio_comp, desde_inicio=False, distancia=r_ala.ds)
        seg_labio_comp = [(pt_ds, tramo_labio_comp[-1])]
    else:
        pt_ds = _punto_a_distancia(tramo_labio_comp, desde_inicio=True, distancia=r_ala.ds)
        seg_labio_comp = [(tramo_labio_comp[0], pt_ds)]

    # --- Ala + labio traccionados: 100% efectivos, geometría bruta ---------
    seg_ala_trac = [(tramos[ala_trac][0], tramos[ala_trac][-1])]
    seg_labio_trac = [(tramos[labio_trac][0], tramos[labio_trac][-1])]

    # --- Arcos de esquina: nunca se reducen (B.1.1) -------------------------
    seg_arcos = (
        _segmentos_arco(tramos["arco1"]) + _segmentos_arco(tramos["arco2"])
        + _segmentos_arco(tramos["arco3"]) + _segmentos_arco(tramos["arco4"])
    )

    # --- Alma: geometría fija de sus extremos (corners) ---------------------
    tramo_alma = tramos["alma"]
    if comp_es_sup:
        corner_comp, corner_trac = tramo_alma[0], tramo_alma[-1]   # arriba, abajo
    else:
        corner_comp, corner_trac = tramo_alma[-1], tramo_alma[0]   # abajo, arriba
    b_alma = math.hypot(corner_trac[0] - corner_comp[0], corner_trac[1] - corner_comp[1])

    # Fibra extrema NOMINAL del lado comprimido, geometría bruta: fija, no
    # cambia en la iteración — es la referencia de f=Fy del Procedimiento I.
    # OJO: como el labio se pliega hacia ADENTRO del perfil (ver el fix de
    # `geometria_seccion.py`), su punta NO es necesariamente la fibra más
    # extrema — puede terminar más cerca del eje neutro que la propia ala.
    # Por eso se toma el máximo/mínimo entre los extremos del ala Y del
    # labio comprimidos, no la punta del labio a secas.
    candidatos_y = [tramo_ala_comp[0][1], tramo_ala_comp[-1][1],
                     tramo_labio_comp[0][1], tramo_labio_comp[-1][1]]
    y_extremo_comp = max(candidatos_y) if comp_es_sup else min(candidatos_y)

    # --- Iteración sobre el alma ---------------------------------------------
    y_na = 0.5 * (corner_comp[1] + corner_trac[1])   # arranque: alma sin reducir (estimación inicial)
    be1_alma = be2_alma = hc_alma = f1_alma = f2_alma = 0.0
    convergio = False
    iteracion = 0

    for iteracion in range(1, max_iter + 1):
        denom = y_extremo_comp - y_na
        f1_alma = Fy * (corner_comp[1] - y_na) / denom
        f2_alma = Fy * (corner_trac[1] - y_na) / denom
        f2_es_traccion = (f1_alma > 0) != (f2_alma > 0)

        r_alma = anchos_efectivos_alma_b23(
            b_alma=b_alma, t=t, f1=abs(f1_alma), f2=f2_alma,
            h0=perfil.H, b0=B_comp, E=acero.E, mu=acero.nu,
            f2_es_traccion=f2_es_traccion,
        )
        be1_alma, be2_alma = r_alma.be1, r_alma.be2
        hc_alma = abs(corner_comp[1] - y_na)   # altura comprimida real del alma (B.2.3: "porción comprimida")
        if be1_alma + be2_alma > hc_alma:
            be2_alma = max(hc_alma - be1_alma, 0.0)

        pt_be1_fin = _punto_a_distancia(tramo_alma, desde_inicio=(corner_comp == tramo_alma[0]), distancia=be1_alma)
        pt_hc = _punto_a_distancia(tramo_alma, desde_inicio=(corner_comp == tramo_alma[0]), distancia=hc_alma)
        pt_be2_ini = _punto_a_distancia(tramo_alma, desde_inicio=(corner_comp == tramo_alma[0]), distancia=hc_alma - be2_alma)

        seg_alma = [
            (corner_comp, pt_be1_fin),      # be1: junto al ala comprimida
            (pt_be2_ini, pt_hc),            # be2: junto al eje neutro (lado comprimido)
            (pt_hc, corner_trac),           # zona traccionada: 100% efectiva
        ]

        segmentos = seg_ala_comp + seg_labio_comp + seg_ala_trac + seg_labio_trac + seg_arcos + seg_alma
        propiedades = propiedades_desde_segmentos(segmentos, t)

        y_na_nuevo = propiedades.yg
        if abs(y_na_nuevo - y_na) < tol:
            y_na = y_na_nuevo
            convergio = True
            break
        y_na = y_na_nuevo

    return ResultadoSeccionEfectiva(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=iteracion, convergio=convergio, segmentos=segmentos,
        be_ala=r_ala.be, ds_labio=r_ala.ds,
        be1_alma=be1_alma, be2_alma=be2_alma, hc_alma=hc_alma,
        f1_alma=f1_alma, f2_alma=f2_alma,
    )


def propiedades_efectivas_flexion_espalda_espalda(
    perfil: PerfilCZ, lado_comprimido: str, separacion_almas: float = 0.0,
    tol: float = 1e-5, max_iter: int = 30, f_diseno: float | None = None,
) -> ResultadoSeccionEfectiva:
    """
    Sección EFECTIVA en flexión de la sección ARMADA "espalda con espalda"
    (dos perfiles idénticos a `perfil`, unidos alma con alma — ver
    `geometria_seccion.tramos_espalda_espalda`).

    Estrategia (nota de ingeniería): se calcula `propiedades_efectivas_flexion`
    UNA sola vez para el canal A (tratado como aislado, con su propia
    tensión de referencia `f_diseno`/Fy), se reflejan sus segmentos YA
    reducidos para obtener el canal B (misma transformación geométrica que
    `geometria_seccion.reflejo_canal_b`), y se combinan con
    `propiedades_desde_segmentos`. Es válido porque, en una sección
    doblemente simétrica con dos canales idénticos, ambos comparten la
    misma distancia a la fibra extrema y por lo tanto la misma tensión de
    referencia — el eje neutro de cada canal aislado coincide con el eje
    neutro de la sección combinada. Lo que NO se vuelve a iterar es el
    ancho efectivo del alma (B.2.3) sobre la sección YA combinada: cada
    alma se reduce con la distribución de tensión de SU PROPIO canal
    aislado, no con la de la sección conjunta — aproximación razonable acá
    porque, por la simetría, ambas distribuciones coinciden en la posición
    relativa del eje neutro; a validar si en algún caso de uso las almas no
    resultaran realmente equivalentes (p.ej. B2≠B en un Z anidable armado).
    """
    ef_A = propiedades_efectivas_flexion(
        perfil, lado_comprimido, tol=tol, max_iter=max_iter, f_diseno=f_diseno,
    )
    reflejar = reflejo_canal_b(perfil, separacion_almas)
    segmentos_B = [(reflejar(p1), reflejar(p2)) for p1, p2 in ef_A.segmentos]
    segmentos = ef_A.segmentos + segmentos_B
    propiedades = propiedades_desde_segmentos(segmentos, perfil.t)

    return ResultadoSeccionEfectiva(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=ef_A.iteraciones, convergio=ef_A.convergio, segmentos=segmentos,
        be_ala=ef_A.be_ala, ds_labio=ef_A.ds_labio,
        be1_alma=ef_A.be1_alma, be2_alma=ef_A.be2_alma, hc_alma=ef_A.hc_alma,
        f1_alma=ef_A.f1_alma, f2_alma=ef_A.f2_alma,
    )


# Ver `verif_ltb.ADVERTENCIA_TUBO`: motivo de por qué acá se reusa el mismo
# criterio de ancho efectivo del ala que en un perfil C aislado (borde libre
# atiesado por el labio) en vez del de una placa uniformemente comprimida
# entre DOS almas (AISI S100 B4, el caso real de un ala de tubo cerrado).
def propiedades_efectivas_flexion_tubo(
    perfil: PerfilCZ, lado_comprimido: str,
    tol: float = 1e-5, max_iter: int = 30, f_diseno: float | None = None,
) -> ResultadoSeccionEfectiva:
    """
    Sección EFECTIVA en flexión de la sección ARMADA "tubo" (dos perfiles C
    idénticos a `perfil`, enfrentados por las alas — ver
    `geometria_seccion.tramos_tubo`).

    Mismo patrón que `propiedades_efectivas_flexion_espalda_espalda`
    (calcular el canal A aislado y reflejarlo YA reducido para obtener el
    canal B, ver ese docstring para la justificación de por qué es válido
    en una sección doblemente simétrica de dos canales idénticos), pero
    reflejando con `reflejo_canal_b_tubo` (unión ala-con-ala) en vez de
    `reflejo_canal_b` (unión alma-con-alma).

    ADVERTENCIA (ver `verif_ltb.ADVERTENCIA_TUBO`): esto trata cada ala como
    un elemento atiesado de BORDE LIBRE (el labio), igual que en un C
    aislado — pero en el tubo real cada ala está soportada por las DOS
    almas (elemento atiesado entre dos almas, sin borde libre, AISI S100
    B4), que en general da un ancho efectivo MAYOR (menos conservador para
    la esbeltez del elemento, la placa entre dos apoyos pandea menos que
    con un borde libre). Tratarla como borde libre es del lado
    CONSERVADOR (subestima la capacidad, nunca la sobrestima) pero NO es la
    fórmula normativa correcta para este caso — validar contra AISI S100 B4
    antes de uso en producción.
    """
    ef_A = propiedades_efectivas_flexion(
        perfil, lado_comprimido, tol=tol, max_iter=max_iter, f_diseno=f_diseno,
    )
    reflejar = reflejo_canal_b_tubo(perfil)
    segmentos_B = [(reflejar(p1), reflejar(p2)) for p1, p2 in ef_A.segmentos]
    segmentos = ef_A.segmentos + segmentos_B
    propiedades = propiedades_desde_segmentos(segmentos, perfil.t)

    return ResultadoSeccionEfectiva(
        propiedades=propiedades, lado_comprimido=lado_comprimido,
        iteraciones=ef_A.iteraciones, convergio=ef_A.convergio, segmentos=segmentos,
        be_ala=ef_A.be_ala, ds_labio=ef_A.ds_labio,
        be1_alma=ef_A.be1_alma, be2_alma=ef_A.be2_alma, hc_alma=ef_A.hc_alma,
        f1_alma=ef_A.f1_alma, f2_alma=ef_A.f2_alma,
    )
