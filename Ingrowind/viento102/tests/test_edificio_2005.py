"""Tests del SPRFV de edificio según CIRSOC 102-2005 y de su comparación con la 2025.

Cada valor de referencia sale de una tabla del PDF de la edición 2005 (se cita cuál) o de un cálculo a mano.
"""

import math

import pytest

from viento102.edificio_sprfv.ensamblado import ensamblar_edificio
from viento102.edificio_sprfv.tipos import (
    CategoriaExposicion,
    CategoriaRiesgo,
    ClasificacionCerramiento as Cl,
    DireccionViento as Dv,
    GeometriaEdificio,
    PlantaEdificio,
)
from viento102.edificio_sprfv_2005 import coeficientes_presion as cp
from viento102.edificio_sprfv_2005.comparador import comparar, envolventes
from viento102.edificio_sprfv_2005.constantes import (
    FACTOR_IMPORTANCIA_2005,
    VELOCIDADES_CIUDADES_2005,
    ExposicionA05 as E,
    gcpi_2005,
)
from viento102.edificio_sprfv_2005.ensamblado import ensamblar_edificio_2005
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_g_rigido_2005, calcular_kz_2005, calcular_qz_2005


# --- Tabla 5 (Caso 2), valores impresos en el PDF ---------------------------------------------------------------
@pytest.mark.parametrize("z,exp,esperado", [
    (10, E.A, 0.44), (10, E.B, 0.72), (10, E.C, 1.00), (10, E.D, 1.18),
    (30, E.A, 0.68), (30, E.B, 0.98), (30, E.C, 1.26), (30, E.D, 1.43),
    (75, E.A, 0.98), (75, E.B, 1.28), (75, E.C, 1.53), (75, E.D, 1.68),
    (150, E.A, 1.29), (150, E.C, 1.77), (3, E.A, 0.33), (3, E.D, 1.05),
])
def test_kz_contra_tabla_5(z, exp, esperado):
    assert calcular_kz_2005(z, exp) == pytest.approx(esperado, abs=0.006)


def test_kz_tope_2_01_desde_zg():
    assert calcular_kz_2005(300, E.C) == 2.01  # zg = 274 m
    assert calcular_kz_2005(213, E.D) == 2.01


def test_kz_z_negativa():
    with pytest.raises(ValueError):
        calcular_kz_2005(-1, E.C)


def test_qz_ecuacion_13_a_mano():
    # 0,613 · Kz(8 m, C) · Kzt · Kd · V² · I = 0,613 · 0,9552 · 1 · 0,85 · 45² · 1
    kz = 2.01 * (8 / 274) ** (2 / 9.5)
    esperado = 0.613 * kz * 0.85 * 45**2
    assert calcular_qz_2005(8, 45, 1.0, 0.85, 1.0, E.C) == pytest.approx(esperado)
    assert calcular_qz_2005(8, 45, 1.0, 0.85, 1.15, E.C) == pytest.approx(esperado * 1.15)


def test_tablas_1_y_7_y_figura_1b():
    assert FACTOR_IMPORTANCIA_2005 == {CategoriaRiesgo.I: 0.87, CategoriaRiesgo.II: 1.0,
                                       CategoriaRiesgo.III: 1.15, CategoriaRiesgo.IV: 1.15}
    assert gcpi_2005(Cl.CERRADO) == (0.18, -0.18)
    assert gcpi_2005(Cl.PARCIALMENTE_CERRADO) == (0.55, -0.55)
    assert gcpi_2005(Cl.ABIERTO) == (0.0, 0.0)
    assert gcpi_2005(Cl.PARCIALMENTE_ABIERTO) == (0.55, -0.55)  # la 2005 no la tiene: se trata como parcialmente cerrado
    assert VELOCIDADES_CIUDADES_2005["Buenos Aires"] == 45.0
    assert VELOCIDADES_CIUDADES_2005["Comodoro Rivadavia"] == 67.5
    assert len(VELOCIDADES_CIUDADES_2005) == 29


def test_g_rigido_a_mano():
    # C, h = 8, B = 20: z̄ = 4,8 · Iz̄ = 0,2262 · Lz̄ = 131,3 · Q = 0,8986 → G = 0,872
    g = calcular_g_rigido_2005(GeometriaEdificio(B=20, L=40, h=8), E.C)
    assert g == pytest.approx(0.872, abs=0.002)


