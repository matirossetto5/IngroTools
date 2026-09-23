"""Tests del Bloque 2a (Fase 4): C&R de Edificio, cubierta en forma de
cúpula (Fig. 5.3-7), cubierta abovedada (Fig. 5.3-8) y superficie
horizontal inferior de edificios elevados (Fig. 5.3-1A), h<=20 m.

Los valores de la cúpula y la abovedada se transcribieron de las
imágenes de las págs. 198 y 199 del PDF (tablas sin dependencia de
área, o con dependencia solo de r=flecha/luz -- a diferencia de casi
todas las demás figuras del capítulo). La superficie inferior de
elevados no tiene tabla propia: se verificó que el Art. 5.3.2.1 remite
literalmente a la Fig. 5.3-2A (zonas 1'/1/2/3) y a la Nota 8 de esa
misma figura (zona 4+, curva positiva de pared).
"""

from __future__ import annotations

import math

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import (
    ZonaCubierta,
    ZonaPared,
    gcp_cubierta_abovedada,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_cupula,
    gcp_cubierta_dos_aguas_inclinada,
    gcp_pared,
    gcp_superficie_inferior_elevado,
    gcp_superficie_inferior_elevado_zona_4_mas,
)
from viento102.edificio_cr.zonificacion import calcular_a_b


# --- Cubierta en forma de cúpula (Fig. 5.3-7) ---------------------------


@pytest.mark.parametrize(
    "theta, positivo_esperado",
    [
        (0.0, 0.9),
        (60.0, 0.9),
        (61.0, 0.5),
        (90.0, 0.5),
    ],
)
def test_gcp_cupula_positivo(theta, positivo_esperado):
    caso = gcp_cubierta_cupula(theta)
    assert caso.positivo == pytest.approx(positivo_esperado)


def test_gcp_cupula_theta_intermedio_60_a_61_no_rechazado():
    """La tabla imprime las bandas positivas como "0°-60°" y "61°-90°",
    sin un valor propio para (60°,61°) -- artefacto de tabla en grados
    enteros, no un hueco físico. Se verifica explícitamente que el
    quiebre real está en 60° (theta<=60 -> 0,9; theta>60 -> 0,5) y que
    no se levanta ValueError en ese tramo (ver docstring de
    gcp_cubierta_cupula)."""
    assert gcp_cubierta_cupula(60.5).positivo == pytest.approx(0.5)


@pytest.mark.parametrize("theta", [0.0, 30.0, 60.0, 90.0])
def test_gcp_cupula_negativo_constante(theta):
    assert gcp_cubierta_cupula(theta).negativo == pytest.approx(-0.9)


