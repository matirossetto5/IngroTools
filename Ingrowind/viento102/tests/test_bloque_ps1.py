"""Tests del Bloque PS-1 (Art. 4.5.3 del Cap. 4, con dispatch del
Art. 5.11 del Cap. 5): paneles solares de bajo perfil sobre techos con
theta<=7°, CIRSOC 102-25.

Valores esperados transcriptos de la Fig. 4.5-7 (págs. Cap.4-129/130
del PDF): los puntos de An<=1 se leyeron por inspección visual directa
contra la grilla (cada curva arranca exactamente sobre una línea de
grilla), y los puntos de An=500 y An=5000 son los valores IMPRESOS
como texto en los recuadros de la propia figura (no hizo falta
pixel-conteo para esos dos).
"""

from __future__ import annotations

import pytest

from viento102.paneles_solares.techo_bajo_perfil import (
    ZonaPanelTecho,
    area_viento_normalizada,
    calcular_gcrn,
    calcular_presion_panel,
    factor_altura_parapeto,
    factor_longitud_cuerda,
    gcrn_nom,
    panel_expuesto,
)

Z1, Z2, Z3 = ZonaPanelTecho.ZONA_1, ZonaPanelTecho.ZONA_2, ZonaPanelTecho.ZONA_3


# --- Fig. 4.5-7: (GCrn)nom, banda baja (0<=omega<=5) -----------------------


def test_gcrn_nom_baja_puntos_tabulados_an_bajo():
    assert gcrn_nom(Z1, an=0.5, omega=0.0) == pytest.approx(1.5)
    assert gcrn_nom(Z2, an=1.0, omega=5.0) == pytest.approx(2.0)
    assert gcrn_nom(Z3, an=0.1, omega=0.0) == pytest.approx(2.3)


def test_gcrn_nom_baja_puntos_tabulados_an_500_y_5000():
    assert gcrn_nom(Z1, an=500.0, omega=0.0) == pytest.approx(0.35)
    assert gcrn_nom(Z2, an=500.0, omega=0.0) == pytest.approx(0.45)
    assert gcrn_nom(Z3, an=500.0, omega=0.0) == pytest.approx(0.50)
    assert gcrn_nom(Z1, an=5000.0, omega=0.0) == pytest.approx(0.10)
    assert gcrn_nom(Z2, an=5000.0, omega=0.0) == pytest.approx(0.10)
    assert gcrn_nom(Z3, an=5000.0, omega=0.0) == pytest.approx(0.15)


# --- Fig. 4.5-7: (GCrn)nom, banda alta (15<=omega<=35) ---------------------


def test_gcrn_nom_alta_puntos_tabulados():
    assert gcrn_nom(Z1, an=0.5, omega=15.0) == pytest.approx(2.0)
    assert gcrn_nom(Z2, an=0.5, omega=35.0) == pytest.approx(2.9)
    assert gcrn_nom(Z3, an=0.5, omega=20.0) == pytest.approx(3.5)

    assert gcrn_nom(Z1, an=500.0, omega=20.0) == pytest.approx(0.56)
    assert gcrn_nom(Z2, an=500.0, omega=20.0) == pytest.approx(0.65)
    assert gcrn_nom(Z3, an=500.0, omega=20.0) == pytest.approx(0.80)

    assert gcrn_nom(Z1, an=5000.0, omega=20.0) == pytest.approx(0.30)
    assert gcrn_nom(Z2, an=5000.0, omega=20.0) == pytest.approx(0.40)
    assert gcrn_nom(Z3, an=5000.0, omega=20.0) == pytest.approx(0.50)


# --- Nota 2: interpolación lineal en omega, 5°<omega<15° -------------------


def test_gcrn_nom_interpola_omega_entre_5_y_15():
    medio = gcrn_nom(Z1, an=1.0, omega=10.0)
    assert medio == pytest.approx((1.5 + 2.0) / 2)


def test_gcrn_nom_omega_fuera_de_rango():
    with pytest.raises(ValueError):
        gcrn_nom(Z1, an=1.0, omega=-1.0)
    with pytest.raises(ValueError):
        gcrn_nom(Z1, an=1.0, omega=40.0)


def test_gcrn_nom_an_invalido():
    with pytest.raises(ValueError):
        gcrn_nom(Z1, an=0.0, omega=0.0)


def test_gcrn_nom_interpola_log_area_dentro_de_una_banda():
    import math

    an_medio = 500.0 * math.sqrt(10.0)  # mitad de camino en log10 entre 500 y 5000
    medio = gcrn_nom(Z2, an=an_medio, omega=0.0)
    assert medio == pytest.approx((0.45 + 0.10) / 2)


# --- Nota 3: área de viento normalizada -------------------------------------


def test_area_viento_normalizada_lb_desde_ws():
    # Lb=min(0,4*sqrt(h*WL), h, WS): con WS chico, Lb=WS.
    an = area_viento_normalizada(area_m2=2.0, h=8.0, w_l=30.0, w_s=5.0)
    assert an == pytest.approx(2.0 * (1000.0 / max(5.0, 4.5) ** 2))


