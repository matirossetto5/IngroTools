"""
Tests de cierre del módulo de zapata aislada: distribución en franja central
(art. 13.3.3.3), separación de armadura (B.8, art. 8.7.2.2 + 25.2.1) y anclaje
en compresión de dowels (art. 25.4.9).
"""

import math

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.resultado import Estado
from fundar.calculo.estructural import (
    distribucion_franja_central,
    area_barra,
    separacion_barras,
    verif_separacion_maxima,
    verif_separacion_minima,
    ldc_compresion_con_pasos,
    verif_anclaje_compresion,
    recubrimiento_minimo,
    verif_recubrimiento_minimo,
)
from fundar.calculo.pipeline import calcular_zapata

HORM = Hormigon(fc=25.0)
ACERO = Acero(fy=420.0)


# --- Distribución en franja central (13.3.3.3) ---------------------------
def test_franja_central_base_cuadrada_no_aplica():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)
    assert distribucion_franja_central(base, 2000.0, 2000.0) is None


def test_franja_central_base_rectangular():
    # L=3.0, B=2.0 -> B es el lado corto -> As_y se bandea.
    base = Base(L=3.0, B=2.0, h=0.5, Df=1.2, recubrimiento=0.075)
    As_x, As_y = 2000.0, 1800.0
    f = distribucion_franja_central(base, As_x, As_y)
    beta = 3.0 / 2.0
    gamma_s = 2.0 / (beta + 1.0)
    assert f.direccion_corta == "y"
    assert math.isclose(f.beta, beta, rel_tol=1e-9)
    assert math.isclose(f.gamma_s, gamma_s, rel_tol=1e-9)
    assert f.banda_ancho == 2.0        # lado corto = B
    assert math.isclose(f.As_banda, gamma_s * As_y, rel_tol=1e-9)
    assert math.isclose(f.As_resto, (1 - gamma_s) * As_y, rel_tol=1e-9)
    # Consistencia: banda + resto = As_y total.
    assert math.isclose(f.As_banda + f.As_resto, As_y, rel_tol=1e-9)


def test_franja_central_L_menor_que_B():
    # B > L -> L es el lado corto -> As_x se bandea, banda_ancho = L.
    base = Base(L=2.0, B=3.0, h=0.5, Df=1.2, recubrimiento=0.075)
    f = distribucion_franja_central(base, 2000.0, 1800.0)
    assert f.direccion_corta == "x"
    assert f.banda_ancho == 2.0


# --- Separación de armadura (B.8) -----------------------------------------
def test_separacion_barras_calculo():
    n, s, _pasos = separacion_barras(2160.0, 2.4, 0.016, 0.075)
    area = area_barra(0.016)
    n_esperado = math.ceil(2160.0 / area)
    assert n == n_esperado
    disponible = 2.4 - 2.0 * (0.075 + 0.016 / 2.0)
    assert math.isclose(s, disponible / (n - 1), rel_tol=1e-9)
    # con tope de separación se agregan barras en vez de informar que no cumple
    n2, s2, _pasos = separacion_barras(2160.0, 2.4, 0.016, 0.075, s_max=0.15)
    assert n2 > n and s2 <= 0.15


def test_separacion_maxima_verifica():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)
    v = verif_separacion_maxima(0.20, base)
    # min(2*0.5, 0.3) = 0.3 m
    assert v.capacidad == 0.3
    assert v.estado is Estado.VERIFICA


def test_separacion_maxima_no_verifica():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)
    v = verif_separacion_maxima(0.35, base)
    assert v.estado is Estado.NO_VERIFICA


