"""Tests del traslado de esfuerzos al plano de fundación (§4)."""

import math

import pytest

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.calculo.traslado import trasladar, peso_propio_base, peso_relleno


HORM = Hormigon(fc=25.0, peso_especifico=25.0)


def _base():
    # L=2.0, B=2.0, h=0.4, Df=1.0
    return Base(L=2.0, B=2.0, h=0.4, Df=1.0, recubrimiento=0.075)


def test_peso_propio_y_relleno():
    base = _base()
    col = Columna(bx=0.3, by=0.3)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    # Peso propio = 2*2*0.4 * 25 = 40 kN
    assert math.isclose(peso_propio_base(base, HORM), 40.0, rel_tol=1e-12)
    # Relleno: (4 - 0.09) m² * (1.0-0.4) m * 18 = 3.91*0.6*18 = 42.228 kN
    assert math.isclose(peso_relleno(base, col, suelo), 42.228, rel_tol=1e-9)


def test_carga_centrica_sin_excentricidad():
    base = _base()
    col = Columna(bx=0.3, by=0.3)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    combo = Combinacion("D", TipoCombinacion.SERVICIO, N=500.0)
    esf = trasladar(combo, base, col, suelo, HORM)
    assert esf.e_x == 0.0 and esf.e_y == 0.0
    # N_total = 500 + 40 + 42.228
    assert math.isclose(esf.N_total, 582.228, rel_tol=1e-9)


def test_excentricidad_por_momento_y_corte():
    base = _base()          # h = 0.4
    col = Columna(bx=0.3, by=0.3)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    # My = 50, Vx = 20  -> e_x = (50 + 20*0.4)/N_total
    combo = Combinacion("D+W", TipoCombinacion.SERVICIO, N=500.0, Vx=20.0, My=50.0)
    esf = trasladar(combo, base, col, suelo, HORM)
    e_x_esperado = (50.0 + 20.0 * 0.4) / esf.N_total
    assert math.isclose(esf.e_x, e_x_esperado, rel_tol=1e-12)
    assert esf.e_y == 0.0


def test_excentricidad_columna_corrida():
    """Columna excéntrica (pos_x != 0): el axial de columna aporta N*pos_x
    al momento respecto del centro de la base."""
    base = _base()          # h = 0.4
    col = Columna(bx=0.3, by=0.3, pos_x=0.6, pos_y=-0.4)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    combo = Combinacion("D+W", TipoCombinacion.SERVICIO, N=500.0, Vx=20.0, My=50.0)
    esf = trasladar(combo, base, col, suelo, HORM)
    e_x_esperado = (50.0 + 20.0 * 0.4 + 500.0 * 0.6) / esf.N_total
    e_y_esperado = (500.0 * -0.4) / esf.N_total
    assert math.isclose(esf.e_x, e_x_esperado, rel_tol=1e-12)
    assert math.isclose(esf.e_y, e_y_esperado, rel_tol=1e-12)


def test_columna_centrada_pos_cero_no_cambia_formula():
    """pos_x=pos_y=0.0 (default) debe reproducir exactamente el caso anterior."""
    base = _base()
    col = Columna(bx=0.3, by=0.3, pos_x=0.0, pos_y=0.0)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    combo = Combinacion("D+W", TipoCombinacion.SERVICIO, N=500.0, Vx=20.0, My=50.0)
    esf = trasladar(combo, base, col, suelo, HORM)
    e_x_esperado = (50.0 + 20.0 * 0.4) / esf.N_total
    assert math.isclose(esf.e_x, e_x_esperado, rel_tol=1e-12)
    assert esf.e_y == 0.0


def test_traccion_neta_lanza_error():
    base = _base()
    col = Columna(bx=0.3, by=0.3)
    suelo = Suelo(q_adm=0.2, peso_especifico=18.0)
    combo = Combinacion("levant", TipoCombinacion.SERVICIO, N=-200.0)
    with pytest.raises(ValueError):
        trasladar(combo, base, col, suelo, HORM)
