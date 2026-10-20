"""Tests de la geometría de los dibujos de ``reportes/visual_edificio.py`` (sin UI)."""

import math

import pytest

from reportes.visual_edificio import geometria_valida


def test_theta_hasta_10_h_es_el_alero():
    geo = geometria_valida(40, 20, 8, 5)
    assert geo.altura_alero == pytest.approx(8)
    assert geo.altura_cumbrera == pytest.approx(8 + 10 * math.tan(math.radians(5)))


def test_theta_mayor_10_h_es_el_promedio_de_alero_y_cumbrera():
    # h es la altura media de cubierta (Art. 1.3): el dibujo ya no la toma como alero.
    geo = geometria_valida(40, 20, 8, 30)
    assert (geo.altura_alero + geo.altura_cumbrera) / 2 == pytest.approx(8)
    assert geo.altura_cumbrera - geo.altura_alero == pytest.approx(10 * math.tan(math.radians(30)))


def test_alero_bajo_el_terreno_no_es_dibujable():
    assert geometria_valida(40, 40, 2, 45) is None
