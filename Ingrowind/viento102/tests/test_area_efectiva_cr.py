"""Área efectiva de viento (CIRSOC 102-25, Cap. 1 y su Comentario): ancho efectivo ≥ luz/3 en tramos."""

import math

import pytest

from viento102.edificio_cr.area_efectiva import TIPO_TRIBUTARIA, area_efectiva_viento


def test_tramo_con_ancho_suficiente_no_se_ajusta():
    r = area_efectiva_viento(3.0, 1.5)  # ancho 1.5 ≥ luz/3 = 1
    assert r.area_m2 == pytest.approx(4.5)
    assert not r.ajustada
    assert r.ancho_efectivo_m == pytest.approx(1.5)


def test_tramo_angosto_amplia_el_ancho_a_un_tercio_de_la_luz():
    r = area_efectiva_viento(6.0, 0.5)  # ancho 0.5 < luz/3 = 2
    assert r.ajustada
    assert r.ancho_efectivo_m == pytest.approx(2.0)
    assert r.area_m2 == pytest.approx(12.0)
    assert r.area_tributaria_m2 == pytest.approx(3.0)


def test_tributaria_directa_no_aplica_la_regla():
    r = area_efectiva_viento(6.0, 0.5, TIPO_TRIBUTARIA)
    assert r.area_m2 == pytest.approx(3.0)
    assert not r.ajustada


@pytest.mark.parametrize("luz,ancho", [(0, 1), (1, 0), (-1, 1), (float("nan"), 1), (1, float("inf"))])
def test_entradas_invalidas(luz, ancho):
    with pytest.raises(ValueError):
        area_efectiva_viento(luz, ancho)


def test_tipo_desconocido():
    with pytest.raises(ValueError):
        area_efectiva_viento(1, 1, "otro")


def _resultado(theta, **kw):
    import argparse

    from gui.ejecutar_edificio_cr import calcular_resultados_cr
    a = argparse.Namespace(cumbrera=40, normal_cumbrera=20, altura=8, theta=theta, forma="dos_aguas", area=2,
                           voladizo=False, zona_1_prima=False, modulo_sierra="A", modulo_menor_dim=None,
                           r_flecha=0, z_domo=None, hb=None, ancho_pared=None, z_punto=None, altura_abertura=None,
                           parapeto=None, v=45, exposicion="C", clasificacion="cerrado", kzt=1.0, altitud=0)
    for k, v in kw.items():
        setattr(a, k, v)
    return calcular_resultados_cr(a)


@pytest.mark.parametrize("theta", [5, 15])
def test_zonas_del_mapa_cubren_exactamente_la_planta_y_las_paredes(theta):
    from reportes.mapa_zonas_cr import rectangulos_zonas
    r = _resultado(theta)
    rects = rectangulos_zonas(r)
    area = lambda v: sum((x.x1 - x.x0) * (x.y1 - x.y0) for x in rects if x.vista == v)  # noqa: E731
    assert area("planta") == pytest.approx(40 * 20)
    he = 8 - (20 / 4 * math.tan(math.radians(theta)) if theta > 10 else 0)   # altura de alero
    assert area("pared_larga") == pytest.approx(40 * he)
    assert {x.zona for x in rects if x.vista == "planta"} <= {"1", "2", "3"}
    assert {x.zona for x in rects if x.vista == "pared_larga"} == {"4", "5"}
    # zona 3 solo en las 4 esquinas de la planta: 4 rectángulos de a × a (θ ≤ 7°)
    if theta <= 7:
        z3 = [x for x in rects if x.vista == "planta" and x.zona == "3"]
        assert len(z3) == 4
        assert all((x.x1 - x.x0) == pytest.approx(r.a) for x in z3)


def test_mapa_no_disponible_para_otras_formas():
    from reportes.mapa_zonas_cr import disponible, rectangulos_zonas
    r = _resultado(15, forma="cuatro_aguas")
    assert not disponible(r)
    assert rectangulos_zonas(r) == []
