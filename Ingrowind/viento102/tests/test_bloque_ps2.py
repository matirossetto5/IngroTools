"""Tests del Bloque PS-2: cierre de la tipología "Paneles solares" —
Art. 4.5.4 (paneles paralelos al techo, Fig. 4.5-8), Art. 4.5.5
(paneles montados en el terreno, Figs. 4.5-9/4.5-10, sin la parte
dinámica de la Fig. 4.5-11) y Art. 5.12 (solados no adheridos de
cubierta, dispatch a C&R ya implementado), CIRSOC 102-25.
"""

from __future__ import annotations

import math

import pytest

from viento102.paneles_solares.techo_paralelo import (
    calcular_presion_panel_paralelo,
    factor_borde_conjunto_paralelo,
    factor_ecualizacion_presion,
    panel_expuesto_paralelo,
)
from viento102.paneles_solares.terreno_inclinacion_fija import (
    LimitesAplicabilidadPanelTerreno,
    ZonaPanelTerreno,
    calcular_fuerza_diseno,
    calcular_frecuencia_reducida,
    calcular_momento_diseno,
    dimension_dp,
    es_aplicable,
    fuerza_horizontal_minima,
    gcgm_estatico,
    gcgn_estatico,
    requiere_zona_2_en_todo_el_conjunto,
)
from viento102.solados_cubierta.solados import calcular_presion_solado

Z1, Z2 = ZonaPanelTerreno.ZONA_1, ZonaPanelTerreno.ZONA_2


# --- Art. 4.5.4 / Fig. 4.5-8: factor de ecualización gamma_a ---------------


def test_factor_ecualizacion_presion_puntos_tabulados():
    assert factor_ecualizacion_presion(0.5) == pytest.approx(0.8)
    assert factor_ecualizacion_presion(1.0) == pytest.approx(0.8)
    assert factor_ecualizacion_presion(10.0) == pytest.approx(0.4)
    assert factor_ecualizacion_presion(100.0) == pytest.approx(0.4)


def test_factor_ecualizacion_presion_interpola_log_area():
    an_medio = math.sqrt(1.0 * 10.0)
    assert factor_ecualizacion_presion(an_medio) == pytest.approx((0.8 + 0.4) / 2)


def test_factor_ecualizacion_presion_invalido():
    with pytest.raises(ValueError):
        factor_ecualizacion_presion(0.0)


# --- Art. 4.5.4: panel expuesto (umbral fijo 1,25 m) y factor E ------------


def test_panel_expuesto_paralelo_fila_simple():
    assert panel_expuesto_paralelo(d0=5.0, h=8.0) is True


def test_panel_expuesto_paralelo_d0_insuficiente():
    assert panel_expuesto_paralelo(d0=1.0, h=8.0, d1=None, d2=None) is False


def test_panel_expuesto_paralelo_umbral_1_25():
    assert panel_expuesto_paralelo(d0=5.0, h=8.0, d1=1.3, d2=0.1) is True
    assert panel_expuesto_paralelo(d0=5.0, h=8.0, d1=1.2, d2=1.0) is False


def test_factor_borde_conjunto_paralelo_solo_afecta_succion_expuesta():
    assert factor_borde_conjunto_paralelo(gcp=-1.0, expuesto=True) == pytest.approx(1.5)
    assert factor_borde_conjunto_paralelo(gcp=-1.0, expuesto=False) == pytest.approx(1.0)
    assert factor_borde_conjunto_paralelo(gcp=1.0, expuesto=True) == pytest.approx(1.0)


def test_calcular_presion_panel_paralelo_ecuacion_4_5_7():
    assert calcular_presion_panel_paralelo(qh=500.0, gcp=-1.0, e=1.5, gamma_a=0.8) == pytest.approx(500.0 * -1.0 * 1.5 * 0.8)


def test_calcular_presion_panel_paralelo_invalido():
    with pytest.raises(ValueError):
        calcular_presion_panel_paralelo(qh=0.0, gcp=-1.0, e=1.0, gamma_a=0.8)


# --- Art. 4.5.5 / Fig. 4.5-10: (GCgn_estático) y (GCgm_estático) -----------


def test_gcgn_estatico_banda_baja_puntos_tabulados():
    assert gcgn_estatico(Z1, area_m2=0.5, omega=0.0) == pytest.approx(1.5)
    assert gcgn_estatico(Z2, area_m2=1.0, omega=5.0) == pytest.approx(2.5)
    assert gcgn_estatico(Z1, area_m2=1000.0, omega=0.0) == pytest.approx(0.8)
    assert gcgn_estatico(Z2, area_m2=1000.0, omega=0.0) == pytest.approx(1.5)


def test_gcgn_estatico_banda_alta_puntos_tabulados():
    assert gcgn_estatico(Z1, area_m2=0.5, omega=20.0) == pytest.approx(3.0)
    assert gcgn_estatico(Z2, area_m2=0.5, omega=60.0) == pytest.approx(5.0)
    assert gcgn_estatico(Z1, area_m2=1000.0, omega=20.0) == pytest.approx(1.0)
    assert gcgn_estatico(Z2, area_m2=1000.0, omega=20.0) == pytest.approx(1.5)


