"""Conversión alero / cumbrera / h / θ de la nave a dos aguas (Art. 1.3: h = alero si θ ≤ 10°, si no el promedio)."""

import math

import pytest

from viento102.edificio_sprfv import alturas_cubierta as ac


def test_columna_y_theta_con_pendiente_mayor_a_10():
    r = ac.desde_columna_y_theta(6.0, 15.0, 20.0)
    assert r.cumbrera == pytest.approx(6.0 + 10.0 * math.tan(math.radians(15)))
    assert r.h == pytest.approx((r.alero + r.cumbrera) / 2)


def test_con_theta_hasta_10_h_es_el_alero():
    r = ac.desde_columna_y_theta(6.0, 10.0, 20.0)
    assert r.h == 6.0
    assert ac.desde_columna_y_theta(6.0, 0.0, 20.0).cumbrera == 6.0


def test_columna_y_cumbrera_da_la_pendiente():
    r = ac.desde_columna_y_cumbrera(6.0, 7.0, 20.0)        # 1 m de subida en media luz de 10 m
    assert r.theta == pytest.approx(math.degrees(math.atan(0.1)))
    assert r.h == 6.0                                         # θ ≈ 5,7° ≤ 10°


def test_ida_y_vuelta_entre_modos():
    a = ac.desde_columna_y_cumbrera(8.0, 11.0, 24.0)
    b = ac.desde_columna_y_theta(8.0, a.theta, 24.0)
    c = ac.desde_h_y_theta(a.h, a.theta, 24.0)
    assert b.cumbrera == pytest.approx(11.0) and b.h == pytest.approx(a.h)
    assert c.alero == pytest.approx(8.0) and c.cumbrera == pytest.approx(11.0)


@pytest.mark.parametrize("llamada", [
    lambda: ac.desde_columna_y_cumbrera(6.0, 5.0, 20.0),    # cumbrera bajo el alero
    lambda: ac.desde_columna_y_theta(0.0, 10.0, 20.0),
    lambda: ac.desde_columna_y_theta(6.0, 90.0, 20.0),
    lambda: ac.desde_h_y_theta(1.0, 45.0, 40.0),             # alero negativo
    lambda: ac.desde_columna_y_theta(6.0, 10.0, 0.0),
])
def test_datos_invalidos(llamada):
    with pytest.raises(ValueError):
        llamada()
