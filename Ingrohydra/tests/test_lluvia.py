"""Validacion del aporte pluvial contra la planilla de origen."""

import pytest

from ingrohydra.core import lluvia


def test_aporte_planilla_rectangular():
    # I=200 mm/h, A=304 m2  ->  1013.33 lts/min = 0.016889 m3/s
    ap = lluvia.aporte(200, 304)
    assert ap.intensidad_lmin_m2 == pytest.approx(3.33333, rel=1e-4)
    assert ap.caudal_lmin == pytest.approx(1013.333, rel=1e-4)
    assert ap.caudal_m3s == pytest.approx(0.0168889, rel=1e-4)


def test_aporte_planilla_circular():
    # I=160 mm/h, A=440 m2  ->  1173.33 lts/min = 0.019556 m3/s
    ap = lluvia.aporte(160, 440)
    assert ap.caudal_lmin == pytest.approx(1173.333, rel=1e-4)
    assert ap.caudal_m3s == pytest.approx(0.0195556, rel=1e-4)


def test_coef_escurrimiento():
    ap = lluvia.aporte(200, 100, coef_escurrimiento=0.5)
    base = lluvia.aporte(200, 100)
    assert ap.caudal_m3s == pytest.approx(base.caudal_m3s * 0.5, rel=1e-9)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        lluvia.aporte(-1, 100)
    with pytest.raises(ValueError):
        lluvia.aporte(200, 100, coef_escurrimiento=1.5)
