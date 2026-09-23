"""Validacion del reparto del area de influencia por cubierta."""

import pytest

from ingrohydra.core import cubierta
from ingrohydra.core import lluvia


def test_area_y_reparto_en_tramos():
    c = cubierta.cubierta(largo_faldon=20, ancho_faldon=8, n_tramos=4)
    assert c.area_faldon == pytest.approx(160.0)
    assert c.area_por_tramo == pytest.approx(40.0)
    assert c.n_tramos == 4


def test_un_solo_tramo():
    c = cubierta.cubierta(largo_faldon=20, ancho_faldon=8)
    assert c.n_tramos == 1
    assert c.area_por_tramo == pytest.approx(160.0)


def test_coherencia_con_aporte_por_tramo():
    # El caudal por tramo debe coincidir con evacuar A_faldon y repartir en
    # n_tramos (linealidad del metodo racional).
    c = cubierta.cubierta(largo_faldon=20, ancho_faldon=8, n_tramos=4)
    ap = lluvia.aporte(200, c.area_faldon)
    q_tramo = ap.caudal_m3s / c.n_tramos
    directo = lluvia.aporte(200, c.area_por_tramo)
    assert q_tramo == pytest.approx(directo.caudal_m3s, rel=1e-9)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        cubierta.cubierta(0, 8)
    with pytest.raises(ValueError):
        cubierta.cubierta(20, -1)
    with pytest.raises(ValueError):
        cubierta.cubierta(20, 8, n_tramos=0)