def test_area_viento_normalizada_lb_piso_4_5():
    # Lb calculado da menos de 4,5 -> se satura a 4,5.
    an = area_viento_normalizada(area_m2=2.0, h=1.0, w_l=1.0, w_s=1.0)
    assert an == pytest.approx(2.0 * (1000.0 / 4.5**2))


def test_area_viento_normalizada_invalida():
    with pytest.raises(ValueError):
        area_viento_normalizada(area_m2=0.0, h=8.0, w_l=30.0, w_s=15.0)


# --- Ec. (4.5-6): factores gamma_p, gamma_c ---------------------------------


def test_factor_altura_parapeto_puntos():
    assert factor_altura_parapeto(hpt=0.0, h=6.0) == pytest.approx(0.9)
    assert factor_altura_parapeto(hpt=1.8, h=6.0) == pytest.approx(1.2)  # topa en 1,2
    assert factor_altura_parapeto(hpt=0.6, h=6.0) == pytest.approx(1.0)


def test_factor_altura_parapeto_invalido():
    with pytest.raises(ValueError):
        factor_altura_parapeto(hpt=-1.0, h=6.0)
    with pytest.raises(ValueError):
        factor_altura_parapeto(hpt=0.0, h=0.0)


def test_factor_longitud_cuerda_siempre_0_8_en_rango_valido():
    # Dentro de Lp<=2,10 m (campo de aplicación del Art. 4.5.3), el
    # máximo con 0,8 domina siempre.
    assert factor_longitud_cuerda(0.0) == pytest.approx(0.8)
    assert factor_longitud_cuerda(2.10) == pytest.approx(0.8)


def test_factor_longitud_cuerda_fuera_de_rango_normativo():
    # Fuera del campo de aplicación (Lp>3,33 m aprox.), la fórmula
    # cruza a la rama 0,6+0,06*Lp.
    assert factor_longitud_cuerda(10.0) == pytest.approx(0.6 + 0.06 * 10.0)


def test_factor_longitud_cuerda_invalido():
    with pytest.raises(ValueError):
        factor_longitud_cuerda(-1.0)


# --- Definición de panel expuesto -------------------------------------------


def test_panel_expuesto_fila_simple_d1_d2_indefinidos():
    assert panel_expuesto(d0=5.0, h=8.0, h2=1.0) is True


def test_panel_expuesto_d0_insuficiente():
    assert panel_expuesto(d0=1.0, h=8.0, h2=1.0, d1=None, d2=None) is False


def test_panel_expuesto_condiciones_d1_d2():
    umbral = max(4.0 * 1.0, 1.25)
    assert panel_expuesto(d0=5.0, h=8.0, h2=1.0, d1=umbral + 0.1, d2=0.1) is True
    assert panel_expuesto(d0=5.0, h=8.0, h2=1.0, d1=0.1, d2=0.1) is False


def test_panel_expuesto_invalido():
    with pytest.raises(ValueError):
        panel_expuesto(d0=5.0, h=0.0, h2=1.0)


# --- Ec. (4.5-6) combinada y Ec. (4.5-5) -------------------------------------


def test_calcular_gcrn_no_expuesto_gamma_e_uno_en_ambos_casos():
    caso = calcular_gcrn(Z1, an=1.0, omega=0.0, hpt=0.0, h=6.0, lp=2.0, expuesto=False)
    p = factor_altura_parapeto(0.0, 6.0)
    c = factor_longitud_cuerda(2.0)
    nom = gcrn_nom(Z1, 1.0, 0.0)
    assert caso.positivo == pytest.approx(p * c * nom)
    assert caso.negativo == pytest.approx(-(p * c * nom))


def test_calcular_gcrn_expuesto_gamma_e_solo_afecta_negativo():
    caso = calcular_gcrn(Z1, an=1.0, omega=0.0, hpt=0.0, h=6.0, lp=2.0, expuesto=True)
    p = factor_altura_parapeto(0.0, 6.0)
    c = factor_longitud_cuerda(2.0)
    nom = gcrn_nom(Z1, 1.0, 0.0)
    assert caso.positivo == pytest.approx(p * c * nom)  # gamma_E=1,0 para carga hacia abajo
    assert caso.negativo == pytest.approx(-(p * c * 1.5 * nom))  # gamma_E=1,5 en levantamiento


def test_calcular_presion_panel_ecuacion_4_5_5():
    assert calcular_presion_panel(qh=500.0, gcrn=1.2) == pytest.approx(600.0)
    assert calcular_presion_panel(qh=500.0, gcrn=-0.8) == pytest.approx(-400.0)


def test_calcular_presion_panel_invalido():
    with pytest.raises(ValueError):
        calcular_presion_panel(qh=0.0, gcrn=1.0)
