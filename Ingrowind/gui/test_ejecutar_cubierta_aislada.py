"""Tests del runner de cubierta aislada (sin UI)."""

import argparse

import pytest

from gui.ejecutar_cubierta_aislada import (
    FORMAS,
    ErrorEntrada,
    calcular_resultados_ca,
    generar_reporte_ca,
)


def _args(**kw) -> argparse.Namespace:
    base = dict(forma="vertiente_unica", theta=10, largo=10, ancho=8, altura=4, bloqueo=False, area=3.0, v=45,
                exposicion="C", kzt=1.0, altitud=0, g=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_presion_es_qh_g_cn_y_theta_se_interpola():
    r = calcular_resultados_ca(_args())
    fila = next(f for f in r.normal if f.direccion == "γ = 0°" and f.caso == "A")
    assert fila.cnw == pytest.approx(-0.6 + (2.5 / 7.5) * (-0.9 + 0.6))      # Nota 3: lineal entre 7,5° y 15°
    assert fila.pw == pytest.approx(r.qh * r.g * fila.cnw)


def test_theta_menor_7_5_usa_la_fila_de_0_grados():
    r0 = calcular_resultados_ca(_args(theta=0))
    r5 = calcular_resultados_ca(_args(theta=5))
    assert [(f.cnw, f.cnl) for f in r0.normal] == [(f.cnw, f.cnl) for f in r5.normal]   # plateau (Nota 3)


def test_vertiente_unica_tiene_dos_direcciones_y_dos_aguas_una():
    assert {f.direccion for f in calcular_resultados_ca(_args()).normal} == {"γ = 0°", "γ = 180°"}
    assert {f.direccion for f in calcular_resultados_ca(_args(forma="dos_aguas")).normal} == {"γ = 0° y 180°"}
    assert len(calcular_resultados_ca(_args(forma="dos_aguas_diedro_negativo")).normal) == 2   # casos A y B


def test_paralelo_tres_franjas_en_metros_de_h():
    r = calcular_resultados_ca(_args(altura=4))
    assert [(f.x_desde_m, f.x_hasta_m) for f in r.paralelo if f.caso == "A"] == [(0, 4), (4, 8), (8, None)]
    assert {f.cn for f in r.paralelo if f.caso == "A"} == {-0.8, -0.6, -0.3}      # Fig. 2.4-7 sin bloqueo


def test_cr_banda_de_area_se_selecciona():
    a = calcular_resultados_ca(_args()).a                                       # 1,0 m
    assert a == pytest.approx(1.0)
    chica = calcular_resultados_ca(_args(area=0.5))
    media = calcular_resultados_ca(_args(area=3.0))
    grande = calcular_resultados_ca(_args(area=50.0))
    z3 = lambda r: next(f for f in r.cr if f.zona == "Zona 3")                  # noqa: E731
    assert z3(chica).cn_negativo < z3(media).cn_negativo < z3(grande).cn_negativo     # menos succión al crecer el área
    assert (chica.banda_area, media.banda_area, grande.banda_area) == (0, 1, 2)
    assert len(media.cr_bandas) == 9


def test_bloqueo_cambia_los_coeficientes():
    sin = calcular_resultados_ca(_args(bloqueo=False))
    con = calcular_resultados_ca(_args(bloqueo=True))
    assert [f.cnw for f in sin.normal] != [f.cnw for f in con.normal]
    assert [f.cn for f in sin.paralelo] != [f.cn for f in con.paralelo]


@pytest.mark.parametrize("forma", list(FORMAS))
@pytest.mark.parametrize("theta", [0, 5, 7.5, 20, 45])
def test_todas_las_formas_y_angulos_calculan(forma, theta):
    r = calcular_resultados_ca(_args(forma=forma, theta=theta))
    assert len(r.cr) == 3 and r.normal and r.paralelo


@pytest.mark.parametrize("cambios", [
    dict(altura=1), dict(altura=20), dict(theta=50), dict(theta=-1), dict(area=0), dict(forma="x"), dict(largo=0),
])
def test_entradas_invalidas_o_fuera_de_rango(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_ca(_args(**cambios))


def test_reporte():
    t = generar_reporte_ca(_args())
    for x in ("Ec. 2.4-3", "Ec. 5.5-1", "Fig. 2.4-4", "Fig. 5.5-1", "Fig. 2.4-7", "PARALELO", "NORMAL"):
        assert x in t
