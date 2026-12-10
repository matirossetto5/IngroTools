"""Cartel libre lleno según CIRSOC 102-2005 (Art. 5.13, Ec. 20, Tabla 11) y su comparación con la 2025."""

import argparse

import pytest

from gui.ejecutar_cartel_2005 import (
    calcular_comparacion_cartel,
    calcular_resultados_cartel_2005,
    generar_reporte_cartel_2005,
    generar_reporte_comparacion_cartel,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.cartel_2005 import coeficientes as c
from viento102.edificio_sprfv_2005.constantes import ExposicionA05 as E
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_qz_2005


@pytest.mark.parametrize("nu,cf", [(1, 1.2), (3, 1.2), (4, 1.25), (5, 1.3), (8, 1.4), (10, 1.5), (20, 1.75), (30, 1.85), (40, 2.0), (99, 2.0)])
def test_tabla_11_a_nivel_del_terreno(nu, cf):
    cf_, cond, rel = c.cf_cartel_2005(1.0, nu, 1.0 * nu)       # h = s: apoyado en el terreno
    assert cf_ == pytest.approx(cf) and "terreno" in cond and rel == pytest.approx(nu)


@pytest.mark.parametrize("mn,cf", [(1, 1.2), (6, 1.2), (8, 1.25), (10, 1.3), (16, 1.4), (20, 1.5), (40, 1.75), (60, 1.85), (80, 2.0), (200, 2.0)])
def test_tabla_11_sobre_el_nivel(mn, cf):
    cf_, cond, _ = c.cf_cartel_2005(mn, 1.0, 10.0)
    assert cf_ == pytest.approx(cf) and cond.startswith("sobre")


def test_nota_3_limite_a_nivel_del_terreno():
    assert c.esta_a_nivel_del_terreno(4.9, 4.0) and not c.esta_a_nivel_del_terreno(5.0, 4.0)      # h − s < 0,25·s
    assert c.cf_cartel_2005(10, 2, 2.4)[1].startswith("a nivel")                                    # sobre = (10/2=5, M/N) no se usa
    with pytest.raises(ValueError):
        c.cf_cartel_2005(0, 1, 1)


def _args(**kw):
    base = dict(ancho=12, alto=3, altura=8, solidez=None, espesor=None, g=None, v=45, v_2005=None, exposicion="C",
                kzt=1.0, altitud=0, categoria_riesgo="II")
    base.update(kw)
    return argparse.Namespace(**base)


def test_fuerza_a_mano_con_qz_al_baricentro():
    r = calcular_resultados_cartel_2005(_args())
    qz = calcular_qz_2005(6.5, 45, 1.0, 0.85, 1.0, E.C)
    assert r.z_baricentro == 6.5 and r.qz == pytest.approx(qz) and r.cf == pytest.approx(1.2)      # M/N = 4 ≤ 6
    assert r.fuerza_n == pytest.approx(qz * 0.85 * 1.2 * 36) and r.excentricidad_m == pytest.approx(2.4)
    assert r.fuerza_ab_n == r.fuerza_n and r.qh == r.qz and r.caso_c == []


def test_importancia_exposicion_y_v_propia():
    base = calcular_resultados_cartel_2005(_args()).fuerza_n
    assert calcular_resultados_cartel_2005(_args(categoria_riesgo="III")).fuerza_n == pytest.approx(1.15 * base)
    assert calcular_resultados_cartel_2005(_args(v_2005=40)).fuerza_n == pytest.approx(base * (40 / 45) ** 2)
    assert calcular_resultados_cartel_2005(_args(exposicion="A")).fuerza_n < base


@pytest.mark.parametrize("kw,fragmento", [(dict(alto=9), "mayor que h"), (dict(ancho=0), "positivos"), (dict(exposicion="E"), "inválida"),
                                          (dict(solidez=0.5), "0,70"), (dict(kzt=9), "Kzt")])
def test_errores(kw, fragmento):
    with pytest.raises(ErrorEntrada, match=fragmento):
        calcular_resultados_cartel_2005(_args(**kw))


def test_solidez_y_espesor_avisan():
    av = " ".join(calcular_resultados_cartel_2005(_args(solidez=0.8, espesor=0.3)).avisos)
    assert "sin reducción" in av and "dos caras" in av


def test_reportes_y_comparacion():
    assert "Tabla 11" in generar_reporte_cartel_2005(_args())
    r05, r25 = calcular_comparacion_cartel(_args(exposicion="A"))
    assert r25.args.exposicion == "B" and r25.caso_c                   # B/s = 4 ≥ 2 → la 2025 exige Caso C
    t = generar_reporte_comparacion_cartel(_args())
    assert "COMPARACIÓN CARTEL" in t and "Caso C" in t
    assert r05.fuerza_n < calcular_comparacion_cartel(_args())[1].fuerza_ab_n      # Cf 2025 > Cf 2005 en este caso
