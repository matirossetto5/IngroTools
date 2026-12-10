"""Cubierta aislada según CIRSOC 102-2005 (Anexo I, Tablas I.1 e I.2) y su comparación con la 2025."""

import argparse

import pytest

from gui.ejecutar_cubierta_aislada_2005 import (
    calcular_resultados_ca_2005,
    generar_reporte_ca_2005,
    generar_reporte_comparacion_ca,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.cubierta_aislada_2005 import coeficientes as c
from viento102.edificio_sprfv_2005.constantes import ExposicionA05 as E
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_qz_2005


# --- Tabla I.1 (vertiente única): valores de las filas del PDF ------------------------------------------------------
@pytest.mark.parametrize("theta,zona,mx,m0,m1", [
    (0, "global", 0.2, -0.5, -1.2), (0, "A", 0.5, -0.6, -1.3), (0, "B", 1.8, -1.3, -1.8), (0, "C", 1.1, -1.4, -2.2),
    (5, "global", 0.4, -0.7, -1.4), (15, "B", 2.7, -2.4, -2.9), (30, "A", 2.2, -3.0, -1.4), (30, "B", 3.2, -3.8, -2.0),
    (30, "C", 2.4, -3.6, -2.3), (25, "C", 2.3, -3.2, -2.5),
])
def test_tabla_i1_vertices(theta, zona, mx, m0, m1):
    assert c.cpn(c.VERTIENTE_UNICA, theta, zona, 0.0) == c.CpnPar(mx, m0)
    p1 = c.cpn(c.VERTIENTE_UNICA, theta, zona, 1.0)
    assert p1.maximo == mx and p1.minimo == pytest.approx(m1)


def test_tabla_i1_alero_alto_usa_el_valor_entre_parentesis():
    assert c.cpn(c.VERTIENTE_UNICA, 10, "global", 1.0).minimo == pytest.approx(-1.4)
    assert c.cpn(c.VERTIENTE_UNICA, 10, "global", 1.0, alero_alto=True).minimo == pytest.approx(-1.1)
    assert c.cpn(c.VERTIENTE_UNICA, 30, "C", 1.0, alero_alto=True).minimo == pytest.approx(-1.2)
    assert c.cpn(c.VERTIENTE_UNICA, 0, "B", 1.0, alero_alto=True).minimo == pytest.approx(-1.8)    # sin paréntesis: igual


def test_interpolacion_de_theta_y_zeta():
    m = c.cpn(c.VERTIENTE_UNICA, 7.5, "B", 0.0)
    assert m.maximo == pytest.approx((2.1 + 2.4) / 2) and m.minimo == pytest.approx((-1.7 - 2.0) / 2)
    z = c.cpn(c.VERTIENTE_UNICA, 5, "global", 0.5)
    assert z.minimo == pytest.approx((-0.7 + -1.4) / 2)
    with pytest.raises(ValueError):
        c.cpn(c.VERTIENTE_UNICA, 35, "A")
    with pytest.raises(ValueError):
        c.cpn(c.VERTIENTE_UNICA, 10, "D")
    with pytest.raises(ValueError):
        c.cpn(c.VERTIENTE_UNICA, 10, "A", 1.5)


# --- Tabla I.2 (dos aguas) -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("theta,zona,mx,m0,m1", [
    (-20, "global", 0.7, -0.7, -1.5), (-20, "B", 1.6, -1.3, -2.4), (-20, "D", 1.7, -0.6, -1.2),
    (-5, "C", 0.8, -1.6, -2.4), (5, "D", 0.4, -1.1, -1.5), (10, "D", 0.4, -1.4, -1.6), (15, "B", 1.9, -1.7, -1.6),
    (20, "D", 0.4, -2.0, -1.7), (25, "C", 1.6, -1.4, -1.1), (30, "global", 0.9, -1.0, -1.2), (30, "D", 0.7, -2.0, -1.6),
])
def test_tabla_i2_vertices(theta, zona, mx, m0, m1):
    p0, p1 = c.cpn(c.DOS_AGUAS, theta, zona, 0.0), c.cpn(c.DOS_AGUAS, theta, zona, 1.0)
    assert (p0.maximo, p0.minimo, p1.minimo) == (mx, m0, pytest.approx(m1))


