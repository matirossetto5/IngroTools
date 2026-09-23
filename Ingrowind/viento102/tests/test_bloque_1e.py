"""Tests del Bloque 1e: coeficientes de presión externa Cp de paredes y
cubierta (CIRSOC 102-25, Figura 2.4-1, Parte 1 del Cap. 2).

Los valores esperados se transcribieron directamente de la imagen de la
página 87 del PDF (Figura 2.4-1 (cont.), "Coeficientes de presión en
paredes" y "Coeficientes de presión para cubiertas"), no de memoria.
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.coeficientes_presion import (
    cp_cubierta_normal_cumbrera_barlovento,
    cp_cubierta_normal_cumbrera_sotavento,
    cp_cubierta_zona_baja_pendiente,
    cp_pared_barlovento,
    cp_pared_lateral,
    cp_pared_sotavento,
    factor_reduccion_area,
    zona_baja_pendiente_es_reducible_por_area,
)


# --- Paredes -----------------------------------------------------------


def test_cp_pared_barlovento():
    assert cp_pared_barlovento() == 0.8


def test_cp_pared_lateral():
    assert cp_pared_lateral() == -0.7


@pytest.mark.parametrize(
    "L, B, esperado",
    [
        (10, 10, -0.5),  # L/B=1
        (5, 10, -0.5),  # L/B=0,5 (dentro de 0-1)
        (20, 10, -0.3),  # L/B=2
        (40, 10, -0.2),  # L/B=4
        (80, 10, -0.2),  # L/B=8 (>=4, constante)
    ],
)
def test_cp_pared_sotavento_puntos_tabulados(L, B, esperado):
    assert cp_pared_sotavento(L, B) == pytest.approx(esperado)


def test_cp_pared_sotavento_interpolacion_entre_1_y_2():
    # L/B=1,5 -> punto medio entre -0,5 (L/B=1) y -0,3 (L/B=2)
    assert cp_pared_sotavento(15, 10) == pytest.approx(-0.4)


# --- Cubierta: normal a la cumbrera, theta >= 10° ---------------------


@pytest.mark.parametrize(
    "h, L, theta, succion, presion",
    [
        (5, 20, 10, -0.7, -0.18),  # h/L=0,25
        (5, 20, 45, 0.0, 0.4),
        (10, 20, 20, -0.4, 0.0),  # h/L=0,5
        (20, 20, 30, -0.3, 0.2),  # h/L=1,0
        (20, 20, 10, -1.3, -0.18),  # h/L=1,0, esquina reducible por área (Nota **)
    ],
)
def test_cp_barlovento_puntos_tabulados(h, L, theta, succion, presion):
    resultado = cp_cubierta_normal_cumbrera_barlovento(theta, h, L)
    assert resultado.succion == pytest.approx(succion, abs=1e-9)
    assert resultado.presion == pytest.approx(presion, abs=1e-9)


def test_cp_barlovento_formula_alta_pendiente():
    """Columna '>=60#': Cp = 0,01*theta, acotado a 0,8 para theta>80°
    (nota al pie #)."""
    resultado_70 = cp_cubierta_normal_cumbrera_barlovento(70, 10, 20)
    assert resultado_70.presion == pytest.approx(0.7)
    assert resultado_70.succion == pytest.approx(0.0)

    resultado_90 = cp_cubierta_normal_cumbrera_barlovento(90, 10, 20)
    assert resultado_90.presion == pytest.approx(0.8)


def test_cp_barlovento_rechaza_theta_menor_a_10():
    with pytest.raises(ValueError):
        cp_cubierta_normal_cumbrera_barlovento(5, 10, 20)


@pytest.mark.parametrize(
    "h, L, theta, esperado",
    [
        (5, 20, 10, -0.3),  # h/L=0,25
        (5, 20, 15, -0.5),
        (5, 20, 20, -0.6),
        (5, 20, 30, -0.6),  # >=20, constante
        (10, 20, 10, -0.5),  # h/L=0,5
        (20, 20, 10, -0.7),  # h/L=1,0
        (20, 20, 15, -0.6),
    ],
)
def test_cp_sotavento_puntos_tabulados(h, L, theta, esperado):
    assert cp_cubierta_normal_cumbrera_sotavento(theta, h, L) == pytest.approx(esperado)


def test_cp_sotavento_rechaza_theta_menor_a_10():
    with pytest.raises(ValueError):
        cp_cubierta_normal_cumbrera_sotavento(5, 10, 20)


# --- Cubierta: theta < 10° (normal) o paralela a la cumbrera (todo theta) -


@pytest.mark.parametrize(
    "h, L, distancia_borde, succion, presion",
    [
        (10, 20, 2.0, -0.9, -0.18),  # h/L=0,5, zona [0, h/2)
        (10, 20, 7.0, -0.9, -0.18),  # zona [h/2, h)
        (10, 20, 15.0, -0.5, -0.18),  # zona [h, 2h)
        (10, 20, 25.0, -0.3, -0.18),  # zona [2h, inf)
        (20, 20, 5.0, -1.3, -0.18),  # h/L=1,0, zona [0, h/2)
        (20, 20, 15.0, -0.7, -0.18),  # zona [h/2, inf)
    ],
)
def test_cp_zona_baja_pendiente_puntos_tabulados(h, L, distancia_borde, succion, presion):
    resultado = cp_cubierta_zona_baja_pendiente(h, L, distancia_borde)
    assert resultado.succion == pytest.approx(succion)
    assert resultado.presion == pytest.approx(presion)


def test_zona_reducible_por_area_solo_en_h_l_mayor_igual_1_y_zona_0_h2():
    assert zona_baja_pendiente_es_reducible_por_area(h=20, L=20, distancia_borde=5.0)  # h/L=1, [0,h/2)
    assert not zona_baja_pendiente_es_reducible_por_area(h=20, L=20, distancia_borde=15.0)  # [h/2, inf)
    assert not zona_baja_pendiente_es_reducible_por_area(h=10, L=20, distancia_borde=2.0)  # h/L=0,5


# --- Factor de reducción por área (Nota **) --------------------------------


@pytest.mark.parametrize(
    "area, esperado",
    [
        (5, 1.0),
        (10, 1.0),
        (25, 0.9),
        (100, 0.8),
        (200, 0.8),
    ],
)
def test_factor_reduccion_area_puntos_tabulados(area, esperado):
    assert factor_reduccion_area(area) == pytest.approx(esperado)


def test_factor_reduccion_area_interpolacion():
    # Punto medio entre (10, 1,0) y (25, 0,9)
    assert factor_reduccion_area(17.5) == pytest.approx(0.95)
