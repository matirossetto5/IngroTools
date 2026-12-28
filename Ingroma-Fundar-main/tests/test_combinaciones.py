"""
Tests del generador de combinaciones (2.3.2 últimas + servicio).

Escenario base:
  D  = 100 kN (compresión)
  L  =  50 kN
  Lr =  20 kN
  W1 = uplift −30 kN + horizontal Vx=40 kN
Se verifican combinaciones puntuales contra cálculo a mano.
"""

import math

import pytest

from fundar.core.acciones import (
    TipoAccion, Solicitacion, HipotesisCarga, OpcionesCombinacion,
)
from fundar.core.solicitaciones import TipoCombinacion
from fundar.calculo.combinaciones import (
    generar_ultimas, generar_servicio, generar_todas, generar_todas_columnas,
)


def _hip(nombre, tipo, N=0.0, Vx=0.0, Vy=0.0, Mx=0.0, My=0.0):
    return HipotesisCarga(nombre, tipo, Solicitacion(N, Vx, Vy, Mx, My))


def _base():
    return [
        _hip("PP", TipoAccion.D, N=100.0),
        _hip("Sob", TipoAccion.L, N=50.0),
        _hip("Cub", TipoAccion.Lr, N=20.0),
        _hip("V180", TipoAccion.W, N=-30.0, Vx=40.0),
    ]


def _find_N(combos, N, tol=1e-6):
    """Devuelve la combinación cuyo N coincide (o None)."""
    for c in combos:
        if math.isclose(c.N, N, abs_tol=tol):
            return c
    return None


def test_A431_solo_permanente():
    combos = generar_ultimas([_hip("PP", TipoAccion.D, N=100.0)])
    c = _find_N(combos, 140.0)
    assert c is not None            # 1.4·100
    assert c.tipo is TipoCombinacion.ULTIMA
    assert "2.3.2-1" in c.nombre


def test_A432_con_f1_default():
    combos = generar_ultimas(_base())
    # 1.2·100 + 1.6·50 + 0.5·20 = 210
    c = _find_N(combos, 210.0)
    assert c is not None
    assert "2.3.2-2" in c.nombre and "0.5·Lr" in c.nombre


def test_A434_viento_mayorado():
    combos = generar_ultimas(_base())
    # 2.3.2-4 (fw=1.6): 1.2·100 + 1.6·(−30) + 0.5·50 + 0.5·20 = 107 ; Vx=1.6·40=64
    c = _find_N(combos, 107.0)
    assert c is not None
    assert math.isclose(c.Vx, 64.0, abs_tol=1e-6)


def test_A436_levantamiento():
    combos = generar_ultimas(_base())
    # 0.9·100 + 1.6·(−30) = 42 ; con viento -> tracción parcial, Vx=64
    c = _find_N(combos, 42.0)
    assert c is not None
    assert "2.3.2-6" in c.nombre


def test_factor_viento_configurable():
    combos = generar_ultimas(_base(), OpcionesCombinacion(factor_viento=1.5))
    # 2.3.2-6: 0.9·100 + 1.5·(−30) = 45
    assert _find_N(combos, 45.0) is not None


def test_f1_igual_1():
    # f1 solo afecta al término L (2.3.2-3/-4/-5), nunca a Lr: en 2.3.2-2 y 2.3.2-4 el
    # grupo (Lr ó S ó R) lleva el factor fijo 0.5 (mismo criterio que IngroCZ).
    combos = generar_ultimas(_base(), OpcionesCombinacion(f1=1.0))
    # 2.3.2-2: 1.2·100 + 1.6·50 + 0.5·20 = 210   (no 220)
    assert _find_N(combos, 210.0) is not None
    assert _find_N(combos, 220.0) is None
    # 2.3.2-4 (fw=1.6): 1.2·100 + 1.6·(−30) + 1.0·50 + 0.5·20 = 132
    assert _find_N(combos, 132.0) is not None


def test_viento_acompanante_es_la_mitad_del_factor_de_carga():
    hip = [_hip("PP", TipoAccion.D, N=100.0), _hip("Cub", TipoAccion.Lr, N=20.0),
           _hip("V", TipoAccion.W, N=-30.0, Vx=40.0)]
    # 2.3.2-3 con W de servicio (fw=1.6): 1.2·100 + 1.6·20 + 0.8·(−30) = 128
    assert _find_N(generar_ultimas(hip), 128.0) is not None
    # con W último (fw=1.0): 1.2·100 + 1.6·20 + 0.5·(−30) = 137
    assert _find_N(generar_ultimas(hip, OpcionesCombinacion(factor_viento=1.0)), 137.0) is not None


def test_viento_ultimo_usa_0_6_en_servicio():
    hip = [_hip("PP", TipoAccion.D, N=100.0), _hip("V", TipoAccion.W, N=-30.0, Vx=40.0)]
    # W de servicio: Serv-5 = D + W = 70 ; Serv-7 = 0.6·D + W = 30
    serv = generar_servicio(hip, OpcionesCombinacion(factor_viento=1.6))
    assert _find_N(serv, 70.0) is not None and _find_N(serv, 30.0) is not None
    # W último: Serv-5 = D + 0.6·W = 82 ; Serv-7 = 0.6·D + 0.6·W = 42 ; Vx = 0.6·40 = 24
    serv = generar_servicio(hip, OpcionesCombinacion(factor_viento=1.0))
    assert _find_N(serv, 82.0) is not None
    c = _find_N(serv, 42.0)
    assert c is not None and math.isclose(c.Vx, 24.0, abs_tol=1e-9)
    # y las últimas con W último: 2.3.2-6 = 0.9·100 + 1.0·(−30) = 60
    assert _find_N(generar_ultimas(hip, OpcionesCombinacion(factor_viento=1.0)), 60.0) is not None


