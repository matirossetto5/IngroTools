"""
Validación del catálogo de perfiles C y Z (PENTA-KA) — IngroCZ.

No se re-valida el valor numérico de cada perfil contra el fabricante (el
motor de este proyecto recalcula las propiedades de forma independiente,
ver `geometria_seccion.py`). Acá solo se verifica que:
  1. El catálogo tenga la cantidad de perfiles esperada (fila por fila del
     PDF fuente, sin duplicados ni faltantes groseros).
  2. Cada fila arme un `PerfilCZ` válido y que el motor pueda
     calcularle propiedades brutas sin explotar (geometría consistente).
  3. Los perfiles Z anidables con Bi != Bj efectivamente producen B2 != B
     en el `PerfilCZ` (si no, la extensión B2 no estaría siendo usada).
"""

import math

import pytest

from ingrocz.dominio import Acero
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z, buscar_c, buscar_z
from ingrocz.geometria_seccion import propiedades_brutas

ACERO = Acero(Fy=25.0, Fu=37.0)


def test_cantidad_perfiles():
    assert len(CATALOGO_C) == 184
    assert len(CATALOGO_Z) == 45


def test_todos_los_C_calculan_propiedades():
    for entry in CATALOGO_C:
        perfil = entry.a_perfil_cz(ACERO)
        p = propiedades_brutas(perfil)
        assert p.area > 0
        assert p.Ix > 0
        assert math.isclose(p.Ixy, 0.0, abs_tol=1e-6 * p.Ix)  # C simétrica


def test_todos_los_Z_calculan_propiedades():
    for entry in CATALOGO_Z:
        perfil = entry.a_perfil_cz(ACERO)
        p = propiedades_brutas(perfil)
        assert p.area > 0
        assert p.Ix > 0


def test_Z_anidable_B2_distinto_de_B():
    entry = buscar_z("Z 80x50/45x15x1.6")
    perfil = entry.a_perfil_cz(ACERO)
    assert perfil.B == 5.0     # Bi = 50mm -> 5.0cm
    assert perfil.B2 == 4.5    # Bj = 45mm -> 4.5cm
    assert perfil.B2 != perfil.B


def test_C_sin_B2_es_simetrica():
    entry = buscar_c("C 100x50x15x1.6")
    perfil = entry.a_perfil_cz(ACERO)
    assert perfil.B2 == perfil.B == 5.0


def test_perfil_inexistente_se_rechaza_nombrandolo():
    with pytest.raises(ValueError, match="C no existe"):
        buscar_c("C no existe")
