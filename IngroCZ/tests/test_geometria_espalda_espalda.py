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
    (x_alma) y hace falta el término de Steiner. Se verifica contra la
    fórmula exacta, no contra "el doble" a secas.
"""

import math

import pytest

from ingrocz.dominio import Acero, ConfiguracionArmado, PerfilCZ, TipoArmado
from ingrocz.geometria_seccion import (
    polilineas_seccion,
    propiedades_brutas,
    reflejo_segundo_perfil,
    tramos_perfil,
)

ACERO = Acero(Fy=23.0, Fu=41.0)


def _perfil(tipo="C"):
    return PerfilCZ(tipo=tipo, H=20.0, B=6.0, D=2.0, t=0.2, R=0.3, acero=ACERO)


def _armado(separacion_almas=0.0):
    return ConfiguracionArmado(TipoArmado.ESPALDA_ESPALDA, separacion_almas)


def _almas(p, separacion_almas=0.0):
    """Extremos del alma del perfil y del alma de su reflejo."""
    alma = tramos_perfil(p)["alma"]
    reflejar = reflejo_segundo_perfil(p, _armado(separacion_almas))
    return alma, [reflejar(punto) for punto in alma]


def test_area_ix_y_longitud_exactamente_el_doble_separacion_cero():
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas(p, _armado(0.0))
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)
    assert math.isclose(comb.longitud_linea_media, 2.0 * simple.longitud_linea_media, rel_tol=1e-9)


def test_area_e_ix_exactamente_el_doble_con_separacion():
    """La propiedad de "doble exacto" (A, Ix) vale para CUALQUIER separación
    entre almas: sigue siendo la unión de dos copias congruentes del canal,
    reflejadas sobre una recta vertical (no cambia ninguna coordenada y)."""
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas(p, _armado(1.5))
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)


@pytest.mark.parametrize("separacion", [0.0, 0.5, 3.0])
def test_Iy_via_steiner(separacion):
    """Iy de la sección combinada NO es simplemente 2×Iy_simple: hace falta
    el término de Steiner. El baricentro combinado está a mitad de camino
    entre las dos almas, y el de cada canal del lado de sus alas:
        Iy_comb = 2·[Iy_simple + A_simple·(|xg_simple - x_alma| + s/2)²]
    Separar los perfiles AUMENTA Iy: si baja, se están superponiendo."""
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas(p, _armado(separacion))
    x_alma = _almas(p)[0][0][0]

    d = abs(simple.xg - x_alma) + separacion / 2.0
    Iy_esperado = 2.0 * (simple.Iy + simple.area * d * d)
    assert math.isclose(comb.Iy, Iy_esperado, rel_tol=1e-9)
    # Y, como corolario, NO es igual al doble ingenuo (a menos que d=0):
    assert not math.isclose(comb.Iy, 2.0 * simple.Iy, rel_tol=1e-3)


def test_seccion_doblemente_simetrica_perfil_C():
    """Con separacion_almas=0, la sección combinada es simétrica respecto
    de AMBOS ejes baricéntricos: Ixy=0 y el baricentro cae exactamente en
    el plano de contacto de las almas (equidistante de ambos canales)."""
    p = _perfil("C")
    comb = propiedades_brutas(p, _armado(0.0))
    assert math.isclose(comb.Ixy, 0.0, abs_tol=1e-6)


def test_con_perfiles_Z_no_se_puede_armar():
    """Un ala de cada Z atravesaría el alma del otro."""
    with pytest.raises(ValueError, match="perfiles C"):
        propiedades_brutas(_perfil("Z"), _armado(0.0))


def test_almas_coinciden_en_separacion_cero():
    """Con separacion_almas=0 (contacto directo), las almas de ambos
    canales deben caer EXACTAMENTE en la misma recta — condición necesaria
    para que el grafo de `torsion_seccion` quede conexo (ver esa suite)."""
    p = _perfil("C")
    alma_a, alma_b = _almas(p)
    for a, b in zip(alma_a, alma_b, strict=True):
        assert math.dist(a, b) < 1e-9


def test_con_separacion_los_perfiles_no_se_superponen():
    """Entre un perfil y el otro queda, justamente, la separación."""
    a, b = polilineas_seccion(_perfil("C"), _armado(2.0))
    xa, xb = [x for x, _ in a], [x for x, _ in b]
    hueco = max(min(xa) - max(xb), min(xb) - max(xa))
    assert math.isclose(hueco, 2.0, abs_tol=1e-9)
