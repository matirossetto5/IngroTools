"""Cúpulas (Fig. 2.4-2) y abovedadas (Fig. 2.4-3) del SPRFV: valores leídos del PDF (págs. 106 y 107)."""

import pytest

from viento102.edificio_sprfv.cubiertas_curvas import (
    cp_abovedada_normal,
    cp_abovedada_paralelo,
    cp_cupula_en_arco,
    cp_cupula_puntos,
)


@pytest.mark.parametrize("r, zona1", [(0.05, -1.2), (0.1, -1.2), (0.2, -0.75), (0.3, -0.3), (0.4, -0.3)])
def test_abovedada_normal_zona_1(r, zona1):
    # Fig. 2.4-3: -1,2 (r<0,1); -1,65+4,5r (0,1..0,3); -0,3 (r>0,3). Continua en 0,1 y 0,3.
    assert cp_abovedada_normal(r).zona1 == pytest.approx(zona1)


def test_abovedada_normal_otras_zonas_y_positivo():
    c = cp_abovedada_normal(0.2)
    assert (c.zona2, c.zona3) == (-0.75, -0.5)
    assert c.zona1_positivo == pytest.approx(0.105 + 1.39 * 0.2)


@pytest.mark.parametrize("r, esperado", [
    (0.05, (-1.35, -0.8, -0.4)), (0.1, (-1.35, -0.8, -0.4)), (0.2, (-1.1, -0.8, -0.4)),
    (0.3, (-1.1, -0.8, -0.4)), (0.4, (-1.1, -1.0, -0.5)), (0.5, (-1.1, -1.0, -0.5)),
])
def test_abovedada_paralelo(r, esperado):
    franjas = cp_abovedada_paralelo(r, luz_b=20.0)
    assert tuple(f.cp for f in franjas) == esperado
    assert [(f.desde_m, f.hasta_m) for f in franjas][:2] == [(0.0, 2.0), (2.0, 10.0)]


def test_abovedada_paralelo_corta_en_la_longitud():
    franjas = cp_abovedada_paralelo(0.2, luz_b=20.0, longitud=8.0)
    assert [f.nombre for f in franjas] == ["1", "2"] and franjas[-1].hasta_m == 8.0


@pytest.mark.parametrize("r", [0.0, -0.1, 0.51])
def test_abovedada_r_fuera_de_rango(r):
    with pytest.raises(ValueError):
        cp_abovedada_normal(r)


def test_cupula_curvas_extremas():
    # f/D = 0,1: A(hD/D=0) = 0,15 + (0,8-0,15)·(0,05/0,45); B(0) = -0,25 + (-0,95)(0,05/0,45); C(0) = 0
    p = cp_cupula_puntos(0.1, 0.0)
    assert p.a == pytest.approx(0.15 + 0.65 * 0.05 / 0.45)
    assert p.b == pytest.approx(-0.25 - 0.95 * 0.05 / 0.45)
    assert p.c == 0.0
    p = cp_cupula_puntos(0.1, 1.5)               # hD/D ≥ 1: vértice (0,1; -1,7); B y C de hD/D ≥ 0,5
    assert p.a == pytest.approx(-1.7) and p.b == pytest.approx(-0.8) and p.c == pytest.approx(-0.5)


def test_cupula_interpola_en_hd_d():
    medio = cp_cupula_puntos(0.5, 0.125)         # punto medio entre hD/D = 0 y 0,25 en A (ambas 0,8 en f/D = 0,5)
    assert medio.a == pytest.approx(0.8)
    assert cp_cupula_puntos(0.25, 0.25).a == pytest.approx(-1.4 + 2.2 * 0.2 / 0.45)   # recta A(0,25)
    assert cp_cupula_puntos(0.25, 0.25).b == pytest.approx((-0.25 - 0.95 * 0.2 / 0.45 + -1.2) / 2)
    assert cp_cupula_puntos(0.25, 0.5).c == pytest.approx(-0.5)


@pytest.mark.parametrize("f_d", [0.04, 0.51])
def test_cupula_f_d_fuera_de_rango(f_d):
    with pytest.raises(ValueError):
        cp_cupula_puntos(f_d, 0.0)


def test_cupula_casos_de_carga_a_lo_largo_del_arco():
    p = cp_cupula_puntos(0.3, 0.0)
    # Caso A: lineal de A (θ=0) a B (θ=90) y de B a C.
    assert cp_cupula_en_arco(p, 0, True, "A") == pytest.approx(p.a)
    assert cp_cupula_en_arco(p, 90, True, "A") == pytest.approx(p.b)
    assert cp_cupula_en_arco(p, 45, True, "A") == pytest.approx((p.a + p.b) / 2)
    assert cp_cupula_en_arco(p, 0, False, "A") == pytest.approx(p.c)
    assert cp_cupula_en_arco(p, 45, False, "A") == pytest.approx((p.c + p.b) / 2)
    # Caso B: constante igual a A hasta 25°, lineal de 25° a 90° hacia B.
    assert cp_cupula_en_arco(p, 25, True, "B") == pytest.approx(p.a)
    assert cp_cupula_en_arco(p, 57.5, True, "B") == pytest.approx((p.a + p.b) / 2)
    assert cp_cupula_en_arco(p, 90, True, "B") == pytest.approx(p.b)
    assert cp_cupula_en_arco(p, 10, False, "B") == cp_cupula_en_arco(p, 10, False, "A")


def test_cupula_arco_rechaza_datos_invalidos():
    p = cp_cupula_puntos(0.3, 0.0)
    with pytest.raises(ValueError):
        cp_cupula_en_arco(p, 91, True, "A")
    with pytest.raises(ValueError):
        cp_cupula_en_arco(p, 45, True, "C")