def test_separacion_minima():
    # s=0.22, db=0.016 -> s_libre=0.204 ; s_min=max(25,16,(4/3)*20)=26.67mm
    v = verif_separacion_minima(0.22, 0.016, d_agg=0.020)
    assert math.isclose(v.capacidad, 0.22 - 0.016, rel_tol=1e-9)
    assert math.isclose(v.demanda, max(0.025, 0.016, (4/3)*0.020), rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


# --- Anclaje en compresión de dowels (25.4.9) -----------------------------
def test_ldc_hand_calc():
    ldc, _ = ldc_compresion_con_pasos(0.016, HORM, ACERO, confinada=False)
    a = 0.24 * 420.0 * 1.0 / (1.0 * 5.0) * 16.0    # mm
    b = 0.043 * 420.0 * 1.0 * 16.0                  # mm
    esperado_mm = max(a, b, 200.0)
    assert math.isclose(ldc * 1000.0, esperado_mm, rel_tol=1e-9)


def test_ldc_minimo_200():
    # Barra muy fina -> domina el mínimo de 200 mm.
    ldc, _ = ldc_compresion_con_pasos(0.006, Hormigon(fc=40.0), ACERO)
    assert math.isclose(ldc, 0.200, rel_tol=1e-9)


def test_verif_anclaje_compresion():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)
    v = verif_anclaje_compresion(base, 0.016, 0.020, HORM, ACERO)
    assert math.isclose(v.demanda, ldc_compresion_con_pasos(0.016, HORM, ACERO)[0], rel_tol=1e-12)
    # la espera apoya sobre las dos capas de la malla inferior (Ø20)
    assert math.isclose(v.capacidad, 0.5 - 0.075 - 0.040, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


# --- Recubrimiento mínimo (Tabla 20.5.1.3.1) ------------------------------
def test_recubrimiento_minimo_sobre_limpieza():
    # (a) fundación sobre capa de limpieza: 55mm (control) / 60mm (otros).
    assert recubrimiento_minimo(0.016, con_capa_limpieza=True, control_ejecucion=True) == 0.055
    assert recubrimiento_minimo(0.016, con_capa_limpieza=True, control_ejecucion=False) == 0.060


def test_recubrimiento_minimo_contacto_directo():
    # (b) contacto directo con el suelo, sin limpieza: depende de db.
    assert recubrimiento_minimo(0.020, con_capa_limpieza=False, control_ejecucion=True) == 0.040
    assert recubrimiento_minimo(0.020, con_capa_limpieza=False, control_ejecucion=False) == 0.045
    assert recubrimiento_minimo(0.012, con_capa_limpieza=False, control_ejecucion=True) == 0.035
    assert recubrimiento_minimo(0.012, con_capa_limpieza=False, control_ejecucion=False) == 0.040


def test_verif_recubrimiento_verifica_con_75mm():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)
    v = verif_recubrimiento_minimo(base, 0.016)  # default: con limpieza, sin control
    assert v.capacidad == 0.075
    assert v.demanda == 0.060
    assert v.estado is Estado.VERIFICA


def test_verif_recubrimiento_no_verifica_insuficiente():
    base = Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.030)
    v = verif_recubrimiento_minimo(base, 0.016)
    assert v.estado is Estado.NO_VERIFICA


# --- Integración en el pipeline --------------------------------------------
def test_pipeline_base_rectangular_incluye_franja():
    base = Base(L=3.0, B=2.0, h=0.5, Df=1.2, recubrimiento=0.075)
    columna = Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0),
        Combinacion("U", TipoCombinacion.ULTIMA, N=1350.0),
    ]
    rz = calcular_zapata(base, columna, suelo, HORM, ACERO, combos)
    assert rz.franja is not None
    assert rz.franja.direccion_corta == "y"
    assert "n_barras_x" in rz.armaduras
    assert "separacion_x" in rz.armaduras


def test_pipeline_base_cuadrada_sin_franja():
    rz = calcular_zapata(
        Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075),
        Columna(bx=0.4, by=0.4),
        Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0),
        HORM, ACERO,
        [Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0),
         Combinacion("U", TipoCombinacion.ULTIMA, N=1350.0)],
    )
    assert rz.franja is None