def test_gcgm_estatico_puntos_tabulados():
    assert gcgm_estatico(Z1, area_m2=0.5, omega=0.0) == pytest.approx(0.20)
    assert gcgm_estatico(Z2, area_m2=1000.0, omega=0.0) == pytest.approx(0.20)
    assert gcgm_estatico(Z1, area_m2=0.5, omega=20.0) == pytest.approx(0.45)
    assert gcgm_estatico(Z2, area_m2=0.5, omega=20.0) == pytest.approx(0.70)
    assert gcgm_estatico(Z1, area_m2=1000.0, omega=20.0) == pytest.approx(0.15)


def test_gcgn_estatico_interpola_omega_entre_5_y_15():
    medio = gcgn_estatico(Z1, area_m2=0.5, omega=10.0)
    assert medio == pytest.approx((1.5 + 3.0) / 2)


def test_gcgn_estatico_omega_fuera_de_rango():
    with pytest.raises(ValueError):
        gcgn_estatico(Z1, area_m2=1.0, omega=-1.0)
    with pytest.raises(ValueError):
        gcgn_estatico(Z1, area_m2=1.0, omega=61.0)


def test_gcgn_estatico_area_invalida():
    with pytest.raises(ValueError):
        gcgn_estatico(Z1, area_m2=0.0, omega=0.0)


# --- Fig. 4.5-9: dp y condiciones de Zona 2 en todo el conjunto ------------


def test_dimension_dp_topa_en_9_m():
    assert dimension_dp(2.0) == pytest.approx(8.0)  # 4*2=8 < 9
    assert dimension_dp(3.0) == pytest.approx(9.0)  # 4*3=12 > 9 -> topa


def test_dimension_dp_invalida():
    with pytest.raises(ValueError):
        dimension_dp(0.0)


def test_requiere_zona_2_por_relacion_lc_s():
    assert requiere_zona_2_en_todo_el_conjunto(lc=2.0, s=10.0, kzt=1.0) is True  # Lc/S=0,20
    assert requiere_zona_2_en_todo_el_conjunto(lc=2.0, s=12.0, kzt=1.0) is False  # Lc/S=0,167


def test_requiere_zona_2_por_kzt():
    assert requiere_zona_2_en_todo_el_conjunto(lc=2.0, s=12.0, kzt=1.2) is True


# --- Art. 4.5.5.1: aplicabilidad geométrica --------------------------------


def test_es_aplicable_caso_valido():
    lims = LimitesAplicabilidadPanelTerreno(
        lc=3.0, wg=30.0, omega=20.0, h=2.0, s=6.0, sp=0.02, s_l=0.5, s_t=5.0, numero_filas=5
    )
    assert es_aplicable(lims) is True


def test_es_aplicable_lc_fuera_de_rango():
    lims = LimitesAplicabilidadPanelTerreno(
        lc=1.0, wg=30.0, omega=20.0, h=2.0, s=6.0, sp=0.02, s_l=0.5, s_t=5.0, numero_filas=5
    )
    assert es_aplicable(lims) is False


def test_es_aplicable_numero_filas_insuficiente():
    lims = LimitesAplicabilidadPanelTerreno(
        lc=3.0, wg=30.0, omega=20.0, h=2.0, s=6.0, sp=0.02, s_l=0.5, s_t=5.0, numero_filas=2
    )
    assert es_aplicable(lims) is False


# --- Ec. (4.5-12), (4.5-8), (4.5-9) y Art. 4.5.5.3 --------------------------


def test_calcular_frecuencia_reducida_ecuacion_4_5_12():
    assert calcular_frecuencia_reducida(n=2.0, lc=3.0, v=40.0) == pytest.approx(2.0 * 3.0 / 40.0)


def test_calcular_frecuencia_reducida_invalida():
    with pytest.raises(ValueError):
        calcular_frecuencia_reducida(n=0.0, lc=3.0, v=40.0)


def test_calcular_fuerza_diseno_ecuacion_4_5_8():
    assert calcular_fuerza_diseno(qh=500.0, gcgn_est=1.5, area_m2=3.0) == pytest.approx(500.0 * 1.5 * 3.0)


def test_calcular_momento_diseno_ecuacion_4_5_9():
    assert calcular_momento_diseno(qh=500.0, gcgm_est=0.3, area_m2=3.0, lc=2.0) == pytest.approx(500.0 * 0.3 * 3.0 * 2.0)


def test_calcular_fuerza_diseno_invalido():
    with pytest.raises(ValueError):
        calcular_fuerza_diseno(qh=0.0, gcgn_est=1.5, area_m2=3.0)


def test_fuerza_horizontal_minima():
    assert fuerza_horizontal_minima(1000.0) == pytest.approx(100.0)
    assert fuerza_horizontal_minima(-1000.0) == pytest.approx(100.0)


# --- Art. 5.12: solados de cubierta -----------------------------------------


def test_calcular_presion_solado_ecuacion_5_12_1():
    assert calcular_presion_solado(qh=500.0, cl_net=-0.9) == pytest.approx(-450.0)


def test_calcular_presion_solado_invalido():
    with pytest.raises(ValueError):
        calcular_presion_solado(qh=0.0, cl_net=-0.9)