# --- Figura 3: Cp ------------------------------------------------------------------------------------------------
def test_paredes_figura_3():
    assert cp.cp_pared_barlovento() == 0.8 and cp.cp_pared_lateral() == -0.7
    assert cp.cp_pared_sotavento(10, 10) == -0.5 and cp.cp_pared_sotavento(20, 10) == -0.3
    assert cp.cp_pared_sotavento(40, 10) == -0.2


@pytest.mark.parametrize("theta,hl,succion,presion", [
    (20, 0.25, -0.3, 0.2), (25, 0.25, -0.2, 0.3), (30, 0.5, -0.2, 0.2), (35, 0.5, -0.2, 0.3), (45, 1.0, 0.0, 0.3),
])
def test_barlovento_valores_tabulados(theta, hl, succion, presion):
    c = cp.cp_cubierta_normal_cumbrera_barlovento(theta, hl * 10, 10)
    assert c.succion == pytest.approx(succion) and c.presion == pytest.approx(presion)


@pytest.mark.parametrize("theta,hl,esperado", [(10, 0.25, -0.7), (10, 0.5, -0.9), (10, 1.0, -1.3), (15, 1.0, -1.0), (20, 1.0, -0.7)])
def test_barlovento_celdas_de_un_solo_valor(theta, hl, esperado):
    # La 2005 no da un segundo valor en estas celdas (la 2025 sí: −0,18). Los 0,0* no son un caso de carga.
    c = cp.cp_cubierta_normal_cumbrera_barlovento(theta, hl * 10, 10)
    assert c.succion == pytest.approx(esperado)


def test_sotavento_y_interpolacion():
    assert cp.cp_cubierta_normal_cumbrera_sotavento(10, 2.5, 10) == -0.3
    assert cp.cp_cubierta_normal_cumbrera_sotavento(20, 10, 10) == -0.6
    assert cp.cp_cubierta_normal_cumbrera_sotavento(15, 5, 10) == -0.5
    # h/L = 0,4, θ = 15°: entre 0,25 (−0,5) y 0,5 (−0,7) → −0,62
    assert cp.cp_cubierta_normal_cumbrera_barlovento(15, 4, 10).succion == pytest.approx(-0.62)
    with pytest.raises(ValueError):
        cp.cp_cubierta_normal_cumbrera_barlovento(5, 2, 10)


@pytest.mark.parametrize("d_h,esperado", [(0.2, -0.9), (0.7, -0.9), (1.5, -0.5), (3.0, -0.3)])
def test_cubierta_baja_pendiente_h_l_menor_o_igual_05(d_h, esperado):
    assert cp.cp_cubierta_zona_baja_pendiente(5, 10, d_h * 5).succion == pytest.approx(esperado)


def test_cubierta_baja_pendiente_h_l_mayor_o_igual_1():
    assert cp.cp_cubierta_zona_baja_pendiente(10, 10, 2).succion == pytest.approx(-1.3)   # 0 a h/2
    assert cp.cp_cubierta_zona_baja_pendiente(10, 10, 8).succion == pytest.approx(-0.7)   # > h/2


def test_factor_reduccion_area_nota():
    assert cp.factor_reduccion_area(10) == 1.0 and cp.factor_reduccion_area(25) == 0.9 and cp.factor_reduccion_area(100) == 0.8


# --- Ensamblado (Art. 5.12.2.1, Ec. 15) --------------------------------------------------------------------------
PLANTA = PlantaEdificio(40, 20, 8, 15)


def _zona(r, d, nombre):
    return next(z for z in r[d] if z.nombre == nombre)


def test_presion_pared_barlovento_a_mano():
    r = ensamblar_edificio_2005(PLANTA, 45, 1.0, 0.85, 1.0, E.C, Cl.CERRADO, 0.85)
    qh = calcular_qz_2005(8, 45, 1.0, 0.85, 1.0, E.C)
    z = _zona(r, Dv.NORMAL_A_CUMBRERA, "Pared a barlovento (GCpi+)")
    assert z.p_neta == pytest.approx(qh * 0.85 * 0.8 - qh * 0.18)       # p = q·G·Cp − qi·GCpi
    assert z.cp == 0.8 and z.gcpi_utilizado == 0.18 and z.qi_utilizado == pytest.approx(qh)
    z = _zona(r, Dv.NORMAL_A_CUMBRERA, "Pared a barlovento (GCpi-)")
    assert z.p_neta == pytest.approx(qh * 0.85 * 0.8 + qh * 0.18)


