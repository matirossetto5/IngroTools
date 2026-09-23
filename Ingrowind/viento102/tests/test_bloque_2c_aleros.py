"""Tests del Bloque 2c (Art. 5.9): aleros adosados a paredes de
edificios, CIRSOC 102-25, Cap. 5.

Los valores esperados se transcribieron de las Tablas C 5.9-1 a
C 5.9-4 (texto extraído del PDF, págs. Cap.5-156 a 158), no de
memoria. A diferencia de casi todas las demás figuras del Cap. 5,
estas tablas SÍ traen fórmulas explícitas (no hubo que leer gráficos).
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.parte4_aleros import (
    SuperficieAlero,
    calcular_presion_alero_adosado,
    gcp_alero_adosado_neto_h20,
    gcp_alero_adosado_neto_h_mayor_20,
    gcp_alero_adosado_neto_interpolado,
    gcp_alero_adosado_por_superficie_h20,
    gcp_alero_adosado_por_superficie_h_mayor_20,
    gcp_alero_adosado_por_superficie_interpolado,
)


# --- h<=20 m, por superficie (Tabla C 5.9-1) -----------------------------


@pytest.mark.parametrize(
    "superficie, area_m2, esperado",
    [
        (SuperficieAlero.SUPERIOR, 1.0, -1.15),
        (SuperficieAlero.SUPERIOR, 10.0, -0.75),
        (SuperficieAlero.INFERIOR, 1.0, -0.8),
        (SuperficieAlero.INFERIOR, 10.0, -0.65),
    ],
)
def test_gcp_alero_h20_por_superficie_negativo(superficie, area_m2, esperado):
    caso = gcp_alero_adosado_por_superficie_h20(superficie, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_alero_h20_por_superficie_positivo_comun():
    assert gcp_alero_adosado_por_superficie_h20(SuperficieAlero.SUPERIOR, 1.0).positivo == pytest.approx(0.8)
    assert gcp_alero_adosado_por_superficie_h20(SuperficieAlero.INFERIOR, 10.0).positivo == pytest.approx(0.6)


# --- h<=20 m, neto combinado (Tabla C 5.9-2) ------------------------------


@pytest.mark.parametrize(
    "hc_he, area_m2, esperado",
    [
        (1.0, 1.0, -1.4),
        (0.9, 10.0, -1.1),
        (0.7, 1.0, -0.9),
        (0.51, 10.0, -0.65),
        (0.5, 1.0, -0.6),
        (0.0, 10.0, -0.5),
    ],
)
def test_gcp_alero_h20_neto_negativo_por_banda(hc_he, area_m2, esperado):
    caso = gcp_alero_adosado_neto_h20(hc_he, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_alero_h20_neto_positivo_independiente_de_hc_he():
    assert gcp_alero_adosado_neto_h20(1.0, 1.0).positivo == pytest.approx(0.9)
    assert gcp_alero_adosado_neto_h20(0.2, 10.0).positivo == pytest.approx(0.65)


def test_gcp_alero_h20_neto_rechaza_hc_he_negativo():
    with pytest.raises(ValueError):
        gcp_alero_adosado_neto_h20(-0.1, 1.0)


# --- h>20 m, por superficie (Tabla C 5.9-3) -------------------------------


@pytest.mark.parametrize(
    "superficie, area_m2, esperado",
    [
        (SuperficieAlero.SUPERIOR, 1.0, -1.9),
        (SuperficieAlero.SUPERIOR, 10.0, -1.7),
        (SuperficieAlero.SUPERIOR, 100.0, -1.0),
        (SuperficieAlero.INFERIOR, 1.0, -1.0),
        (SuperficieAlero.INFERIOR, 10.0, -0.8),
        (SuperficieAlero.INFERIOR, 100.0, -0.5),
    ],
)
def test_gcp_alero_h_mayor_20_por_superficie_negativo(superficie, area_m2, esperado):
    caso = gcp_alero_adosado_por_superficie_h_mayor_20(superficie, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_alero_h_mayor_20_por_superficie_positivo():
    assert gcp_alero_adosado_por_superficie_h_mayor_20(SuperficieAlero.SUPERIOR, 1.0).positivo == pytest.approx(0.8)
    assert gcp_alero_adosado_por_superficie_h_mayor_20(SuperficieAlero.INFERIOR, 50.0).positivo == pytest.approx(0.6)


# --- h>20 m, neto combinado (Tabla C 5.9-4) -------------------------------


@pytest.mark.parametrize(
    "hc_he, area_m2, esperado",
    [
        (1.0, 1.0, -2.3),
        (0.9, 10.0, -2.1),
        (0.95, 100.0, -1.2),
        (0.5, 1.0, -1.3),
        (0.11, 10.0, -0.75),
    ],
)
def test_gcp_alero_h_mayor_20_neto_negativo_por_banda(hc_he, area_m2, esperado):
    caso = gcp_alero_adosado_neto_h_mayor_20(hc_he, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_alero_h_mayor_20_neto_positivo():
    assert gcp_alero_adosado_neto_h_mayor_20(1.0, 1.0).positivo == pytest.approx(0.9)
    assert gcp_alero_adosado_neto_h_mayor_20(0.5, 10.0).positivo == pytest.approx(0.65)


def test_gcp_alero_h_mayor_20_neto_rechaza_hc_he_menor_igual_0_1():
    # Tabla C 5.9-4 no define un valor para hc/he<=0,1.
    with pytest.raises(ValueError):
        gcp_alero_adosado_neto_h_mayor_20(0.1, 1.0)
    with pytest.raises(ValueError):
        gcp_alero_adosado_neto_h_mayor_20(0.05, 1.0)


# --- Interpolación 20 m < h < 30 m (Excepciones 1 y 2) --------------------


def test_gcp_alero_interpolado_por_superficie_en_los_extremos():
    # En h=20 (límite) debería acercarse al valor de la tabla h<=20;
    # verificamos la interpolación en un punto medio conocido.
    esperado_20 = gcp_alero_adosado_por_superficie_h20(SuperficieAlero.SUPERIOR, 1.0).negativo
    esperado_30 = gcp_alero_adosado_por_superficie_h_mayor_20(SuperficieAlero.SUPERIOR, 1.0).negativo
    interpolado = gcp_alero_adosado_por_superficie_interpolado(25.0, SuperficieAlero.SUPERIOR, 1.0)
    assert interpolado.negativo == pytest.approx((esperado_20 + esperado_30) / 2)


def test_gcp_alero_interpolado_rechaza_h_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_alero_adosado_por_superficie_interpolado(20.0, SuperficieAlero.SUPERIOR, 1.0)
    with pytest.raises(ValueError):
        gcp_alero_adosado_por_superficie_interpolado(30.0, SuperficieAlero.SUPERIOR, 1.0)
    with pytest.raises(ValueError):
        gcp_alero_adosado_por_superficie_interpolado(15.0, SuperficieAlero.SUPERIOR, 1.0)


def test_gcp_alero_neto_interpolado_en_punto_medio():
    esperado_20 = gcp_alero_adosado_neto_h20(1.0, 1.0).negativo
    esperado_30 = gcp_alero_adosado_neto_h_mayor_20(1.0, 1.0).negativo
    interpolado = gcp_alero_adosado_neto_interpolado(25.0, 1.0, 1.0)
    assert interpolado.negativo == pytest.approx((esperado_20 + esperado_30) / 2)


# --- Ensamblado (Ec. 5.9-1) -----------------------------------------------


def test_calcular_presion_alero_adosado_sin_gcpi():
    qh = 1200.0
    gcp = gcp_alero_adosado_neto_h20(hc_he=1.0, area_m2=1.0)  # positivo=0.9, negativo=-1.4
    resultado = calcular_presion_alero_adosado(qh, gcp)
    assert resultado.positivo == pytest.approx(qh * 0.9)
    assert resultado.negativo == pytest.approx(qh * -1.4)
