"""Tests del Bloque 2b: C&R de Edificio, Parte 2 (h>20 m), CIRSOC 102-25
Cap. 5, Art. 5.4.

Los valores de la Fig. 5.4-1 (paredes y cubiertas, theta<=7°) se
transcribieron de la imagen de la pág. 200 del PDF, renderizada a
600dpi, mediante calibración píxel-a-píxel de las grillas (regresión
lineal) y seguimiento de cada curva por continuidad -- mismo método que
Fig. 5.3-6 (Bloque 2a-3b). A diferencia de esa figura, las 5 curvas
negativas resultaron ser cada una un único tramo (A=1 a A=50 m2), sin
quiebre intermedio.
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import ZonaCubierta, ZonaPared
from viento102.edificio_cr.parte2_h_mayor_20m import (
    PresionesDinamicasH20,
    calcular_a_h_mayor_20,
    calcular_presion_h_mayor_20,
    gcp_cubierta_pared_h_mayor_20,
    gcp_pared_h_mayor_20,
    zona_techo_con_parapeto,
)


# --- GCp cubierta (Fig. 5.4-1, zonas 1/2/3) ------------------------------


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubierta.ZONA_1, 1.0, -1.4),
        (ZonaCubierta.ZONA_1, 50.0, -0.9),
        (ZonaCubierta.ZONA_2, 1.0, -2.3),
        (ZonaCubierta.ZONA_2, 50.0, -1.6),
        (ZonaCubierta.ZONA_3, 1.0, -3.2),
        (ZonaCubierta.ZONA_3, 50.0, -2.3),
    ],
)
def test_gcp_cubierta_h_mayor_20_negativo(zona, area_m2, esperado):
    caso = gcp_cubierta_pared_h_mayor_20(zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_cubierta_h_mayor_20_sin_caso_positivo():
    for zona in (ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3):
        assert gcp_cubierta_pared_h_mayor_20(zona, 5.0).positivo == 0.0


def test_gcp_cubierta_h_mayor_20_rechaza_zona_1_prima():
    with pytest.raises(ValueError):
        gcp_cubierta_pared_h_mayor_20(ZonaCubierta.ZONA_1_PRIMA, 1.0)


# --- GCp pared (Fig. 5.4-1, zonas 4/5) -----------------------------------


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaPared.ZONA_4, 1.0, -0.9),
        (ZonaPared.ZONA_4, 50.0, -0.7),
        (ZonaPared.ZONA_5, 1.0, -1.8),
        (ZonaPared.ZONA_5, 50.0, -1.0),
    ],
)
def test_gcp_pared_h_mayor_20_negativo(zona, area_m2, esperado):
    caso = gcp_pared_h_mayor_20(zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


@pytest.mark.parametrize(
    "area_m2, esperado",
    [
        (1.0, 0.90),
        (2.0, 0.90),  # el quiebre está en A=2, no en A=1
        (50.0, 0.60),
    ],
)
def test_gcp_pared_h_mayor_20_positivo_compartido_entre_zonas(area_m2, esperado):
    p4 = gcp_pared_h_mayor_20(ZonaPared.ZONA_4, area_m2).positivo
    p5 = gcp_pared_h_mayor_20(ZonaPared.ZONA_5, area_m2).positivo
    assert p4 == pytest.approx(esperado)
    assert p5 == pytest.approx(esperado)


def test_gcp_pared_h_mayor_20_positivo_plano_entre_1_y_2():
    # La curva positiva permanece constante en 0,90 entre A=1 y A=2 m2
    # (el quiebre real empieza recién en A=2, no antes).
    assert gcp_pared_h_mayor_20(ZonaPared.ZONA_4, 1.5).positivo == pytest.approx(0.90)


# --- Zona 3 con parapeto (Nota 7) ----------------------------------------


def test_zona_techo_con_parapeto_sustituye_zona_3_por_2():
    assert zona_techo_con_parapeto(ZonaCubierta.ZONA_3, altura_parapeto_m=1.2, theta=5.0) == ZonaCubierta.ZONA_2


def test_zona_techo_con_parapeto_no_aplica_sin_condiciones():
    assert zona_techo_con_parapeto(ZonaCubierta.ZONA_3, altura_parapeto_m=0.5, theta=5.0) == ZonaCubierta.ZONA_3
    assert zona_techo_con_parapeto(ZonaCubierta.ZONA_3, altura_parapeto_m=1.5, theta=15.0) == ZonaCubierta.ZONA_3
    assert zona_techo_con_parapeto(ZonaCubierta.ZONA_2, altura_parapeto_m=1.5, theta=5.0) == ZonaCubierta.ZONA_2


# --- Distancia de borde 'a' (Fig. 5.4-1) ----------------------------------


def test_calcular_a_h_mayor_20_formula_simple():
    # 10%*20=2,0 (> piso de 1m) -> a=2,0
    assert calcular_a_h_mayor_20(20.0) == pytest.approx(2.0)


def test_calcular_a_h_mayor_20_gobernada_por_piso():
    # 10%*5=0,5 (< piso de 1m) -> a=1,0
    assert calcular_a_h_mayor_20(5.0) == pytest.approx(1.0)


# --- Ensamblado (Ec. 5.4-1) -----------------------------------------------


def test_calcular_presion_h_mayor_20_edificio_cerrado():
    # Edificio cerrado: qi_negativo=qi_positivo=qh (Art. 5.4.2).
    qh = 1500.0
    dinamicas = PresionesDinamicasH20(q=qh, qi_negativo=qh, qi_positivo=qh)
    gcp = gcp_cubierta_pared_h_mayor_20(ZonaCubierta.ZONA_3, 1.0)  # positivo=0, negativo=-3.2
    gcpi_positivo, gcpi_negativo = 0.18, -0.18  # cerrado, Tabla 1.11-1
    resultado = calcular_presion_h_mayor_20(dinamicas, gcp, gcpi_positivo, gcpi_negativo)
    assert resultado.negativo == pytest.approx(qh * (-3.2) - qh * 0.18)   # GCp(-) con +GCpi
    assert resultado.positivo == pytest.approx(qh * 0.0 + qh * 0.18)      # GCp(+) con -GCpi


def test_calcular_presion_h_mayor_20_pared_barlovento_usa_qz_distinto_de_qh():
    # Pared a barlovento: q=qz (a la altura z del punto), distinto de qh.
    qz, qh = 1800.0, 1500.0
    dinamicas = PresionesDinamicasH20(q=qz, qi_negativo=qh, qi_positivo=qh)
    gcp = gcp_pared_h_mayor_20(ZonaPared.ZONA_4, 1.0)
    resultado = calcular_presion_h_mayor_20(dinamicas, gcp, gcpi_positivo=0.18, gcpi_negativo=-0.18)
    assert resultado.positivo == pytest.approx(qz * gcp.positivo + qh * 0.18)
    assert resultado.negativo == pytest.approx(qz * gcp.negativo - qh * 0.18)