def test_gcp_cupula_rechaza_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_cupula(-1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_cupula(91.0)


# --- Cubierta abovedada (Fig. 5.3-8) -------------------------------------


def test_gcp_abovedada_r_menor_igual_0_1_usa_5_3_2a():
    esperado = gcp_cubierta_baja_pendiente(ZonaCubierta.ZONA_1, 5.0, con_voladizo=False)
    assert gcp_cubierta_abovedada(0.1, ZonaCubierta.ZONA_1, 5.0) == esperado
    assert gcp_cubierta_abovedada(0.05, ZonaCubierta.ZONA_2, 5.0) == gcp_cubierta_baja_pendiente(
        ZonaCubierta.ZONA_2, 5.0, con_voladizo=False
    )


@pytest.mark.parametrize(
    "r, esperado",
    [
        (0.2, -0.75),
        (0.3, -1.0),
        (0.5, -1.5),
    ],
)
def test_gcp_abovedada_zona1_puntos_tabulados(r, esperado):
    caso = gcp_cubierta_abovedada(r, ZonaCubierta.ZONA_1, area_m2=10.0)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_abovedada_zona1_interpolacion_entre_0_2_y_0_3():
    caso = gcp_cubierta_abovedada(0.25, ZonaCubierta.ZONA_1, area_m2=10.0)
    assert caso.negativo == pytest.approx((-0.75 + -1.0) / 2)


def test_gcp_abovedada_zona1_satura_entre_0_1_y_0_2():
    # FLAG documentado: sin regla de interpolación entre r=0,1 (delegado a
    # otra figura) y r=0,2 (primer número de esta tabla); se satura a -0,75.
    caso = gcp_cubierta_abovedada(0.15, ZonaCubierta.ZONA_1, area_m2=10.0)
    assert caso.negativo == pytest.approx(-0.75)


def test_gcp_abovedada_zona2_usa_dos_aguas_con_theta_equivalente():
    r = 0.3
    theta_esperado = math.degrees(math.atan(2 * r))
    esperado = gcp_cubierta_dos_aguas_inclinada(theta_esperado, ZonaCubierta.ZONA_2, 5.0).negativo
    caso = gcp_cubierta_abovedada(r, ZonaCubierta.ZONA_2, area_m2=5.0)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_abovedada_positivo_constante():
    assert gcp_cubierta_abovedada(0.3, ZonaCubierta.ZONA_1, 1.0).positivo == pytest.approx(0.5)
    assert gcp_cubierta_abovedada(0.5, ZonaCubierta.ZONA_2, 50.0).positivo == pytest.approx(0.5)


def test_gcp_abovedada_rechaza_r_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_abovedada(-0.1, ZonaCubierta.ZONA_1, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_abovedada(0.6, ZonaCubierta.ZONA_1, 1.0)


def test_gcp_abovedada_rechaza_zona_3():
    with pytest.raises(ValueError):
        gcp_cubierta_abovedada(0.3, ZonaCubierta.ZONA_3, 1.0)


# --- Superficie horizontal inferior de edificios elevados (Fig. 5.3-1A) --


@pytest.mark.parametrize("zona", list(ZonaCubierta))
def test_gcp_superficie_inferior_elevado_reusa_5_3_2a(zona):
    esperado = gcp_cubierta_baja_pendiente(zona, 5.0, con_voladizo=False)
    assert gcp_superficie_inferior_elevado(zona, 5.0) == esperado


def test_gcp_superficie_inferior_zona_4_mas_usa_curva_positiva_de_pared():
    esperado = gcp_pared(ZonaPared.ZONA_4, area_m2=10.0, theta=20.0).positivo
    assert gcp_superficie_inferior_elevado_zona_4_mas(10.0, theta=20.0) == pytest.approx(esperado)


def test_gcp_superficie_inferior_zona_4_mas_aplica_reduccion_10_porciento():
    # theta<=10° reduce 10% (Nota 5, Fig. 5.3-1), heredado de gcp_pared.
    sin_reduccion = gcp_superficie_inferior_elevado_zona_4_mas(1.0, theta=90.0)
    con_reduccion = gcp_superficie_inferior_elevado_zona_4_mas(1.0, theta=5.0)
    assert con_reduccion == pytest.approx(sin_reduccion * 0.9)


# --- Distancia aB (Fig. 5.3-1A) ------------------------------------------


def test_calcular_a_b_gobernada_por_0_4_h_b():
    # 0,4*hB=0,4*10=4,0 ; ancho_pared=6,0 -> min=4,0
    assert calcular_a_b(h_b=10.0, ancho_pared=6.0) == pytest.approx(4.0)


def test_calcular_a_b_gobernada_por_ancho_pared():
    # 0,4*hB=0,4*10=4,0 ; ancho_pared=2,0 -> min=2,0
    assert calcular_a_b(h_b=10.0, ancho_pared=2.0) == pytest.approx(2.0)


def test_calcular_a_b_rechaza_valores_no_positivos():
    with pytest.raises(ValueError):
        calcular_a_b(h_b=0.0, ancho_pared=2.0)
    with pytest.raises(ValueError):
        calcular_a_b(h_b=10.0, ancho_pared=-1.0)
