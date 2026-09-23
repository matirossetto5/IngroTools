"""
Validación de la sección ARMADA "espalda con espalda" (dos perfiles
idénticos, unidos alma con alma, formando una I) — geometría bruta.

Estrategia: la sección combinada es geométricamente dos copias
CONGRUENTES (isometría: reflexión + traslación) del canal simple.

  - A, longitud de línea media e Ix (inercia respecto del eje HORIZONTAL)
    dan EXACTAMENTE el doble del canal simple, sin importar la geometría:
    la reflexión es sobre una recta VERTICAL (x=x_alma), así que no cambia
    ninguna coordenada y (Ix depende solo de distancias verticales) — es
    una propiedad exacta, no una aproximación.
  - Iy (inercia respecto del eje VERTICAL) NO dobla en general: el
    baricentro del canal simple (xg) no coincide con la recta de reflexión
    (x_alma) salvo en un perfil puntualmente simétrico (Z) — para el resto
    (C) hace falta el término de Steiner. Se verifica contra la fórmula
    exacta con teorema de Steiner, no contra "el doble" a secas.
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.geometria_seccion import (
    propiedades_brutas, propiedades_brutas_espalda_espalda, tramos_espalda_espalda,
)

ACERO = Acero(Fy=23.0, Fu=41.0)


def _perfil(tipo="C"):
    return PerfilCZ(tipo=tipo, H=20.0, B=6.0, D=2.0, t=0.2, R=0.3, acero=ACERO)


def test_area_ix_y_longitud_exactamente_el_doble_separacion_cero():
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)
    assert math.isclose(comb.longitud_linea_media, 2.0 * simple.longitud_linea_media, rel_tol=1e-9)


def test_area_e_ix_exactamente_el_doble_con_separacion():
    """La propiedad de "doble exacto" (A, Ix) vale para CUALQUIER separación
    entre almas: sigue siendo la unión de dos copias congruentes del canal,
    reflejadas sobre una recta vertical (no cambia ninguna coordenada y)."""
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=1.5)
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)


def test_Iy_perfil_C_via_steiner():
    """Para un perfil C (NO puntualmente simétrico), Iy de la sección
    combinada NO es simplemente 2×Iy_simple: hace falta el término de
    Steiner porque el baricentro del canal simple no cae sobre la recta
    de reflexión (x_alma). Se verifica contra la fórmula exacta:
        Iy_comb = 2·[Iy_simple + A_simple·(xg_simple - x_alma)²]
    (cada canal, visto desde el baricentro COMBINADO en x=x_alma)."""
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    tramos = tramos_espalda_espalda(p, separacion_almas=0.0)
    x_alma = tramos["A_alma"][0][0]

    d = simple.xg - x_alma
    Iy_esperado = 2.0 * (simple.Iy + simple.area * d * d)
    assert math.isclose(comb.Iy, Iy_esperado, rel_tol=1e-9)
    # Y, como corolario, NO es igual al doble ingenuo (a menos que d=0):
    assert not math.isclose(comb.Iy, 2.0 * simple.Iy, rel_tol=1e-3)


def test_Iy_perfil_Z_puntualmente_simetrico_si_dobla_exacto():
    """La Z SÍ es puntualmente simétrica: por esa simetría, el baricentro
    del canal simple coincide exactamente con la recta del alma
    (x_alma) — el término de Steiner de arriba se anula (d=0) y el doble
    ingenuo vuelve a ser exacto. Caso particular, no la regla general."""
    p = _perfil("Z")
    simple = propiedades_brutas(p)
    tramos = tramos_espalda_espalda(p, separacion_almas=0.0)
    x_alma = tramos["A_alma"][0][0]
    assert math.isclose(simple.xg, x_alma, abs_tol=1e-9)

    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(comb.Iy, 2.0 * simple.Iy, rel_tol=1e-9)


def test_seccion_doblemente_simetrica_perfil_C():
    """Con separacion_almas=0, la sección combinada es simétrica respecto
    de AMBOS ejes baricéntricos: Ixy=0 y el baricentro cae exactamente en
    el plano de contacto de las almas (equidistante de ambos canales)."""
    p = _perfil("C")
    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(comb.Ixy, 0.0, abs_tol=1e-6)


def test_funciona_tambien_para_perfil_Z():
    """El armado espalda-con-espalda no asume perfil C: debe funcionar
    igual (mismo doble exacto de A/Ix) para un canal Z — Iy se verifica
    aparte en `test_Iy_perfil_Z_puntualmente_simetrico_si_dobla_exacto`."""
    p = _perfil("Z")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)


def test_almas_coinciden_en_separacion_cero():
    """Con separacion_almas=0 (contacto directo), las almas de ambos
    canales deben caer EXACTAMENTE en la misma recta — condición necesaria
    para que el grafo de `torsion_seccion` quede conexo (ver esa suite)."""
    p = _perfil("C")
    tramos = tramos_espalda_espalda(p, separacion_almas=0.0)
    (ax1, ay1), (ax2, ay2) = tramos["A_alma"]
    (bx1, by1), (bx2, by2) = tramos["B_alma"]
    assert math.isclose(ax1, bx1, abs_tol=1e-9)
    assert math.isclose(ax2, bx2, abs_tol=1e-9)
    assert math.isclose(ay1, by1, abs_tol=1e-9)
    assert math.isclose(ay2, by2, abs_tol=1e-9)


def test_separacion_desplaza_alma_b():
    p = _perfil("C")
    tramos0 = tramos_espalda_espalda(p, separacion_almas=0.0)
    tramos1 = tramos_espalda_espalda(p, separacion_almas=2.0)
    x_B_sep0 = tramos0["B_alma"][0][0]
    x_B_sep2 = tramos1["B_alma"][0][0]
    assert math.isclose(x_B_sep2 - x_B_sep0, 2.0, abs_tol=1e-9)
