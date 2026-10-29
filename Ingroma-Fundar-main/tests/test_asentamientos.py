"""
Tests de A.5 — Asentamientos (inmediato + consolidación), opcional por
componente. Validación contra cálculo a mano de las mismas fórmulas.
"""

import math

import numpy as np

from fundar.core.geometria import Base
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import EsfuerzosFundacion
from fundar.core.parametros import FactoresProyecto
from fundar.core.resultado import Estado
from fundar.calculo.geotecnia import (
    _I_esquina,
    _Ip_centro,
    asentamiento_inmediato,
    asentamiento_consolidacion,
    verif_asentamiento_total,
)


def _base():
    return Base(L=2.4, B=2.4, h=0.5, Df=1.2, recubrimiento=0.075)


def _esf(N=900.0):
    return EsfuerzosFundacion(N_total=N, e_x=0.0, e_y=0.0, Vx=0.0, Vy=0.0)


def _ip_centro_numerico(m: float, n: int = 2000) -> float:
    """Coeficiente de influencia del CENTRO de un rectángulo flexible B×(mB),
    por integración numérica directa de Boussinesq (independiente de la
    fórmula cerrada del código): w = q(1-ν²)/(πE) · ∫∫ dA/r, B = 1."""
    xs = (np.arange(n) + 0.5) / n * m - m / 2.0
    ys = (np.arange(n) + 0.5) / n * 1.0 - 0.5
    X, Y = np.meshgrid(xs, ys)
    celda = (m / n) * (1.0 / n)
    return float((celda / np.hypot(X, Y)).sum() / math.pi)


def test_I_esquina_cuadrada_valor_conocido():
    # Esquina de un cuadrado flexible: la MITAD del centro (0,561 vs 1,122).
    assert math.isclose(_I_esquina(1.0), 0.561, rel_tol=2e-3)


def test_Ip_centro_cuadrada_valor_conocido():
    # Valor de tabla usual (Poulos & Davis) para el CENTRO de un cuadrado flexible.
    assert math.isclose(_Ip_centro(1.0), 1.122, rel_tol=2e-3)


def test_Ip_centro_es_el_doble_de_la_esquina():
    for m in (1.0, 1.5, 2.0, 5.0):
        assert math.isclose(_Ip_centro(m), 2.0 * _I_esquina(m), rel_tol=1e-12)


def test_Ip_centro_coincide_con_integracion_numerica_de_boussinesq():
    for m in (1.0, 2.0, 5.0):
        assert math.isclose(_Ip_centro(m), _ip_centro_numerico(m), rel_tol=3e-3)


def test_Ip_centro_crece_con_m():
    assert _Ip_centro(2.0) > _Ip_centro(1.0)
    assert _Ip_centro(5.0) > _Ip_centro(2.0)


def test_inmediato_none_sin_Es():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)  # sin Es
    assert asentamiento_inmediato(_esf(), base, suelo) is None


def test_inmediato_cuadrada_contra_valor_de_tabla():
    # Cuadrado 1×1, q = 100 kPa, Es = 10 MPa, ν = 0,3: el centro de un área
    # flexible asienta 1,122·q·B·(1-ν²)/Es = 10,21 mm (NO 20,4 mm: el factor 2
    # ya está contenido en el 1,122 del centro).
    base = Base(L=1.0, B=1.0, h=0.3, Df=1.0, recubrimiento=0.05)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=10.0, nu=0.30)
    esf = EsfuerzosFundacion(N_total=100.0, e_x=0.0, e_y=0.0, Vx=0.0, Vy=0.0)
    Si = asentamiento_inmediato(esf, base, suelo)
    assert math.isclose(Si, 1.122 * 100.0 * 1.0 * (1 - 0.30 ** 2) / 10_000.0, rel_tol=3e-3)
    assert math.isclose(Si * 1000.0, 10.21, abs_tol=0.05)


def test_inmediato_rectangular_contra_integracion_numerica():
    base = Base(L=2.0, B=1.0, h=0.3, Df=1.0, recubrimiento=0.05)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=10.0, nu=0.30)
    esf = EsfuerzosFundacion(N_total=200.0, e_x=0.0, e_y=0.0, Vx=0.0, Vy=0.0)  # q = 100 kPa
    esperado = _ip_centro_numerico(2.0) * 100.0 * 1.0 * (1 - 0.30 ** 2) / 10_000.0
    assert math.isclose(asentamiento_inmediato(esf, base, suelo), esperado, rel_tol=3e-3)


def test_inmediato_hand_calc():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, Es=20.0, nu=0.30)
    esf = _esf(900.0)
    Si = asentamiento_inmediato(esf, base, suelo)

    q = 900.0 / base.area
    Si_esperado = _Ip_centro(1.0) * q * base.B * (1 - 0.30 ** 2) / (20.0 * 1000.0)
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
