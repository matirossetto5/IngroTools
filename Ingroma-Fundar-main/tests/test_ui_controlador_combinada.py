"""Tests del controlador de la UI para bases combinadas (sin display)."""

from __future__ import annotations

import pytest

from fundar.ui import controlador as ctrl


def test_n_columnas_combinada_por_defecto():
    assert ctrl.n_columnas_combinada({}) == ctrl.MIN_COLUMNAS


def test_n_columnas_combinada_lee_el_campo():
    assert ctrl.n_columnas_combinada({"n_columnas": "4"}) == 4


def test_n_columnas_combinada_rechaza_no_entero():
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.n_columnas_combinada({"n_columnas": "2.7"})


def test_n_columnas_combinada_rechaza_menor_al_minimo():
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.n_columnas_combinada({"n_columnas": "1"})


def test_n_columnas_combinada_rechaza_mayor_al_maximo():
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.n_columnas_combinada({"n_columnas": str(ctrl.MAX_COLUMNAS + 1)})


def test_campos_y_defaults_combinada_para_n_columnas():
    for n in (2, 3, 5):
        campos = ctrl.campos_por_defecto_combinada(n)
        hip = ctrl.hipotesis_por_defecto_combinada(n)
        assert ctrl.n_columnas_combinada(campos) == n
        assert all(f"pos_x_{i}" in campos for i in range(1, n + 1))
        assert all(f"Rz_{i}" in hip[0] for i in range(1, n + 1))


def test_calcular_desde_hipotesis_combinada_n3():
    campos = ctrl.campos_por_defecto_combinada(3)
    hip = ctrl.hipotesis_por_defecto_combinada(3)
    rc, combos_por_columna = ctrl.calcular_desde_hipotesis_combinada(campos, hip)
    assert len(rc.armaduras["As_y"]) == 3
    assert len(combos_por_columna) == 3