def test_viento_y_sismo_por_separado():
    hip = _base() + [_hip("Sx", TipoAccion.E, N=10.0, Vx=25.0)]
    combos = generar_ultimas(hip)
    # 2.3.2-5: 1.2·100 + 1.0·10 + 0.5·L + 0.2·S = 120+10+0.5·50+0 = 155. Lr no entra en esta
    # combinación (antes se le sumaba 0.5·Lr, que el art. 2.3.2 no pide).
    sismica = _find_N(combos, 155.0)
    assert sismica is not None and "2.3.2-5" in sismica.nombre and "Lr" not in sismica.nombre
    assert "2.3.2-7" in _find_N(combos, 100.0).nombre       # 0.9·100 + 10
    # y las de viento (2.3.2-4) siguen presentes
    assert _find_N(combos, 107.0) is not None


def test_dos_hipotesis_viento_generan_combos_distintos():
    hip = [
        _hip("PP", TipoAccion.D, N=100.0),
        _hip("V0", TipoAccion.W, N=-20.0, Vx=30.0),
        _hip("V90", TipoAccion.W, N=-25.0, Vy=35.0),
    ]
    combos = generar_ultimas(hip)
    # 2.3.2-6 para V0: 0.9·100 + 1.6·(−20)=58, Vx=48 ; para V90: 90+1.6·(−25)=50, Vy=56
    c0 = _find_N(combos, 58.0)
    c90 = _find_N(combos, 50.0)
    assert c0 is not None and math.isclose(c0.Vx, 48.0, abs_tol=1e-6)
    assert c90 is not None and math.isclose(c90.Vy, 56.0, abs_tol=1e-6)


def test_servicio_incluye_D_y_combinadas():
    combos = generar_servicio(_base())
    assert all(c.tipo is TipoCombinacion.SERVICIO for c in combos)
    assert _find_N(combos, 100.0) is not None       # Serv-1: D
    assert _find_N(combos, 150.0) is not None       # Serv-2: D+L
    # Serv-7: 0.6·100 + (−30) = 30, Vx=40
    c = _find_N(combos, 30.0)
    assert c is not None and math.isclose(c.Vx, 40.0, abs_tol=1e-6)


def test_generar_todas_mezcla_tipos():
    combos = generar_todas(_base())
    tipos = {c.tipo for c in combos}
    assert TipoCombinacion.SERVICIO in tipos
    assert TipoCombinacion.ULTIMA in tipos


def test_suma_dentro_de_tipo():
    # Dos permanentes se suman.
    hip = [_hip("PP", TipoAccion.D, N=60.0), _hip("Losa", TipoAccion.D, N=40.0)]
    combos = generar_ultimas(hip)
    assert _find_N(combos, 140.0) is not None       # 1.4·(60+40)


def test_fluidos_y_empuje_de_suelo():
    """Art. 2.3.2: F lleva el factor de D en 1–5 y 7; H, 1.6 si se suma y 0.9 si se opone."""
    hip = [_hip("PP", TipoAccion.D, N=100.0), _hip("Agua", TipoAccion.F, N=20.0),
           _hip("Empuje", TipoAccion.H, Vx=10.0), _hip("V", TipoAccion.W, N=-30.0)]
    por_nombre = {c.nombre: c for c in generar_ultimas(hip, OpcionesCombinacion(factor_viento=1.0))}
    c1 = [c for n, c in por_nombre.items() if n.startswith("2.3.2-1:")]
    assert sorted((c.N, c.Vx) for c in c1) == [(pytest.approx(168.0), pytest.approx(9.0)),
                                               (pytest.approx(168.0), pytest.approx(16.0))]
    c6 = [c for n, c in por_nombre.items() if n.startswith("2.3.2-6:")]
    assert {round(c.N, 6) for c in c6} == {60.0}                     # 0.9·100 − 30, sin F
    assert all(math.isclose(c.N_permanente, 100.0) and c.factor_D == 0.9 for c in c6)


def test_columnas_con_hipotesis_nulas_reciben_las_mismas_combinaciones():
    """En una base combinada, una acción que en una columna vale 0 no puede borrar combinaciones de
    esa columna: las filas dejarían de corresponderse."""
    con = [_hip("PP", TipoAccion.D, N=100.0), _hip("L", TipoAccion.L, N=50.0), _hip("V", TipoAccion.W, N=-30.0)]
    sin = [_hip("PP", TipoAccion.D, N=80.0), _hip("L", TipoAccion.L), _hip("V", TipoAccion.W)]
    a, b = generar_todas_columnas([con, sin], OpcionesCombinacion())
    assert [c.nombre for c in a] == [c.nombre for c in b]
    i = next(k for k, c in enumerate(a) if c.nombre.startswith("2.3.2-2"))
    assert a[i].N == pytest.approx(200.0) and b[i].N == pytest.approx(96.0)
