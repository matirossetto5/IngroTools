"""Tests del Bloque Cartel-1 (Art. 4.4, Cap. 4): SPRFV de paredes
libres llenas y carteles libres llenos, CIRSOC 102-25.

Los valores esperados se transcribieron de la Figura 4.4-1 (imagen
renderizada del PDF, págs. Cap.4-121/122, 250 dpi), celda por celda.
"""

from __future__ import annotations

import pytest

from viento102.cartel.coeficientes_fuerza_cartel import (
    RegionCasoC,
    cf_caso_ab,
    cf_caso_c_banda_alta,
    cf_caso_c_banda_baja,
    excentricidad_caso_b_dos_caras_cerradas,
    excentricidad_caso_b_estandar,
    factor_esquina_de_retorno,
    factor_reduccion_caras_cerradas,
    factor_reduccion_caso_c_s_h_mayor_08,
    factor_reduccion_porosidad,
    lleva_reduccion_por_esquina,
    requiere_caso_c,
)
from viento102.cartel.ensamblado_cartel import calcular_fuerza_cartel

R0S, RS2S, R2S3S, R3S10S = (
    RegionCasoC.DE_0_A_S,
    RegionCasoC.DE_S_A_2S,
    RegionCasoC.DE_2S_A_3S,
    RegionCasoC.DE_3S_A_10S,
)
R3S4S, R4S5S, R5S10S, RMAYOR10S = (
    RegionCasoC.DE_3S_A_4S,
    RegionCasoC.DE_4S_A_5S,
    RegionCasoC.DE_5S_A_10S,
    RegionCasoC.MAYOR_A_10S,
)


# --- cf_caso_ab: puntos tabulados exactos ---------------------------------


@pytest.mark.parametrize(
    "s_h, b_s, esperado",
    [
        (1.0, 0.05, 1.80),
        (1.0, 45.0, 1.30),
        (0.16, 0.05, 1.95),
        (0.5, 1.0, 1.75),
        (0.9, 4.0, 1.45),
    ],
)
def test_cf_caso_ab_puntos_tabulados(s_h, b_s, esperado):
    assert cf_caso_ab(s_h, b_s) == pytest.approx(esperado)


def test_cf_caso_ab_fuera_de_rango_usa_extremo_sin_extrapolar():
    assert cf_caso_ab(s_h=1.0, b_s=0.01) == pytest.approx(cf_caso_ab(s_h=1.0, b_s=0.05))
    assert cf_caso_ab(s_h=1.0, b_s=1000.0) == pytest.approx(cf_caso_ab(s_h=1.0, b_s=45.0))
    assert cf_caso_ab(s_h=0.01, b_s=1.0) == pytest.approx(cf_caso_ab(s_h=0.16, b_s=1.0))


def test_cf_caso_ab_interpola_bilinealmente():
    # Punto medio entre s/h=0.9 (B/s=1 -> 1.55) y s/h=1.0 (B/s=1 -> 1.45).
    assert cf_caso_ab(s_h=0.95, b_s=1.0) == pytest.approx((1.55 + 1.45) / 2)


def test_cf_caso_ab_valores_invalidos():
    with pytest.raises(ValueError):
        cf_caso_ab(s_h=0.0, b_s=1.0)
    with pytest.raises(ValueError):
        cf_caso_ab(s_h=1.0, b_s=0.0)


# --- Caso C, banda baja (B/s en [2,10]) -----------------------------------


@pytest.mark.parametrize(
    "b_s, region, esperado",
    [
        (2.0, R0S, 2.25),
        (10.0, R0S, 3.75),
        (5.0, RS2S, 2.00),
        (3.0, R2S3S, 1.15),
        (4.0, R3S10S, 1.10),
        (9.0, R3S10S, 1.00),
    ],
)
def test_cf_caso_c_banda_baja_puntos_tabulados(b_s, region, esperado):
    assert cf_caso_c_banda_baja(b_s, region) == pytest.approx(esperado)


def test_cf_caso_c_banda_baja_interpola_en_b_s():
    # Entre B/s=2 (2.25) y B/s=3 (2.60), banda 0-s.
    assert cf_caso_c_banda_baja(2.5, R0S) == pytest.approx((2.25 + 2.60) / 2)


def test_cf_caso_c_banda_baja_celda_no_definida():
    with pytest.raises(ValueError):
        cf_caso_c_banda_baja(2.0, R2S3S)  # celda sombreada
    with pytest.raises(ValueError):
        cf_caso_c_banda_baja(3.0, R3S10S)  # celda sombreada


def test_cf_caso_c_banda_baja_fuera_de_rango():
    with pytest.raises(ValueError):
        cf_caso_c_banda_baja(1.0, R0S)
    with pytest.raises(ValueError):
        cf_caso_c_banda_baja(11.0, R0S)
    with pytest.raises(ValueError):
        cf_caso_c_banda_baja(5.0, R3S4S)  # banda de la tabla alta


# --- Caso C, banda alta (B/s en {13, >=45}) -------------------------------


