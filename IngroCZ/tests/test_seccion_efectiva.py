"""
Validación del orquestador iterativo de Bloque 2 — sección EFECTIVA en
flexión (`seccion_efectiva.propiedades_efectivas_flexion`).

Estrategia (no hay ejemplos oficiales CIRSOC, igual criterio que el resto
del proyecto): límites físicos + dos simetrías geométricas independientes
que el resultado numérico DEBE respetar si el álgebra está bien armada:

  1. Perfil C (simétrico respecto del eje horizontal): comprimir el ala
     superior o la inferior tiene que dar EXACTAMENTE el mismo resultado
     (son el mismo problema reflejado).
  2. Perfil Z (simetría PUNTUAL, incluso con B ≠ B2 -- anidable): comprimir
     el ala superior o la inferior también tiene que dar EXACTAMENTE el
     mismo resultado — es una rotación de 180° del mismo problema. Esto es
     una verificación fuerte porque involucra los dos "b0" distintos (B y
     B2) y aun así el álgebra tiene que converger al mismo Ix.
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.dominio import Acero
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.seccion_efectiva import propiedades_efectivas_flexion

ACERO = Acero(Fy=25.0, Fu=37.0)


def _perfil_c(ht, bt, dt, t):
    entry = next(e for e in CATALOGO_C if e.ht == ht and e.bt == bt and e.dt == dt and e.t == t)
    return entry.a_perfil_cz(ACERO)


def _perfil_z(D, Bi, Bj, d, t):
    entry = next(e for e in CATALOGO_Z if e.D == D and e.Bi == Bi and e.Bj == Bj and e.d == d and e.t == t)
    return entry.a_perfil_cz(ACERO)


def test_C_simetrica_superior_igual_inferior():
    perfil = _perfil_c(200, 60, 20, 1.6)
    r_sup = propiedades_efectivas_flexion(perfil, "superior")
    r_inf = propiedades_efectivas_flexion(perfil, "inferior")
    assert math.isclose(r_sup.propiedades.Ix, r_inf.propiedades.Ix, rel_tol=1e-6)
    assert math.isclose(r_sup.propiedades.area, r_inf.propiedades.area, rel_tol=1e-6)


def test_Z_anidable_simetria_puntual_superior_igual_inferior():
    # Bi=80 != Bj=72 (anidable) -- aun así, por simetría puntual de la Z,
    # comprimir arriba o abajo es el MISMO problema rotado 180°.
    perfil = _perfil_z(200, 80, 72, 25, 2.5)
    r_sup = propiedades_efectivas_flexion(perfil, "superior")
    r_inf = propiedades_efectivas_flexion(perfil, "inferior")
    assert math.isclose(r_sup.propiedades.Ix, r_inf.propiedades.Ix, rel_tol=1e-6)
    assert math.isclose(r_sup.propiedades.area, r_inf.propiedades.area, rel_tol=1e-6)


def test_Ix_efectivo_nunca_supera_Ix_bruta():
    for ht, bt, dt, t in [(100, 50, 15, 2.0), (300, 80, 30, 2.0), (200, 60, 20, 1.6)]:
        perfil = _perfil_c(ht, bt, dt, t)
        bruta = propiedades_brutas(perfil)
        for lado in ("superior", "inferior"):
            r = propiedades_efectivas_flexion(perfil, lado)
            assert r.propiedades.Ix <= bruta.Ix + 1e-9
            assert r.propiedades.area <= bruta.area + 1e-9


def test_perfil_robusto_casi_sin_reduccion():
    # Perfil chico y espeso (b/t bajo en todos los elementos) -> casi toda
    # la sección queda efectiva.
    perfil = _perfil_c(60, 40, 15, 3.2)
    bruta = propiedades_brutas(perfil)
    r = propiedades_efectivas_flexion(perfil, "superior")
    assert r.propiedades.Ix / bruta.Ix > 0.98


def test_converge_para_todo_el_catalogo_C():
    for entry in CATALOGO_C:
        perfil = entry.a_perfil_cz(ACERO)
        r = propiedades_efectivas_flexion(perfil, "superior")
        assert r.convergio, f"{entry.nombre} no convergió en {r.iteraciones} iteraciones"


def test_converge_para_todo_el_catalogo_Z():
    for entry in CATALOGO_Z:
        perfil = entry.a_perfil_cz(ACERO)
        r = propiedades_efectivas_flexion(perfil, "superior")
        assert r.convergio, f"{entry.nombre} no convergió en {r.iteraciones} iteraciones"


def test_be_ala_y_ds_labio_dentro_de_limites_geometricos():
    perfil = _perfil_c(300, 80, 30, 2.0)
    r = propiedades_efectivas_flexion(perfil, "superior")
    from ingrocz.geometria_seccion import _anchos_planos
    anchos = _anchos_planos(perfil)
    assert 0.0 < r.be_ala <= anchos["ala"] + 1e-9
    assert 0.0 < r.ds_labio <= anchos["labio"] + 1e-9


def test_lado_comprimido_invalido_lanza_error():
    perfil = _perfil_c(100, 50, 15, 2.0)
    try:
        propiedades_efectivas_flexion(perfil, "costado")
        assert False, "debería haber lanzado ValueError"
    except ValueError:
        pass


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"OK  {t.__name__}")
    print(f"\n{len(tests)} tests de sección efectiva pasaron.")
