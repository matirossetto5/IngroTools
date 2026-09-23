"""
Tests de la ecuacion de Manning (`core.manning`), base de todo el modulo
hidraulico.
"""

import pytest

from ingrohydra.core import manning


def test_velocidad_conocida():
    # R=0.05, S=0.01, n=0.009 -> V = (1/0.009)*0.05^(2/3)*0.01^0.5
    v = manning.velocidad(0.05, 0.01, 0.009)
    assert v == pytest.approx(1.5080098, rel=1e-5)


def test_caudal_es_area_por_velocidad():
    v = manning.velocidad(0.05, 0.01, 0.009)
    q = manning.caudal(0.031416, 0.05, 0.01, 0.009)
    assert q == pytest.approx(0.031416 * v, rel=1e-9)


def test_factor_reduce_caudal_proporcionalmente():
    q1 = manning.caudal(0.03, 0.05, 0.01, 0.009, factor=1.0)
    q05 = manning.caudal(0.03, 0.05, 0.01, 0.009, factor=0.5)
    assert q05 == pytest.approx(0.5 * q1, rel=1e-9)


@pytest.mark.parametrize("r,s,n", [
    (0, 0.01, 0.009),      # radio no positivo
    (0.05, 0, 0.009),      # pendiente no positiva
    (0.05, 0.01, 0),       # n no positivo
])
def test_entradas_invalidas(r, s, n):
    with pytest.raises(ValueError):
        manning.velocidad(r, s, n)


def test_area_negativa_invalida():
    with pytest.raises(ValueError):
        manning.caudal(-1, 0.05, 0.01, 0.009)
