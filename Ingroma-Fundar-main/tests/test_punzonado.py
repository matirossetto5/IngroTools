"""
Tests de B.3 — punzonado biaxial (art. 22.6 + 8.4.4, λs=1.0 por art. 13.2.6.2b).

Validación:
  - vc (Tabla 22.5.6.2) contra cálculo a mano del menor de las tres expresiones.
  - Vu y vu del caso céntrico contra cálculo analítico.
  - El momento desbalanceado aumenta vu (γv·Msc·c/Jc > 0).
"""

import math

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.calculo.estructural import (
    vc_punzonado,
    verif_punzonado_biaxial,
    _jc_y_gamma,
)

HORM = Hormigon(fc=25.0)


def _base():
    return Base(L=2.0, B=2.0, h=0.40, Df=1.0, recubrimiento=0.075)


def _col():
    return Columna(bx=0.40, by=0.40)


def test_vc_punzonado_columna_cuadrada():
    # β=1, d=0.34, bo=2.96, αs=40, λs=1, √25=5
    d, bo = 0.34, 2.96
    vc = vc_punzonado(HORM, beta_col=1.0, d=d, bo=bo, alfa_s=40.0, lambda_s=1.0)
    va = 0.33 * 5.0
    vb = 0.17 * (1 + 2 / 1.0) * 5.0
    vc_c = 0.083 * (2 + 40.0 * d / bo) * 5.0
    assert math.isclose(vc, min(va, vb, vc_c), rel_tol=1e-9)
    assert math.isclose(vc, 0.33 * 5.0, rel_tol=1e-9)   # gobierna (a) = 1.65 MPa


def test_punzonado_centrico():
    base, col = _base(), _col()
    Nu = 800.0
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu)
    v = verif_punzonado_biaxial(combo, base, col, d_x=0.34, d_y=0.34, horm=HORM)
    # d=0.34; b1=0.74; bo=2.96; Ac=1.0064; q=200; Acrit=0.5476
    # Vu = 800 - 200·0.5476 = 690.48 kN ; vu = Vu/Ac/1000 = 0.6861 MPa
    Ac = 2.96 * 0.34
    Vu = 800.0 - 200.0 * 0.74 * 0.74
    vu_esperado = Vu / Ac / 1000.0
    assert math.isclose(v.demanda, vu_esperado, rel_tol=5e-3)
    # φvc = 0.75·1.65 = 1.2375 MPa
    assert math.isclose(v.capacidad, 0.75 * 0.33 * 5.0, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


def test_momento_aumenta_vu():
    base, col = _base(), _col()
    Nu = 800.0
    sin_M = verif_punzonado_biaxial(
        Combinacion("U", TipoCombinacion.ULTIMA, N=Nu),
        base, col, 0.34, 0.34, HORM,
    )
    con_M = verif_punzonado_biaxial(
        Combinacion("U+M", TipoCombinacion.ULTIMA, N=Nu, Mx=80.0, My=60.0),
        base, col, 0.34, 0.34, HORM,
    )
    # La transferencia de momento debe elevar vu.
    assert con_M.demanda > sin_M.demanda


def test_gamma_v_columna_cuadrada():
    # Para columna cuadrada b1=b2 -> γf = 1/(1+2/3) = 0.6 ; γv = 0.4
    Jc, c, gv = _jc_y_gamma(0.40, 0.40, 0.34)
    assert math.isclose(gv, 0.4, rel_tol=1e-9)