@pytest.mark.parametrize(
    "b_s, region, esperado",
    [
        (13.0, R0S, 4.00),
        (45.0, R0S, 4.30),
        (13.0, RS2S, 2.60),
        (45.0, R2S3S, 1.95),
        (13.0, R3S4S, 1.50),
        (45.0, R4S5S, 1.85),
        (13.0, R5S10S, 0.90),
        (45.0, RMAYOR10S, 0.55),
    ],
)
def test_cf_caso_c_banda_alta_puntos_tabulados(b_s, region, esperado):
    assert cf_caso_c_banda_alta(b_s, region) == pytest.approx(esperado)


def test_cf_caso_c_banda_alta_interpola_y_extremos():
    assert cf_caso_c_banda_alta(29.0, R0S) == pytest.approx((4.00 + 4.30) / 2)
    assert cf_caso_c_banda_alta(100.0, R0S) == pytest.approx(4.30)  # sin extrapolar


def test_cf_caso_c_banda_alta_valores_invalidos():
    with pytest.raises(ValueError):
        cf_caso_c_banda_alta(12.0, R3S4S)  # b_s < 13, hueco 10-13
    with pytest.raises(ValueError):
        cf_caso_c_banda_alta(13.0, RegionCasoC.DE_3S_A_10S)  # banda de tabla baja


def test_requiere_caso_c():
    assert requiere_caso_c(1.5) is False
    assert requiere_caso_c(2.0) is True
    assert requiere_caso_c(10.0) is True


# --- Reducciones opcionales -------------------------------------------------


def test_factor_reduccion_porosidad():
    assert factor_reduccion_porosidad(1.0) == pytest.approx(1.0)  # cartel totalmente lleno, sin reducción
    assert factor_reduccion_porosidad(0.0) == pytest.approx(0.0)


def test_factor_esquina_de_retorno_puntos_tabulados():
    assert factor_esquina_de_retorno(0.3) == pytest.approx(0.9)
    assert factor_esquina_de_retorno(1.0) == pytest.approx(0.75)
    assert factor_esquina_de_retorno(2.0) == pytest.approx(0.6)


def test_factor_esquina_de_retorno_interpola():
    assert factor_esquina_de_retorno(0.65) == pytest.approx((0.9 + 0.75) / 2)


def test_factor_reduccion_caras_cerradas():
    assert factor_reduccion_caras_cerradas(0.0) == pytest.approx(1.0)
    assert factor_reduccion_caras_cerradas(0.75) == pytest.approx(1.0 - 0.133 * 0.75)
    with pytest.raises(ValueError):
        factor_reduccion_caras_cerradas(0.8)


def test_excentricidad_caso_b_estandar():
    assert excentricidad_caso_b_estandar(10.0) == pytest.approx(2.0)


def test_excentricidad_caso_b_dos_caras_cerradas():
    assert excentricidad_caso_b_dos_caras_cerradas(10.0, 0.0) == pytest.approx(2.0)
    assert excentricidad_caso_b_dos_caras_cerradas(10.0, 0.4) == pytest.approx((0.2 - 0.25 * 0.4) * 10.0)
    with pytest.raises(ValueError):
        excentricidad_caso_b_dos_caras_cerradas(10.0, 0.5)


def test_factor_reduccion_caso_c_s_h_mayor_08():
    assert factor_reduccion_caso_c_s_h_mayor_08(0.9) == pytest.approx(0.9)
    assert factor_reduccion_caso_c_s_h_mayor_08(1.0) == pytest.approx(0.8)
    with pytest.raises(ValueError):
        factor_reduccion_caso_c_s_h_mayor_08(0.8)


# --- ensamblado_cartel ------------------------------------------------------


def test_calcular_fuerza_cartel_ecuacion_4_4_1():
    cf = cf_caso_ab(s_h=1.0, b_s=1.0)  # 1.45
    fuerza = calcular_fuerza_cartel(qh=600.0, g=0.85, cf=cf, area_m2=20.0)
    assert fuerza == pytest.approx(600.0 * 0.85 * 1.45 * 20.0)


def test_calcular_fuerza_cartel_valores_invalidos():
    with pytest.raises(ValueError):
        calcular_fuerza_cartel(qh=0.0, g=0.85, cf=1.5, area_m2=10.0)
    with pytest.raises(ValueError):
        calcular_fuerza_cartel(qh=600.0, g=0.85, cf=1.5, area_m2=0.0)


def test_factor_esquina_de_retorno_no_reduce_por_debajo_de_la_tabla():
    """La tabla empieza en Lr/s = 0,3: extrapolar el 0,9 hacia cero reduciría sin respaldo."""
    assert factor_esquina_de_retorno(0.29) == 1.0
    assert factor_esquina_de_retorno(5.0) == pytest.approx(0.6)


@pytest.mark.parametrize("b_s, region, esperado", [
    (4.9, R0S, False), (5.0, R0S, True), (20.0, R0S, True), (5.0, RS2S, False), (20.0, RMAYOR10S, False),
])
def test_celdas_con_asterisco(b_s, region, esperado):
    assert lleva_reduccion_por_esquina(b_s, region) is esperado
