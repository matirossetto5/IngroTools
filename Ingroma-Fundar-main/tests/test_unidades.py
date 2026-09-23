"""Tests de conversión de unidades en la frontera."""

import math

from fundar.core.unidades import a_canonico, desde_canonico


def test_tension_kgcm2_a_MPa():
    # 1 kgf/cm² = 0.0980665 MPa
    assert math.isclose(a_canonico(1.0, "kg/cm2", "tension"), 0.0980665, rel_tol=1e-9)
    # Valor típico de q_adm: 2 kg/cm² -> ~0.196 MPa
    assert math.isclose(a_canonico(2.0, "kg/cm2", "tension"), 0.196133, rel_tol=1e-5)


def test_ida_y_vuelta():
    for mag, uni, val in [
        ("fuerza", "tonf", 15.0),
        ("longitud", "cm", 45.0),
        ("tension", "t/m2", 20.0),
        ("momento", "tonf.m", 8.0),
    ]:
        canon = a_canonico(val, uni, mag)
        assert math.isclose(desde_canonico(canon, uni, mag), val, rel_tol=1e-12)


def test_fuerza_tonf():
    # 1 tonf = 9.80665 kN
    assert math.isclose(a_canonico(1.0, "tonf", "fuerza"), 9.80665, rel_tol=1e-9)
