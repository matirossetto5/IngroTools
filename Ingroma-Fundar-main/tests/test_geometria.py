"""Tests de geometría: columna centrada vs. excéntrica (medianera/esquina)."""

import math

import pytest

from fundar.core.geometria import (
    Base, Columna, columna_excentrica, validar_columna_en_base,
)


def _base():
    return Base(L=2.0, B=2.4, h=0.40, Df=1.0, recubrimiento=0.075)


def test_columna_centrada_por_defecto():
    col = Columna(bx=0.4, by=0.4)
    assert col.pos_x == 0.0 and col.pos_y == 0.0
    assert not col.excentrica
    assert col.cara_x_pos == 0.2 and col.cara_x_neg == -0.2


def test_columna_excentrica_un_lado():
    base = _base()
    col = columna_excentrica(0.4, 0.4, base, {"+x"}, distancia_borde=0.05)
    # cara +x a 0.05 m del borde (+1.0): pos_x = 1.0 - 0.05 - 0.2 = 0.75
    assert math.isclose(col.pos_x, 0.75, rel_tol=1e-12)
    assert col.pos_y == 0.0
    assert math.isclose(base.L / 2.0 - col.cara_x_pos, 0.05, rel_tol=1e-12)
    assert col.excentrica


def test_columna_excentrica_esquina():
    base = _base()
    col = columna_excentrica(0.4, 0.4, base, {"+x", "-y"}, distancia_borde=0.05)
    assert math.isclose(col.pos_x, base.L / 2.0 - 0.05 - 0.2, rel_tol=1e-12)
    assert math.isclose(col.pos_y, -(base.B / 2.0 - 0.05 - 0.2), rel_tol=1e-12)


def test_columna_excentrica_lados_invalidos():
    base = _base()
    with pytest.raises(ValueError):
        columna_excentrica(0.4, 0.4, base, set(), distancia_borde=0.05)
    with pytest.raises(ValueError):
        columna_excentrica(0.4, 0.4, base, {"+x", "-x"}, distancia_borde=0.05)
    with pytest.raises(ValueError):
        columna_excentrica(0.4, 0.4, base, {"+z"}, distancia_borde=0.05)


def test_columna_excentrica_no_entra_en_base():
    base = _base()
    with pytest.raises(ValueError):
        columna_excentrica(0.4, 0.4, base, {"+x"}, distancia_borde=-0.5)


def test_validar_columna_en_base_ok():
    base = _base()
    validar_columna_en_base(base, Columna(bx=0.4, by=0.4))
    validar_columna_en_base(base, Columna(bx=0.4, by=0.4, pos_x=0.7, pos_y=0.0))


def test_validar_columna_fuera_de_base():
    base = _base()
    with pytest.raises(ValueError):
        validar_columna_en_base(base, Columna(bx=0.4, by=0.4, pos_x=0.9))
    with pytest.raises(ValueError):
        validar_columna_en_base(base, Columna(bx=0.4, by=0.4, pos_y=1.1))
