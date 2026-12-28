"""
Validación de la sección ARMADA "tubo" (celda CERRADA: dos perfiles C
idénticos, enfrentados por las alas, ver `geometria_seccion.reflejo_segundo_perfil`).

Estrategia (misma lógica que `test_geometria_espalda_espalda.py`): la
sección combinada es la unión de dos copias CONGRUENTES del canal simple
(reflexión sobre una recta vertical), así que A,
longitud de línea media e Ix (inercia respecto del eje horizontal, que no
depende de x) dan exactamente el doble del canal simple — propiedad exacta,
no una aproximación. J, en cambio, NO es aditivo entre canales (fórmula de
Bredt sobre la celda cerrada, no St. Venant de sección abierta) — se
verifica contra la fórmula 4·Am²·t/p directamente.
"""

import math

import pytest

from ingrocz.dominio import Acero, ConfiguracionArmado, PerfilCZ, TipoArmado
from ingrocz.geometria_seccion import _celda_bredt_tubo, propiedades_brutas, reflejo_segundo_perfil, tramos_perfil
from ingrocz.torsion_seccion import propiedades_torsion

ACERO = Acero(Fy=23.0, Fu=41.0)
TUBO = ConfiguracionArmado(TipoArmado.TUBO)


def _perfil(tipo="C"):
    return PerfilCZ(tipo=tipo, H=20.0, B=6.0, D=2.0, t=0.2, R=0.3, acero=ACERO)


def test_tubo_rechaza_perfil_Z():
    with pytest.raises(ValueError):
        propiedades_brutas(_perfil("Z"), TUBO)


def test_area_ix_y_longitud_exactamente_el_doble():
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas(p, TUBO)
    assert math.isclose(comb.area, 2.0 * simple.area, rel_tol=1e-9)
    assert math.isclose(comb.Ix, 2.0 * simple.Ix, rel_tol=1e-9)
    assert math.isclose(comb.longitud_linea_media, 2.0 * simple.longitud_linea_media, rel_tol=1e-9)


def test_seccion_doblemente_simetrica():
    """El armado tubo es simétrico respecto de AMBOS ejes baricéntricos
    (cada canal ya es simétrico top/bottom, y la unión ala-con-ala agrega
    el segundo eje de simetría) — Ixy=0."""
    p = _perfil("C")
    comb = propiedades_brutas(p, TUBO)
    assert math.isclose(comb.Ixy, 0.0, abs_tol=1e-6)


def test_alas_coinciden_en_la_union():
    """Las alas de ambos canales deben quedar exactamente superpuestas en
    la esquina ala-labio (ahí se "cierra" la celda) — condición geométrica
    necesaria para que la idealización de celda cerrada tenga sentido."""
    p = _perfil("C")
    tramos, reflejar = tramos_perfil(p), reflejo_segundo_perfil(p, TUBO)
    for punto in (tramos["ala_sup"][0], tramos["ala_inf"][-1]):
        assert math.dist(punto, reflejar(punto)) < 1e-9


def test_J_bredt_formula_exacta():
    """J debe coincidir EXACTAMENTE con la fórmula de Bredt sobre la celda
    idealizada (`_celda_bredt_tubo`) — no con la fórmula de sección abierta
    (Σ(1/3·L·t³)), que subestimaría J por varios órdenes de magnitud."""
    p = _perfil("C")
    comb = propiedades_brutas(p, TUBO)
    Am, perimetro = _celda_bredt_tubo(p)
    J_esperado = 4.0 * Am ** 2 * p.t / perimetro
    assert math.isclose(comb.J, J_esperado, rel_tol=1e-9)


def test_J_tubo_muchisimo_mayor_que_seccion_abierta():
    """El punto central de todo el armado 'tubo': J de la celda cerrada
    debe ser órdenes de magnitud mayor que el J (St. Venant, sección
    abierta) de dos canales simples sueltos — es la propiedad física que
    justifica que la sección cerrada no gobierne por LTB."""
    p = _perfil("C")
    simple = propiedades_brutas(p)
    comb = propiedades_brutas(p, TUBO)
    assert comb.J > 100.0 * (2.0 * simple.J)


def test_torsion_tubo_centro_de_corte_en_el_baricentro():
    """Por ser doblemente simétrica, el centro de corte debe coincidir
    EXACTAMENTE con el baricentro (x0=y0=0) — no una aproximación numérica,
    resultado geométrico exacto para esta forma."""
    p = _perfil("C")
    torsion = propiedades_torsion(p, TUBO)
    assert torsion.x0 == 0.0
    assert torsion.y0 == 0.0


def test_torsion_tubo_Cw_nulo():
    """Aproximación estándar para secciones cerradas de pared delgada:
    torsión casi puramente uniforme (Saint-Venant), Cw≈0 — ver docstring de
    `torsion_seccion`."""
    p = _perfil("C")
    torsion = propiedades_torsion(p, TUBO)
    assert torsion.Cw == 0.0
