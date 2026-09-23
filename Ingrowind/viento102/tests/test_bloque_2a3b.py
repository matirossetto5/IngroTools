"""Tests del Bloque 2a (Fase 3b): C&R de Edificio, cubierta en diente de
sierra (Fig. 5.3-6), h<=20 m.

Los valores se transcribieron de la imagen de la pág. 197 del PDF (Fig.
5.3-6, sin tabla de ecuaciones en el texto), mediante calibración
píxel-a-píxel de las líneas de grilla (regresión lineal, ver scratchpad
de la sesión) y seguimiento de cada curva por continuidad entre
columnas para no perder la identidad en el cruce real entre las curvas
de Zona 2 y Zona 3 (módulos B/C/D) que ocurre entre A=4 y A=5 m2.
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import (
    ModuloDienteSierra,
    ZonaCubierta,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_diente_sierra,
)
from viento102.edificio_cr.zonificacion import calcular_a_diente_sierra


def test_gcp_diente_sierra_theta_menor_igual_10_usa_5_3_2a():
    esperado = gcp_cubierta_baja_pendiente(ZonaCubierta.ZONA_2, 5.0, con_voladizo=False)
    obtenido = gcp_cubierta_diente_sierra(10.0, ZonaCubierta.ZONA_2, 5.0)
    assert obtenido == esperado


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubierta.ZONA_1, 1.0, -2.2),
        (ZonaCubierta.ZONA_1, 50.0, -1.05),
        (ZonaCubierta.ZONA_2, 1.0, -3.2),
        (ZonaCubierta.ZONA_2, 50.0, -1.55),
    ],
)
def test_gcp_diente_sierra_zonas_1_y_2_sin_distincion_de_modulo(zona, area_m2, esperado):
    # Zonas 1 y 2 no distinguen módulo A vs B/C/D (Nota del comentario C 5.3).
    caso_a = gcp_cubierta_diente_sierra(20.0, zona, area_m2, modulo=ModuloDienteSierra.A)
    caso_bcd = gcp_cubierta_diente_sierra(20.0, zona, area_m2, modulo=ModuloDienteSierra.B_C_D)
    assert caso_a == caso_bcd
    assert caso_a.negativo == pytest.approx(esperado)


@pytest.mark.parametrize(
    "area_m2, esperado",
    [
        (1.0, -4.2),
        (10.0, -3.75),
        (50.0, -2.05),
    ],
)
def test_gcp_diente_sierra_zona_3_modulo_a_negativo(area_m2, esperado):
    caso = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, area_m2, modulo=ModuloDienteSierra.A)
    assert caso.negativo == pytest.approx(esperado, abs=0.01)


@pytest.mark.parametrize(
    "area_m2, esperado",
    [
        (1.0, -2.6),
        (5.0, -2.6),  # todavía plana: el quiebre real está en A=10, no antes
        (10.0, -2.6),
        (50.0, -1.85),
    ],
)
def test_gcp_diente_sierra_zona_3_modulo_bcd_negativo(area_m2, esperado):
    caso = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, area_m2, modulo=ModuloDienteSierra.B_C_D)
    assert caso.negativo == pytest.approx(esperado, abs=0.01)


def test_gcp_diente_sierra_zona_3_modulo_a_mas_succion_que_bcd():
    # El módulo A (a barlovento) tiene succión de esquina notablemente
    # mayor que los módulos B/C/D siguientes (comentario C 5.3).
    caso_a = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, 1.0, modulo=ModuloDienteSierra.A)
    caso_bcd = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, 1.0, modulo=ModuloDienteSierra.B_C_D)
    assert caso_a.negativo < caso_bcd.negativo


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubierta.ZONA_1, 1.0, 0.45),
        (ZonaCubierta.ZONA_1, 50.0, 0.3),
        (ZonaCubierta.ZONA_2, 1.0, 0.65),
        (ZonaCubierta.ZONA_2, 50.0, 0.5),
        (ZonaCubierta.ZONA_3, 1.0, 0.5),
        (ZonaCubierta.ZONA_3, 50.0, 0.45),
    ],
)
def test_gcp_diente_sierra_positivo(zona, area_m2, esperado):
    caso = gcp_cubierta_diente_sierra(20.0, zona, area_m2)
    assert caso.positivo == pytest.approx(esperado, abs=0.01)


def test_gcp_diente_sierra_positivo_sin_distincion_de_modulo_en_zona_3():
    caso_a = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, 5.0, modulo=ModuloDienteSierra.A)
    caso_bcd = gcp_cubierta_diente_sierra(20.0, ZonaCubierta.ZONA_3, 5.0, modulo=ModuloDienteSierra.B_C_D)
    assert caso_a.positivo == pytest.approx(caso_bcd.positivo)


def test_gcp_diente_sierra_rechaza_theta_negativo():
    with pytest.raises(ValueError):
        gcp_cubierta_diente_sierra(-1.0, ZonaCubierta.ZONA_1, 1.0)


# --- Distancia de borde 'a' (Fig. 5.3-6) ---------------------------------


def test_calcular_a_diente_sierra_misma_formula_que_dos_aguas_multiple():
    from viento102.edificio_cr.zonificacion import calcular_a_dos_aguas_multiple

    a = calcular_a_diente_sierra(menor_dimension_modulo=8.0, h=5.0)
    esperado = calcular_a_dos_aguas_multiple(menor_dimension_modulo=8.0, h=5.0)
    assert a == pytest.approx(esperado)
