"""
Tests del Bloque A — verificaciones geotécnicas (servicio).

Validación:
  - factores_capacidad contra valores de tabla (Vesić): φ=30° y φ=0.
  - capacidad_carga_ultima (caso céntrico) contra cálculo a mano.
  - verif_* contra cálculos a mano de FS y presiones.
"""

import math

from fundar.core.geometria import Base
from fundar.core.parametros import FactoresProyecto
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import EsfuerzosFundacion
from fundar.core.suelo import Suelo
from fundar.calculo.presiones import distribucion_presiones
from fundar.calculo.geotecnia import (
    factores_capacidad,
    capacidad_carga_ultima,
    verif_capacidad_portante,
    verif_vuelco,
    verif_deslizamiento,
    verif_despegue,
)


def _base():
    return Base(L=2.0, B=2.0, h=0.4, Df=1.0, recubrimiento=0.075)


# --- Factores de capacidad (Vesić) ---------------------------------------
def test_factores_phi_30():
    Nc, Nq, Ng = factores_capacidad(30.0)
    assert math.isclose(Nq, 18.401, rel_tol=1e-3)
    assert math.isclose(Nc, 30.140, rel_tol=1e-3)
    assert math.isclose(Ng, 22.402, rel_tol=1e-3)   # Vesić


def test_factores_phi_0():
    Nc, Nq, Ng = factores_capacidad(0.0)
    assert math.isclose(Nc, math.pi + 2, rel_tol=1e-9)
    assert Nq == 1.0 and Ng == 0.0


# --- Capacidad de carga última (céntrica) --------------------------------
def test_capacidad_centrica_hand_calc():
    base = _base()   # B=L=2, Df=1
    suelo = Suelo(peso_especifico=18.0, cohesion=0.0, phi=30.0)
    esf = EsfuerzosFundacion(N_total=500.0, e_x=0.0, e_y=0.0, Vx=0, Vy=0)
    rc = capacidad_carga_ultima(esf, base, suelo, FactoresProyecto())
    # Cálculo a mano: q_ult ≈ 839.8 kPa (term_q≈597.85 + term_γ≈241.94)
    assert math.isclose(rc.q_ult, 839.8, rel_tol=2e-3)
    assert math.isclose(rc.q_adm, 839.8 / 3.0, rel_tol=2e-3)  # FS=3


# --- A.2 Capacidad portante (modo directo) -------------------------------
def test_a2_directo_verifica():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)  # kPa
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.0, e_y=0.0, Vx=0, Vy=0)
    pres = distribucion_presiones(esf, base)
    v = verif_capacidad_portante(esf, base, suelo, pres)
    # σ = 600/4 = 150 kPa ≤ 250 -> verifica
    assert math.isclose(v.demanda, 150.0, rel_tol=1e-9)
    assert v.capacidad == 250.0
    assert v.estado is Estado.VERIFICA


def test_a2_directo_no_verifica():
    base = _base()
    suelo = Suelo(q_adm=120.0, peso_especifico=18.0)
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.0, e_y=0.0, Vx=0, Vy=0)
    pres = distribucion_presiones(esf, base)
    v = verif_capacidad_portante(esf, base, suelo, pres)
    assert v.estado is Estado.NO_VERIFICA  # 150 > 120


# --- A.3 Vuelco ----------------------------------------------------------
def test_a3_vuelco():
    base = Base(L=2.0, B=3.0, h=0.4, Df=1.0, recubrimiento=0.075)
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.2, e_y=0.1, Vx=0, Vy=0)
    v = verif_vuelco(esf, base)
    # FS_x = (2/2)/0.2 = 5.0 ; FS_y = (3/2)/0.1 = 15 ; min = 5.0
    assert math.isclose(v.capacidad, 5.0, rel_tol=1e-9)
    assert v.demanda == 1.5
    assert v.estado is Estado.VERIFICA


# --- A.4 Deslizamiento ---------------------------------------------------
def test_a4_deslizamiento():
    base = _base()
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=20.0)
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.0, e_y=0.0, Vx=30.0, Vy=40.0)
    pres = distribucion_presiones(esf, base)
    v = verif_deslizamiento(esf, base, suelo, pres)
    # H = 50 ; R = 600·tan20° = 218.38 ; FS = 4.368
    assert math.isclose(v.capacidad, 600.0 * math.tan(math.radians(20)) / 50.0, rel_tol=1e-6)
    assert v.estado is Estado.VERIFICA


# --- A.6 Despegue --------------------------------------------------------
def test_a6_despegue_verifica():
    base = Base(L=2.0, B=3.0, h=0.4, Df=1.0, recubrimiento=0.075)
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.2, e_y=0.1, Vx=0, Vy=0)
    v = verif_despegue(esf, base)
    # 6·0.2/2 + 6·0.1/3 = 0.6 + 0.2 = 0.8 ≤ 1
    assert math.isclose(v.demanda, 0.8, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


def test_a6_despegue_no_verifica():
    base = Base(L=2.0, B=3.0, h=0.4, Df=1.0, recubrimiento=0.075)
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.45, e_y=0.15, Vx=0, Vy=0)
    v = verif_despegue(esf, base)
    # 6·0.45/2 + 6·0.15/3 = 1.35 + 0.30 = 1.65 > 1
    assert v.estado is Estado.NO_VERIFICA