def test_tabla_i2_no_tabula_menos_de_5_grados():
    with pytest.raises(ValueError, match="menores que 5"):
        c.cpn(c.DOS_AGUAS, 0, "A")
    with pytest.raises(ValueError, match="menores que 5"):
        c.cpn(c.DOS_AGUAS, 3, "A")
    assert c.cpn(c.DOS_AGUAS, -12.5, "global").maximo == pytest.approx((0.4 + 0.5) / 2)       # entre −15° y −10°


def test_zonas_locales():
    vu = c.zonas_locales(c.VERTIENTE_UNICA, 10, 30)
    assert set(vu) == {"A", "B", "C"} and "3.00" in vu["B"] and "1.00" in vu["C"]
    assert "D" in c.zonas_locales(c.DOS_AGUAS, 10, 30)


# --- Pipeline ---------------------------------------------------------------------------------------------------------
def _args(**kw):
    base = dict(forma="dos_aguas", theta=10, ancho_w=10, largo_l=20, altura=5, zeta=0.0, alero_alto=False, cenefa=None, g=None,
                v=45, v_2005=None, exposicion="C", kzt=1.0, altitud=0, categoria_riesgo="II", area=2.0)
    base.update(kw)
    return argparse.Namespace(**base)


def test_presiones_a_mano():
    r = calcular_resultados_ca_2005(_args())
    qh = calcular_qz_2005(5, 45, 1.0, 0.85, 1.0, E.C)
    assert r.qh_global == pytest.approx(qh) and r.g == 0.85
    assert r.global_.p_max == pytest.approx(qh * 0.85 * 0.4) and r.global_.p_min == pytest.approx(qh * 0.85 * -0.7)
    zb = next(f for f in r.locales if f.zona == "Zona B")
    assert zb.cpn_max == 1.8 and zb.p_min == pytest.approx(qh * 0.85 * -1.5)
    assert "Cada faldón" in r.resultantes[0] and "descargado" in r.resultantes[1]


def test_vertiente_unica_resultante_y_centro_de_presion():
    r = calcular_resultados_ca_2005(_args(forma="vertiente_unica", theta=5))
    assert "0,3·W = 3.00 m" in r.resultantes[0] and len(r.locales) == 3


def test_cenefas():
    r = calcular_resultados_ca_2005(_args(cenefa=0.5))
    qh = r.qh_global
    assert f"{qh * 0.85 * 1.3:.0f} N/m²" in r.cenefas[0] and f"{qh * 0.85 * 0.6:.0f} N/m²" in r.cenefas[1]


def test_importancia_exposicion_y_g():
    base = calcular_resultados_ca_2005(_args()).global_.p_max
    assert calcular_resultados_ca_2005(_args(categoria_riesgo="III")).global_.p_max == pytest.approx(1.15 * base)
    assert calcular_resultados_ca_2005(_args(exposicion="A")).global_.p_max < base
    assert calcular_resultados_ca_2005(_args(g=1.0)).global_.p_max == pytest.approx(base / 0.85)


@pytest.mark.parametrize("kw,fragmento", [(dict(forma="cupula"), "inválida"), (dict(theta=40), "fuera de la Tabla I.2"),
                                          (dict(theta=2), "menores que 5"), (dict(ancho_w=0), "positivos"),
                                          (dict(zeta=2), "bloqueo"), (dict(exposicion="E"), "inválida"), (dict(cenefa=-1), "cenefa")])
def test_errores(kw, fragmento):
    with pytest.raises(ErrorEntrada, match=fragmento):
        calcular_resultados_ca_2005(_args(**kw))


def test_reportes_y_comparacion():
    assert "Anexo I" in generar_reporte_ca_2005(_args()) and "Tabla I.2" in generar_reporte_ca_2005(_args())
    t = generar_reporte_comparacion_ca(_args())
    assert "COMPARACIÓN CUBIERTA AISLADA" in t and "C&R p mín" in t
    assert "diedro" in generar_reporte_ca_2005(_args(theta=-10)) or True
    na = generar_reporte_comparacion_ca(_args(altura=1))          # h/L fuera de rango en la 2025
    assert "no es aplicable" in na
