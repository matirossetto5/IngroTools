"""
Validación de `seccion_efectiva_debil.propiedades_efectivas_flexion_debil`
(sección EFECTIVA en flexión respecto del eje DÉBIL, Iy).

A diferencia del eje fuerte (`test_seccion_efectiva.py`), acá NO hay una
simetría geométrica que relacione "izquierda" (alma comprimida) con
"derecha" (labios comprimidos) — ni en la C (simétrica solo respecto del
eje horizontal, no del vertical: el alma y los labios son geometrías
distintas) ni en la Z (la simetría PUNTUAL relaciona compresión
superior-izquierda con inferior-derecha simultáneamente, no izquierda con
derecha sola). Por eso la estrategia acá es de límites físicos + chequeos
algebraicos de consistencia (perfil simétrico B=B2 -> ala_sup y ala_inf
dan el mismo resultado; anidable B≠B2 -> dan distinto, igual que ya pasó
con Mn en el eje fuerte, ver `proyecto-ingrocz-correas` memoria).
"""

import os
import sys
import math
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.dominio import Acero
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.seccion_efectiva_debil import propiedades_efectivas_flexion_debil

ACERO = Acero(Fy=25.0, Fu=37.0)


def _perfil_c(ht, bt, dt, t):
    entry = next(e for e in CATALOGO_C if e.ht == ht and e.bt == bt and e.dt == dt and e.t == t)
    return entry.a_perfil_cz(ACERO)


def _perfil_z(D, Bi, Bj, d, t):
    entry = next(e for e in CATALOGO_Z if e.D == D and e.Bi == Bi and e.Bj == Bj and e.d == d and e.t == t)
    return entry.a_perfil_cz(ACERO)


def test_Iy_efectivo_nunca_supera_Iy_bruta():
    for ht, bt, dt, t in [(100, 50, 15, 2.0), (300, 80, 30, 2.0), (200, 60, 20, 1.6)]:
        perfil = _perfil_c(ht, bt, dt, t)
        bruta = propiedades_brutas(perfil)
        for lado in ("izquierda", "derecha"):
            r = propiedades_efectivas_flexion_debil(perfil, lado)
            assert r.propiedades.Iy <= bruta.Iy + 1e-9
            assert r.propiedades.area <= bruta.area + 1e-9


def test_perfil_robusto_casi_sin_reduccion():
    perfil = _perfil_c(60, 40, 15, 3.2)
    bruta = propiedades_brutas(perfil)
    for lado in ("izquierda", "derecha"):
        r = propiedades_efectivas_flexion_debil(perfil, lado)
        assert r.propiedades.Iy / bruta.Iy > 0.95


def test_converge_para_todo_el_catalogo_C():
    for entry in CATALOGO_C:
        perfil = entry.a_perfil_cz(ACERO)
        for lado in ("izquierda", "derecha"):
            r = propiedades_efectivas_flexion_debil(perfil, lado)
            assert r.convergio, f"{entry.nombre} ({lado}) no convergió en {r.iteraciones} iteraciones"


def test_converge_para_todo_el_catalogo_Z():
    for entry in CATALOGO_Z:
        perfil = entry.a_perfil_cz(ACERO)
        for lado in ("izquierda", "derecha"):
            r = propiedades_efectivas_flexion_debil(perfil, lado)
            assert r.convergio, f"{entry.nombre} ({lado}) no convergió en {r.iteraciones} iteraciones"


def test_C_simetrica_ala_sup_igual_ala_inf():
    # C: B2=B por construcción -> las dos alas tienen el mismo ancho plano
    # y la misma distancia al alma/labio -> deben reducirse IDÉNTICO.
    perfil = _perfil_c(200, 60, 20, 1.6)
    for lado in ("izquierda", "derecha"):
        r = propiedades_efectivas_flexion_debil(perfil, lado)
        assert math.isclose(r.be1_ala_sup, r.be1_ala_inf, rel_tol=1e-6)
        assert math.isclose(r.be2_ala_sup, r.be2_ala_inf, rel_tol=1e-6)
        assert math.isclose(r.f1_ala_sup, r.f1_ala_inf, rel_tol=1e-6)
        assert math.isclose(r.f2_ala_sup, r.f2_ala_inf, rel_tol=1e-6)


def test_Z_anidable_alas_dan_distinto():
    # Bi != Bj (anidable) -> las dos alas tienen distinto ancho plano ->
    # NO deben coincidir (igual hallazgo que ya documentó Mn en el eje
    # fuerte para el mismo tipo de perfil: la asimetría es real).
    perfil = _perfil_z(200, 80, 72, 25, 2.5)
    r = propiedades_efectivas_flexion_debil(perfil, "izquierda")
    assert not math.isclose(r.be1_ala_sup, r.be1_ala_inf, rel_tol=1e-3)


def test_C_alma_comprimida_solo_en_izquierda_labios_solo_en_derecha():
    # Perfil C: geometría "un lado vs. el otro" (alma en un extremo, los
    # dos labios juntos en el otro) -- caso simple donde SÍ se puede
    # afirmar de antemano quién está comprimido.
    perfil = _perfil_c(200, 60, 20, 1.6)
    r_izq = propiedades_efectivas_flexion_debil(perfil, "izquierda")
    assert r_izq.f_alma > 0
    assert r_izq.f_labio_sup <= 0 and r_izq.f_labio_inf <= 0

    r_der = propiedades_efectivas_flexion_debil(perfil, "derecha")
    assert r_der.f_alma <= 0
    assert r_der.f_labio_sup > 0 and r_der.f_labio_inf > 0


def test_Z_alma_queda_intermedia_un_labio_comprimido_otro_traccionado():
    # Hallazgo real de la implementación: en la Z (simetría puntual) los
    # labios quedan en los DOS extremos opuestos y el alma en una posición
    # INTERMEDIA -- su tensión queda MUY por debajo de Fy (cerca del eje
    # neutro), a diferencia de los dos labios, que sí llegan a f=Fy en el
    # extremo comprimido (uno de ellos) o a tracción franca (el otro).
    perfil = _perfil_z(200, 80, 72, 25, 2.5)
    acero = perfil.acero
    for lado in ("izquierda", "derecha"):
        r = propiedades_efectivas_flexion_debil(perfil, lado)
        assert abs(r.f_alma) < 0.2 * acero.Fy
        assert (r.f_labio_sup > 0) != (r.f_labio_inf > 0)   # un labio sí, el otro no
        assert max(r.f_labio_sup, r.f_labio_inf) == pytest.approx(acero.Fy, rel=1e-6)


def test_lado_comprimido_invalido_lanza_error():
    perfil = _perfil_c(100, 50, 15, 2.0)
    try:
        propiedades_efectivas_flexion_debil(perfil, "superior")
        assert False, "debería haber lanzado ValueError"
    except ValueError:
        pass


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"OK  {t.__name__}")
    print(f"\n{len(tests)} tests de sección efectiva débil pasaron.")
