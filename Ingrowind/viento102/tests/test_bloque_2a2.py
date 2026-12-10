"""Tests del Bloque 2a (Fase 2): C&R de Edificio, cubierta escalonada
(Fig. 5.3-3) y a dos aguas múltiples (Fig. 5.3-4), h<=20 m.

Los valores de la cubierta escalonada se verificaron contra la Nota de
la Fig. 5.3-3 (reutiliza literalmente los coeficientes de la Fig.
5.3-2A). Los valores de la cubierta a dos aguas múltiples se
transcribieron leyendo la grilla de la Fig. 5.3-4 (pág. 194 del PDF,
renderizada en alta resolución -- no hay tabla de ecuaciones en el
texto para esta figura), confirmando pixel a pixel que cada quiebre cae
exactamente sobre o a mitad de camino entre líneas de grilla.
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import (
    ZonaCubierta,
    ZonaCubiertaVertienteUnica,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_dos_aguas_multiple,
    gcp_cubierta_escalonada,
    gcp_cubierta_vertiente_unica,
)
from viento102.edificio_cr.zonificacion import calcular_a_dos_aguas_multiple


# --- Cubierta escalonada (Fig. 5.3-3) -----------------------------------


@pytest.mark.parametrize(
    "zona, area_m2, con_voladizo",
    [
        (ZonaCubierta.ZONA_1_PRIMA, 10.0, False),
        (ZonaCubierta.ZONA_1, 1.0, False),
        (ZonaCubierta.ZONA_2, 1.0, False),
        (ZonaCubierta.ZONA_3, 1.0, False),
        (ZonaCubierta.ZONA_1, 10.0, True),
        (ZonaCubierta.ZONA_2, 50.0, True),
    ],
)
def test_gcp_cubierta_escalonada_reusa_5_3_2a(zona, area_m2, con_voladizo):
    # Nota de la Fig. 5.3-3: coeficientes idénticos a la Fig. 5.3-2A.
    esperado = gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo)
    obtenido = gcp_cubierta_escalonada(zona, area_m2, con_voladizo)
    assert obtenido == esperado


# --- Cubierta a dos aguas múltiples (Fig. 5.3-4) ------------------------


def test_gcp_dos_aguas_multiple_theta_menor_igual_10_usa_5_3_2a():
    esperado = gcp_cubierta_baja_pendiente(ZonaCubierta.ZONA_1, 5.0, con_voladizo=False)
    obtenido = gcp_cubierta_dos_aguas_multiple(10.0, ZonaCubierta.ZONA_1, 5.0)
    assert obtenido == esperado


@pytest.mark.parametrize(
    "theta, zona, area_m2, esperado",
    [
        # 10°<theta<=30°
        (20.0, ZonaCubierta.ZONA_1, 1.0, -1.6),
        (20.0, ZonaCubierta.ZONA_1, 10.0, -1.4),
        (20.0, ZonaCubierta.ZONA_2, 1.0, -2.2),
        (20.0, ZonaCubierta.ZONA_2, 10.0, -1.7),
        (20.0, ZonaCubierta.ZONA_3, 1.0, -2.7),
        (20.0, ZonaCubierta.ZONA_3, 10.0, -1.7),
        # 30°<theta<=45°
        (40.0, ZonaCubierta.ZONA_1, 1.0, -2.0),
        (40.0, ZonaCubierta.ZONA_1, 10.0, -1.1),
        (40.0, ZonaCubierta.ZONA_2, 1.0, -2.5),
        (40.0, ZonaCubierta.ZONA_2, 10.0, -1.7),
        (40.0, ZonaCubierta.ZONA_3, 1.0, -2.6),
        (40.0, ZonaCubierta.ZONA_3, 10.0, -1.7),
    ],
)
def test_gcp_dos_aguas_multiple_negativo(theta, zona, area_m2, esperado):
    caso = gcp_cubierta_dos_aguas_multiple(theta, zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


@pytest.mark.parametrize(
    "theta, area_m2, esperado",
    [
        (20.0, 1.0, 0.6),
        (20.0, 10.0, 0.4),
        (40.0, 1.0, 1.0),
        (40.0, 10.0, 0.8),
    ],
)
def test_gcp_dos_aguas_multiple_positivo(theta, area_m2, esperado):
    caso = gcp_cubierta_dos_aguas_multiple(theta, ZonaCubierta.ZONA_1, area_m2)
    assert caso.positivo == pytest.approx(esperado)


def test_gcp_dos_aguas_multiple_rechaza_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_multiple(-1.0, ZonaCubierta.ZONA_1, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_multiple(50.0, ZonaCubierta.ZONA_1, 1.0)


def test_gcp_dos_aguas_multiple_zona_1_prima_no_existe_sobre_10():
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_multiple(20.0, ZonaCubierta.ZONA_1_PRIMA, 1.0)


# --- Cubierta de vertiente única (Figs. 5.3-5A/5.3-5B) -------------------


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubiertaVertienteUnica.ZONA_1, 1.0, -1.1),
        (ZonaCubiertaVertienteUnica.ZONA_1, 10.0, -1.1),  # constante en toda el área
        (ZonaCubiertaVertienteUnica.ZONA_2, 1.0, -1.3),
        (ZonaCubiertaVertienteUnica.ZONA_2, 10.0, -1.2),
        (ZonaCubiertaVertienteUnica.ZONA_2_PRIMA, 1.0, -1.6),
        (ZonaCubiertaVertienteUnica.ZONA_2_PRIMA, 10.0, -1.5),
        (ZonaCubiertaVertienteUnica.ZONA_3, 1.0, -1.8),
        (ZonaCubiertaVertienteUnica.ZONA_3, 10.0, -1.2),
        (ZonaCubiertaVertienteUnica.ZONA_3_PRIMA, 1.0, -2.6),
        (ZonaCubiertaVertienteUnica.ZONA_3_PRIMA, 10.0, -1.6),
    ],
)
def test_gcp_vertiente_unica_3_10_negativo(zona, area_m2, esperado):
    caso = gcp_cubierta_vertiente_unica(7.0, zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_vertiente_unica_3_10_positivo():
    # Fig. 5.3-5A, curva positiva: +0,3 -> +0,2 (verificado contra el PDF, pág. 195).
    assert gcp_cubierta_vertiente_unica(7.0, ZonaCubiertaVertienteUnica.ZONA_1, 1.0).positivo == pytest.approx(0.3)
    assert gcp_cubierta_vertiente_unica(7.0, ZonaCubiertaVertienteUnica.ZONA_1, 10.0).positivo == pytest.approx(0.2)


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubiertaVertienteUnica.ZONA_1, 1.0, -1.3),
        (ZonaCubiertaVertienteUnica.ZONA_1, 10.0, -1.1),
        (ZonaCubiertaVertienteUnica.ZONA_2, 1.0, -1.6),
        (ZonaCubiertaVertienteUnica.ZONA_2, 10.0, -1.2),
        (ZonaCubiertaVertienteUnica.ZONA_3, 1.0, -2.9),
        (ZonaCubiertaVertienteUnica.ZONA_3, 10.0, -2.0),
    ],
)
def test_gcp_vertiente_unica_10_30_negativo(zona, area_m2, esperado):
    caso = gcp_cubierta_vertiente_unica(20.0, zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_vertiente_unica_10_30_positivo():
    assert gcp_cubierta_vertiente_unica(20.0, ZonaCubiertaVertienteUnica.ZONA_1, 1.0).positivo == pytest.approx(0.4)
    assert gcp_cubierta_vertiente_unica(20.0, ZonaCubiertaVertienteUnica.ZONA_1, 10.0).positivo == pytest.approx(0.3)  # Fig. 5.3-5B (pág. 196)


def test_gcp_vertiente_unica_10_30_no_tiene_zonas_primadas():
    with pytest.raises(ValueError):
        gcp_cubierta_vertiente_unica(20.0, ZonaCubiertaVertienteUnica.ZONA_2_PRIMA, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_vertiente_unica(20.0, ZonaCubiertaVertienteUnica.ZONA_3_PRIMA, 1.0)


def test_gcp_vertiente_unica_rechaza_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_vertiente_unica(3.0, ZonaCubiertaVertienteUnica.ZONA_1, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_vertiente_unica(31.0, ZonaCubiertaVertienteUnica.ZONA_1, 1.0)


# --- Distancia de borde 'a' para módulo (Fig. 5.3-4) --------------------


def test_calcular_a_dos_aguas_multiple_caso_tipico():
    # Módulo de 10x8 m, h=5 m: menor dim=8.
    # 10%*8=0,8 ; 0,4*5=2,0 -> min=0,8. Piso: max(4%*8,1)=1,0 (piso gobierna).
    assert calcular_a_dos_aguas_multiple(menor_dimension_modulo=8.0, h=5.0) == pytest.approx(1.0)


def test_calcular_a_dos_aguas_multiple_sin_excepcion_edificio_grande():
    # A diferencia de calcular_a (edificio completo), esta función no
    # tiene excepción para dimensión>90m: usa siempre 0,4h como techo,
    # nunca 0,8h. menor dim=100 (>90), h=15:
    # 10%*100=10,0 ; 0,4*15=6,0 -> min=6,0. Piso: max(4%*100,1)=4,0.
    # max(6,0 ; 4,0)=6,0. Si aplicara (indebidamente) la excepción de
    # calcular_a, 0,8*15=12,0 -> min(10,0 ; 12,0)=10,0 (distinto).
    assert calcular_a_dos_aguas_multiple(menor_dimension_modulo=100.0, h=15.0) == pytest.approx(6.0)
