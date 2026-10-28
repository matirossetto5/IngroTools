"""
Tests del generador de combinaciones (A.4.3 últimas + servicio).

Escenario base:
  D  = 100 kN (compresión)
  L  =  50 kN
  Lr =  20 kN
  W1 = uplift −30 kN + horizontal Vx=40 kN
Se verifican combinaciones puntuales contra cálculo a mano.
"""

import math

from fundar.core.acciones import (
    TipoAccion, Solicitacion, HipotesisCarga, OpcionesCombinacion,
)
from fundar.core.solicitaciones import TipoCombinacion
from fundar.calculo.combinaciones import (
    generar_ultimas, generar_servicio, generar_todas,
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
    assert "A.4.3-1" in c.nombre


def test_A432_con_f1_default():
    combos = generar_ultimas(_base())
    # 1.2·100 + 1.6·50 + 0.5·20 = 210
    c = _find_N(combos, 210.0)
    assert c is not None
    assert "A.4.3-2" in c.nombre and "0.5·Lr" in c.nombre


def test_A434_viento_mayorado():
    combos = generar_ultimas(_base())
    # A.4.3-4 (fw=1.6): 1.2·100 + 1.6·(−30) + 0.5·50 + 0.5·20 = 107 ; Vx=1.6·40=64
    c = _find_N(combos, 107.0)
    assert c is not None
    assert math.isclose(c.Vx, 64.0, abs_tol=1e-6)


def test_A436_levantamiento():
    combos = generar_ultimas(_base())
    # 0.9·100 + 1.6·(−30) = 42 ; con viento -> tracción parcial, Vx=64
    c = _find_N(combos, 42.0)
    assert c is not None
    assert "A.4.3-6" in c.nombre


def test_factor_viento_configurable():
    combos = generar_ultimas(_base(), OpcionesCombinacion(factor_viento=1.5))
    # A.4.3-6: 0.9·100 + 1.5·(−30) = 45
    assert _find_N(combos, 45.0) is not None


def test_f1_igual_1():
    # f1 solo afecta al término L (A.4.3-3/-4/-5), nunca a Lr: en A.4.3-2 y A.4.3-4 el
    # grupo (Lr ó S ó R) lleva el factor fijo 0.5 (mismo criterio que IngroCZ).
    combos = generar_ultimas(_base(), OpcionesCombinacion(f1=1.0))
    # A.4.3-2: 1.2·100 + 1.6·50 + 0.5·20 = 210   (no 220)
    assert _find_N(combos, 210.0) is not None
    assert _find_N(combos, 220.0) is None
    # A.4.3-4 (fw=1.6): 1.2·100 + 1.6·(−30) + 1.0·50 + 0.5·20 = 132
    assert _find_N(combos, 132.0) is not None


def test_viento_acompanante_es_la_mitad_del_factor_de_carga():
    hip = [_hip("PP", TipoAccion.D, N=100.0), _hip("Cub", TipoAccion.Lr, N=20.0),
           _hip("V", TipoAccion.W, N=-30.0, Vx=40.0)]
    # A.4.3-3 con W de servicio (fw=1.6): 1.2·100 + 1.6·20 + 0.8·(−30) = 128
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
    # y las últimas con W último: A.4.3-6 = 0.9·100 + 1.0·(−30) = 60
    assert _find_N(generar_ultimas(hip, OpcionesCombinacion(factor_viento=1.0)), 60.0) is not None


def test_viento_y_sismo_por_separado():
    hip = _base() + [_hip("Sx", TipoAccion.E, N=10.0, Vx=25.0)]
    combos = generar_ultimas(hip)
    # A.4.3-5: 1.2·100 + 1.0·10 + 0.5·(L+Lr) + 0.2·S = 120+10+0.5·70+0 = 165
    assert _find_N(combos, 165.0) is not None
    # y las de viento (A.4.3-4) siguen presentes
    assert _find_N(combos, 107.0) is not None


def test_dos_hipotesis_viento_generan_combos_distintos():
    hip = [
        _hip("PP", TipoAccion.D, N=100.0),
        _hip("V0", TipoAccion.W, N=-20.0, Vx=30.0),
        _hip("V90", TipoAccion.W, N=-25.0, Vy=35.0),
    ]
    combos = generar_ultimas(hip)
    # A.4.3-6 para V0: 0.9·100 + 1.6·(−20)=58, Vx=48 ; para V90: 90+1.6·(−25)=50, Vy=56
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