def test_sin_caso_de_presion_artificial_en_celdas_de_un_valor():
    r = ensamblar_edificio_2005(PLANTA, 45, 1.0, 0.85, 1.0, E.C, Cl.CERRADO, 0.85)
    nombres = [z.nombre for z in r[Dv.NORMAL_A_CUMBRERA]]
    assert not any("caso presión" in n for n in nombres)                 # θ = 15°, h/L = 0,4 → sin segundo valor
    assert not any("caso presión" in z.nombre for z in r[Dv.PARALELA_A_CUMBRERA])
    r = ensamblar_edificio_2005(PlantaEdificio(40, 20, 8, 25), 45, 1.0, 0.85, 1.0, E.C, Cl.CERRADO, 0.85)
    assert any("caso presión" in z.nombre for z in r[Dv.NORMAL_A_CUMBRERA])  # θ = 25°: −0,2 / +0,3


def test_parcialmente_cerrado_usa_qz_de_la_abertura_en_gcpi_positivo():
    r = ensamblar_edificio_2005(PLANTA, 45, 1.0, 0.85, 1.0, E.C, Cl.PARCIALMENTE_CERRADO, 0.85, z_abertura=6)
    qh = calcular_qz_2005(8, 45, 1.0, 0.85, 1.0, E.C)
    qza = calcular_qz_2005(6, 45, 1.0, 0.85, 1.0, E.C)
    pos = _zona(r, Dv.NORMAL_A_CUMBRERA, "Pared a sotavento (GCpi+)")
    neg = _zona(r, Dv.NORMAL_A_CUMBRERA, "Pared a sotavento (GCpi-)")
    assert pos.qi_utilizado == pytest.approx(qza) and neg.qi_utilizado == pytest.approx(qh)
    assert pos.gcpi_utilizado == 0.55 and neg.gcpi_utilizado == -0.55


def test_kzt_por_direccion():
    r = ensamblar_edificio_2005(PLANTA, 45, {Dv.NORMAL_A_CUMBRERA: 1.0, Dv.PARALELA_A_CUMBRERA: 1.5}, 0.85, 1.0, E.C, Cl.CERRADO, 0.85)
    a = _zona(r, Dv.NORMAL_A_CUMBRERA, "Paredes laterales (GCpi+)").q_utilizado
    b = _zona(r, Dv.PARALELA_A_CUMBRERA, "Paredes laterales (GCpi+)").q_utilizado
    assert b == pytest.approx(1.5 * a)


# --- Comparación -------------------------------------------------------------------------------------------------
def _par(v05=45, v25=45):
    z05 = ensamblar_edificio_2005(PLANTA, v05, 1.0, 0.85, 1.0, E.C, Cl.CERRADO, 0.85)
    z25 = ensamblar_edificio(PLANTA, v25, 1.0, 0.85, 1.0, CategoriaExposicion.C, Cl.CERRADO, 0.85)
    return z05, z25


def test_comparacion_empareja_y_marca_zonas_exclusivas():
    filas = comparar(*_par())
    por = {(f.direccion, f.zona): f for f in filas}
    pared = por[(Dv.NORMAL_A_CUMBRERA, "Pared a barlovento (GCpi+)")]
    assert pared.cp_2005 == pared.cp_2025 == 0.8
    assert pared.variacion_pct == pytest.approx(0.0, abs=0.5)           # misma V, perfil casi igual
    solo_25 = por[(Dv.NORMAL_A_CUMBRERA, "Cubierta a barlovento - caso presión (GCpi+)")]
    assert solo_25.p_2005 is None and solo_25.p_2025 is not None and solo_25.variacion_pct is None


def test_comparacion_con_v_distinta_escala_con_el_cuadrado():
    filas = comparar(*_par(v05=45, v25=50))
    f = next(x for x in filas if x.zona == "Paredes laterales (GCpi+)" and x.direccion == Dv.NORMAL_A_CUMBRERA)
    assert f.variacion_pct == pytest.approx(((50 / 45) ** 2 - 1) * 100, abs=0.5)


def test_envolventes():
    e = envolventes(comparar(*_par()))
    assert len(e) == 2
    assert e[0].presion_2005 > 0 > e[0].succion_2005
    assert math.isclose(e[1].succion_2005, e[1].succion_2025, rel_tol=0.01)
