"""Tests del Bloque CA-1 (Art. 5.5, Cap. 5, Parte 3 "Edificios
abiertos"): C&R de cubierta aislada, CIRSOC 102-25.

Los valores esperados se transcribieron de las Figuras 5.5-1, 5.5-2 y
5.5-3 (imagen renderizada del PDF, págs. Cap.5-184 a 186), celda por
celda -- estas tres figuras traen tabla explícita, no hubo que leer
curvas por píxeles.
"""

from __future__ import annotations

import pytest

from viento102.cubierta_aislada.coeficientes_presion_ca import (
    ZonaCubiertaAislada,
    cn_dos_aguas,
    cn_dos_aguas_diedro_negativo,
    cn_vertiente_unica,
)
from viento102.cubierta_aislada.ensamblado_ca import calcular_presion_cn, es_aplicable
from viento102.cubierta_aislada.zonificacion_ca import calcular_a_cubierta_aislada

Z1, Z2, Z3 = ZonaCubiertaAislada.ZONA_1, ZonaCubiertaAislada.ZONA_2, ZonaCubiertaAislada.ZONA_3


# --- zonificacion_ca.calcular_a_cubierta_aislada --------------------------


def test_calcular_a_caso_base():
    # menor_dimension=20, h=5: 10%*20=2.0, 0.4*5=2.0 -> min=2.0; piso=max(0.8,1)=1 -> a=2.0
    assert calcular_a_cubierta_aislada(20.0, 5.0) == pytest.approx(2.0)


def test_calcular_a_gobernado_por_piso_de_1m():
    # menor_dimension=5, h=1: 10%*5=0.5, 0.4*1=0.4 -> min=0.4; piso=max(0.2,1)=1 -> a=1.0
    assert calcular_a_cubierta_aislada(5.0, 1.0) == pytest.approx(1.0)


def test_calcular_a_gobernado_por_piso_del_4pct():
    # menor_dimension=100, h=1: 10%*100=10, 0.4*1=0.4 -> min=0.4; piso=max(4,1)=4 -> a=4.0
    assert calcular_a_cubierta_aislada(100.0, 1.0) == pytest.approx(4.0)


def test_calcular_a_valores_invalidos():
    with pytest.raises(ValueError):
        calcular_a_cubierta_aislada(0.0, 5.0)
    with pytest.raises(ValueError):
        calcular_a_cubierta_aislada(10.0, 0.0)


# --- coeficientes_presion_ca: puntos tabulados exactos, sin bloqueo -------


@pytest.mark.parametrize(
    "zona, area_efectiva_m2, esperado_pos, esperado_neg",
    [
        (Z3, 0.5, 2.4, -3.3),  # banda <= a^2 (a=1 en estos tests)
        (Z2, 0.5, 1.8, -1.7),
        (Z1, 0.5, 1.2, -1.1),
        (Z3, 2.0, 1.8, -1.7),  # banda a^2 - 4a^2
        (Z2, 2.0, 1.8, -1.7),
        (Z1, 2.0, 1.2, -1.1),
        (Z3, 5.0, 1.2, -1.1),  # banda > 4a^2
        (Z2, 5.0, 1.2, -1.1),
        (Z1, 5.0, 1.2, -1.1),
    ],
)
def test_cn_vertiente_unica_theta_0_sin_bloqueo(zona, area_efectiva_m2, esperado_pos, esperado_neg):
    caso = cn_vertiente_unica(theta=0.0, area_efectiva_m2=area_efectiva_m2, a=1.0, zona=zona)
    assert caso.positivo == pytest.approx(esperado_pos)
    assert caso.negativo == pytest.approx(esperado_neg)


def test_cn_vertiente_unica_theta_45_con_bloqueo():
    caso = cn_vertiente_unica(theta=45.0, area_efectiva_m2=0.5, a=1.0, zona=Z3, bloqueo=True)
    assert caso.positivo == pytest.approx(4.2)
    assert caso.negativo == pytest.approx(-3.8)


def test_cn_dos_aguas_theta_30_sin_bloqueo():
    caso = cn_dos_aguas(theta=30.0, area_efectiva_m2=0.5, a=1.0, zona=Z1)
    assert caso.positivo == pytest.approx(1.3)
    assert caso.negativo == pytest.approx(-0.9)


def test_cn_dos_aguas_diedro_negativo_theta_15_con_bloqueo():
    caso = cn_dos_aguas_diedro_negativo(theta=15.0, area_efectiva_m2=10.0, a=1.0, zona=Z2, bloqueo=True)
    assert caso.positivo == pytest.approx(0.5)
    assert caso.negativo == pytest.approx(-1.2)


# --- interpolación lineal en theta (Nota 3) -------------------------------


def test_cn_interpola_linealmente_en_theta():
    # Entre theta=0 (2.4/-3.3) y theta=7.5 (3.2/-4.2), banda <= a^2, Zona 3, sin bloqueo.
    caso = cn_vertiente_unica(theta=3.75, area_efectiva_m2=0.5, a=1.0, zona=Z3)
    assert caso.positivo == pytest.approx((2.4 + 3.2) / 2)
    assert caso.negativo == pytest.approx((-3.3 + -4.2) / 2)


def test_cn_en_punto_tabulado_exacto_no_se_ve_afectado_por_interpolacion():
    caso = cn_vertiente_unica(theta=30.0, area_efectiva_m2=0.5, a=1.0, zona=Z2)
    assert caso.positivo == pytest.approx(3.9)
    assert caso.negativo == pytest.approx(-3.8)


def test_cn_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        cn_vertiente_unica(theta=50.0, area_efectiva_m2=0.5, a=1.0, zona=Z1)
    with pytest.raises(ValueError):
        cn_vertiente_unica(theta=-1.0, area_efectiva_m2=0.5, a=1.0, zona=Z1)


# --- ensamblado_ca ---------------------------------------------------------


def test_es_aplicable_dentro_de_rango():
    assert es_aplicable(h=10.0, l=20.0, theta=20.0) is True  # h/L=0.5


def test_es_aplicable_fuera_de_rango_h_l():
    assert es_aplicable(h=1.0, l=20.0, theta=20.0) is False  # h/L=0.05 < 0.25
    assert es_aplicable(h=25.0, l=20.0, theta=20.0) is False  # h/L=1.25 > 1.0


def test_es_aplicable_fuera_de_rango_theta():
    assert es_aplicable(h=10.0, l=20.0, theta=50.0) is False


def test_calcular_presion_cn_ecuacion_5_5_1():
    caso = cn_vertiente_unica(theta=0.0, area_efectiva_m2=0.5, a=1.0, zona=Z3)  # 2.4 / -3.3
    presiones = calcular_presion_cn(qh=500.0, g=0.85, cn=caso)
    assert presiones.positiva == pytest.approx(500.0 * 0.85 * 2.4)
    assert presiones.negativa == pytest.approx(500.0 * 0.85 * -3.3)


def test_calcular_presion_cn_qh_invalido():
    caso = cn_vertiente_unica(theta=0.0, area_efectiva_m2=0.5, a=1.0, zona=Z1)
    with pytest.raises(ValueError):
        calcular_presion_cn(qh=0.0, g=0.85, cn=caso)
