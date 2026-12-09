"""Orientación con brújula: rótulos cardinales de los ejes del edificio (solo presentación)."""

import math

import pytest

from viento102.orientacion import eje_cardinal, eje_viento, rumbo_cardinal, rumbo_normal, validar_rumbo, vector_norte


@pytest.mark.parametrize("grados,esperado", [(0, "N"), (90, "E"), (180, "S"), (270, "O"), (45, "NE"), (360, "N"),
                                              (-90, "O"), (22.4, "NNE"), (348.8, "N"), (337.5, "NNO")])
def test_rumbo_cardinal(grados, esperado):
    assert rumbo_cardinal(grados) == esperado


def test_eje_cardinal():
    assert eje_cardinal(0) == "N–S"
    assert eje_cardinal(90) == "E–O"
    assert eje_cardinal(30) == "NNE–SSO"


def test_eje_viento_normal_y_paralelo():
    # Cumbrera N–S: el viento normal viene del E o del O; el paralelo, del N o del S.
    assert eje_viento(0, True) == "E–O"
    assert eje_viento(0, False) == "N–S"
    # Cumbrera E–O (90°): al revés.
    assert eje_viento(90, True) == "N–S"
    assert eje_viento(90, False) == "E–O"
    # Equivalencia de sentido: 180° es la misma cumbrera que 0°.
    assert eje_viento(180, True) == eje_viento(0, True)
    assert rumbo_normal(135) == pytest.approx(45)


def test_vector_norte_en_la_planta():
    x, y = vector_norte(0)    # cumbrera hacia el N: el Norte es +x
    assert (x, y) == pytest.approx((1, 0))
    x, y = vector_norte(90)   # cumbrera E–O: el Norte es +y
    assert (x, y) == pytest.approx((0, 1))


def test_validar_rumbo():
    assert validar_rumbo(-90) == 270
    with pytest.raises(ValueError):
        validar_rumbo(math.nan)
