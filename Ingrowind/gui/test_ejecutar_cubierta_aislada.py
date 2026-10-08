"""Runner de cubierta aislada (SPRFV Art. 2.4.3 + C&R Art. 5.5). Los CN esperados salen de las
tablas transcriptas en el núcleo; las presiones se recalculan a mano con p = qh·G·CN."""

from __future__ import annotations

import argparse

import pytest

from gui.ejecutar_cubierta_aislada import (
    calcular_cubierta_aislada,
    generar_reporte_cubierta_aislada,
    parsear_areas,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.cubierta_aislada import coeficientes_presion_ca as ca
from viento102.cubierta_aislada import coeficientes_presion_sprfv_ca as sp


def _args(**kw) -> argparse.Namespace:
    base = dict(L=12.0, B=20.0, h=5.0, theta=15.0, forma="dos_aguas", bloqueo=False, v=45.0,
                exposicion="C", kzt=1.0, altitud=0.0, g=None, areas=[1.0, 10.0, 50.0])
    base.update(kw)
    return argparse.Namespace(**base)


def _sprfv(r, direccion, caso, comp):
    return next(f for f in r.sprfv if f.direccion.startswith(direccion) and f.caso == caso
                and f.componente == comp)


def test_parsear_areas():
    assert parsear_areas("10, 1; 5 5") == [1.0, 5.0, 10.0]
    for malo in ("", "a", "0", "-1"):
        with pytest.raises(ErrorEntrada):
            parsear_areas(malo)


def test_parametros_generales():
    r = calcular_cubierta_aislada(_args())
    assert r.g == 0.85 and r.kd == 0.85 and r.h_l == pytest.approx(5 / 12)
    assert r.a == pytest.approx(1.2)          # min(10 % · 12 m, 0,4 · 5 m) = 1,2 > piso 1 m


def test_sprfv_normal_dos_aguas_coincide_con_la_tabla():
    r = calcular_cubierta_aislada(_args())
    cn = sp.cn_dos_aguas(15.0, False)
    f = _sprfv(r, "γ = 0° / 180°", "A", "CNW")
    assert f.cn == cn.caso_a.cnw
    assert f.p_n_m2 == pytest.approx(r.qh * 0.85 * cn.caso_a.cnw)
    assert _sprfv(r, "γ = 0° / 180°", "B", "CNL").cn == cn.caso_b.cnl


def test_vertiente_unica_tiene_dos_direcciones_y_dos_aguas_una():
    vu = calcular_cubierta_aislada(_args(forma="vertiente_unica"))
    assert {f.direccion for f in vu.sprfv if "paralelo" not in f.direccion} == {"γ = 0°", "γ = 180°"}
    da = calcular_cubierta_aislada(_args(forma="dos_aguas_diedro_negativo"))
    assert {f.direccion for f in da.sprfv if "paralelo" not in f.direccion} == {"γ = 0° / 180°"}
    ref = sp.cn_vertiente_unica(15.0, sp.DireccionGamma.GAMMA_180, False)
    assert _sprfv(vu, "γ = 180°", "A", "CNL").cn == ref.caso_a.cnl


def test_con_bloqueo_cambia_los_coeficientes():
    sin = calcular_cubierta_aislada(_args())
    con = calcular_cubierta_aislada(_args(bloqueo=True))
    assert _sprfv(sin, "γ = 0°", "A", "CNW").cn != _sprfv(con, "γ = 0°", "A", "CNW").cn
    assert con.cr != sin.cr


def test_viento_paralelo_por_franjas_de_h():
    r = calcular_cubierta_aislada(_args(h=5.0, B=20.0))
    par = [f for f in r.sprfv if "paralelo" in f.direccion and f.caso == "A"]
    assert [f.detalle for f in par] == ["x<=h", "h<x<=2h", "x>2h"]
    assert [f.cn for f in par] == [-0.8, -0.6, -0.3]               # Fig. 2.4-7, sin bloqueo


def test_viento_paralelo_omite_franjas_que_no_caben_en_b():
    r = calcular_cubierta_aislada(_args(h=5.0, B=8.0))             # B < 2h: solo x<=h y h<x<=2h
    assert [f.detalle for f in r.sprfv if "paralelo" in f.direccion and f.caso == "A"] == [
        "x<=h", "h<x<=2h"]


def test_cr_bandas_de_area_y_formula():
    r = calcular_cubierta_aislada(_args(areas=[1.0, 3.0, 10.0]))   # a = 1,2: a² = 1,44; 4a² = 5,76
    f = [x for x in r.cr if x.zona == "3"]
    assert [x.banda for x in f] == ["A ≤ a²", "a² < A ≤ 4a²", "A > 4a²"]
    for fila in f:
        cn = ca.cn_dos_aguas(15.0, fila.area_m2, r.a, ca.ZonaCubiertaAislada.ZONA_3, False)
        assert fila.cn_pos == cn.positivo and fila.cn_neg == cn.negativo
        assert fila.p_neg_n_m2 == pytest.approx(r.qh * 0.85 * cn.negativo)


def test_cr_zona_3_pesa_mas_que_la_1_en_area_chica():
    r = calcular_cubierta_aislada(_args(areas=[1.0]))
    z = {f.zona: f for f in r.cr}
    assert abs(z["3"].p_neg_n_m2) >= abs(z["1"].p_neg_n_m2)


def test_g_forzado():
    r = calcular_cubierta_aislada(_args(g=1.0))
    assert r.g == 1.0 and _sprfv(r, "γ", "A", "CNW").p_n_m2 == pytest.approx(
        r.qh * 1.0 * _sprfv(r, "γ", "A", "CNW").cn)


def test_avisos_de_theta_chico():
    r = calcular_cubierta_aislada(_args(theta=3.0))
    assert any("2.4.3.1" in a for a in r.avisos) and any("7,5°" in a for a in r.avisos)
    assert not calcular_cubierta_aislada(_args(theta=20.0)).avisos


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(h=2.0), "h/L"),                       # h/L = 0,17 < 0,25
    (dict(h=13.0), "h/L"),                      # h/L > 1
    (dict(theta=50.0), "45°"),
    (dict(theta=-1.0), "45°"),
    (dict(L=0.0), "mayores que cero"),
    (dict(forma="x"), "Forma"),
    (dict(exposicion="Z"), "exposición"),
    (dict(g=0.0), "ráfaga"),
    (dict(areas=[]), "área"),
])
def test_datos_invalidos(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_cubierta_aislada(_args(**cambio))


def test_reporte_agrupa_y_cita():
    texto = generar_reporte_cubierta_aislada(calcular_cubierta_aislada(_args()))
    assert texto.count("γ = 90° / 270° (paralelo) — Caso A") == 1       # un encabezado por grupo
    for esperado in ("MEMORIA DE CÁLCULO", "Ec. 2.4-3", "Ec. 5.5-1", "Fig. 5.5-2", "Zona 3",
                     "Art. 5.5.1", "2.4.3.1"):
        assert esperado in texto
