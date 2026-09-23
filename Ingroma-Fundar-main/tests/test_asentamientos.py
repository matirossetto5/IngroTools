"""
Tests de A.5 — Asentamientos (inmediato + consolidación), opcional por
componente. Validación contra cálculo a mano de las mismas fórmulas.
"""

import math

from fundar.core.geometria import Base
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import EsfuerzosFundacion
from fundar.core.parametros import FactoresProyecto
from fundar.core.resultado import Estado
from fundar.calculo.geotecnia import (
    _Ip_esquina,
    asentamiento_inmediato,
    asentamiento_consolidacion,
    verif_asentamiento_total,
)


def _base():
    return Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)


def _esf(N=900.0):
    return EsfuerzosFundacion(N_total=N, e_x=0.0, e_y=0.0, Vx=0.0, Vy=0.0)


def test_Ip_esquina_cuadrada_valor_conocido():
    # Valor de tabla usual para esquina de área cuadrada flexible ≈ 1.12.
    assert math.isclose(_Ip_esquina(1.0), 1.122, rel_tol=2e-3)


def test_Ip_esquina_crece_con_m():
    assert _Ip_esquina(2.0) > _Ip_esquina(1.0)
    assert _Ip_esquina(5.0) > _Ip_esquina(2.0)


def test_inmediato_none_sin_Es():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)  # sin Es
    assert asentamiento_inmediato(_esf(), base, suelo) is None


def test_inmediato_hand_calc():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=20.0, nu=0.30)
    esf = _esf(900.0)
    Si = asentamiento_inmediato(esf, base, suelo)

    q = 900.0 / base.area
    m = 1.0  # base cuadrada
    Ip = _Ip_esquina(m)
    Si_esperado = 2.0 * Ip * q * base.B * (1 - 0.30 ** 2) / (20.0 * 1000.0)
    assert math.isclose(Si, Si_esperado, rel_tol=1e-9)
    assert 0.0 < Si < 0.2   # orden de magnitud razonable (< 20 cm)


def test_consolidacion_none_sin_datos():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)  # sin Cc/e0/H
    assert asentamiento_consolidacion(_esf(), base, suelo) is None


def test_consolidacion_hand_calc():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Cc=0.25, e0=0.8, H_compresible=2.0)
    esf = _esf(900.0)
    Sc = asentamiento_consolidacion(esf, base, suelo)

    q = 900.0 / base.area
    z = 1.0
    delta_sigma = q * base.B * base.L / ((base.B + z) * (base.L + z))
    sigma0 = 18.0 * (base.Df + z)
    Sc_esperado = 0.25 * 2.0 / (1 + 0.8) * math.log10((sigma0 + delta_sigma) / sigma0)
    assert math.isclose(Sc, Sc_esperado, rel_tol=1e-9)


def test_verif_total_none_sin_ningun_dato():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)
    assert verif_asentamiento_total(_esf(), base, suelo) is None


def test_verif_total_suma_componentes_y_verifica():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=20.0, nu=0.30,
                  Cc=0.25, e0=0.8, H_compresible=2.0)
    esf = _esf(900.0)
    Si = asentamiento_inmediato(esf, base, suelo)
    Sc = asentamiento_consolidacion(esf, base, suelo)
    v = verif_asentamiento_total(esf, base, suelo)
    assert math.isclose(v.demanda, Si + Sc, rel_tol=1e-9)
    assert v.capacidad == FactoresProyecto().asentamiento_admisible


def test_verif_total_no_verifica_si_excede_limite():
    base = _base()
    # Estrato muy compresible -> asentamiento grande, debería NO VERIFICA.
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Cc=0.9, e0=1.5, H_compresible=6.0)
    v = verif_asentamiento_total(_esf(900.0), base, suelo)
    assert v.estado is Estado.NO_VERIFICA


def test_solo_un_componente_disponible():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=20.0)  # solo inmediato
    v = verif_asentamiento_total(_esf(900.0), base, suelo)
    assert v is not None
    Si = asentamiento_inmediato(_esf(900.0), base, suelo)
    assert math.isclose(v.demanda, Si, rel_tol=1e-9)
