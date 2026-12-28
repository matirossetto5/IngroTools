"""
Tests de B.6 (anclaje, art. 25.4.2) y B.7 (transferencia columna-base,
art. 22.8 aplastamiento, 16.3.4.1 armadura de espera, 22.9 corte por fricción).
"""

import math

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.calculo.estructural import (
    armadura_espera,
    ld_traccion_con_pasos,
    verif_anclaje,
    verif_aplastamiento,
    armadura_espera_minima,
    verif_corte_friccion,
    verif_traccion_espera,
    _sqrt_A2_A1,
)

HORM = Hormigon(fc=25.0)
ACERO = Acero(fy=420.0)


def _base():
    return Base(L=2.0, B=2.0, h=0.40, Df=1.0, recubrimiento=0.075)


def _col():
    return Columna(bx=0.40, by=0.40)


# --- B.6 Anclaje ---------------------------------------------------------
def test_ld_traccion_db20_favorable():
    # db=20mm>16 -> C=1.7 ; fy420 ψg=1 ; ψt=1 ; √25=5
    ld, _ = ld_traccion_con_pasos(0.020, HORM, ACERO, confinamiento_favorable=True)
    ld_esperado = 420.0 * 1.0 * 1.0 * 1.0 / (1.7 * 1.0 * 5.0) * 20.0  # mm
    assert math.isclose(ld * 1000.0, ld_esperado, rel_tol=1e-9)   # ~988 mm


def test_ld_minimo_300():
    # Barra fina con f'c alto -> domina el mínimo de 300 mm.
    ld, _ = ld_traccion_con_pasos(0.006, Hormigon(fc=30.0), ACERO)
    assert math.isclose(ld, 0.300, rel_tol=1e-9)


def test_anclaje_recto_o_con_gancho():
    base, col = _base(), _col()
    # disponible = (2 − 0.4)/2 − 0.075 = 0.725 m. Ø12 entra recta (ld = 480 mm).
    recta = verif_anclaje(base, col, "x", 0.012, HORM, ACERO)
    assert math.isclose(recta.capacidad, 0.725, rel_tol=1e-9)
    assert math.isclose(recta.demanda, 420.0 / (2.1 * 5.0) * 0.012, rel_tol=1e-9)
    # Ø20 no (ld = 988 mm): la patilla que siempre se dibuja la resuelve. ldh = 0.7·0.24·fy/√f'c·db
    con_gancho = verif_anclaje(base, col, "x", 0.020, HORM, ACERO)
    assert math.isclose(con_gancho.demanda, 0.7 * 0.24 * 420.0 / 5.0 * 0.020, rel_tol=1e-9)
    assert con_gancho.estado is Estado.VERIFICA
    assert any("gancho" in p for p in con_gancho.pasos)


def test_anclaje_columna_excentrica_gobierna_lado_corto():
    base = _base()
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)   # lado +x: 0.2 m ; lado -x: 1.2 m
    v = verif_anclaje(base, col, "x", 0.012, HORM, ACERO)
    disp_pos = base.L / 2.0 - col.cara_x_pos - base.recubrimiento   # 1.0-0.8-0.075 = 0.125
    assert math.isclose(v.capacidad, disp_pos, rel_tol=1e-9)
    assert v.estado is Estado.NO_VERIFICA        # ni con gancho (ldh ≥ 150 mm)
    # φMn del hormigón simple: 0.6·0.42·√25·2.0·0.35²/6 = 51.45 kN·m. Si en esa cara el momento es
    # menor, la barra no trabaja ahí y se ancla la tracción de la cara opuesta (+0.40 m de columna).
    chico = verif_anclaje(base, col, "x", 0.012, HORM, ACERO, Mu_caras=(300.0, 51.0))
    assert math.isclose(chico.capacidad, disp_pos + 0.40, rel_tol=1e-9)
    assert chico.estado is Estado.VERIFICA
    grande = verif_anclaje(base, col, "x", 0.012, HORM, ACERO, Mu_caras=(300.0, 52.0))
    assert math.isclose(grande.capacidad, disp_pos, rel_tol=1e-9)


# --- B.7 Aplastamiento ---------------------------------------------------
def test_sqrt_a2a1_cap_2():
    base, col = _base(), _col()
    # k_pendiente = 1 + 4·0.4/0.4 = 5 ; k_contorno = min(2/0.4,2/0.4)=5 ; min(5,5)=5 -> cap 2
    assert _sqrt_A2_A1(col, base) == 2.0


def test_aplastamiento_verifica():
    base, col = _base(), _col()
    Nu = 1200.0
    v = verif_aplastamiento(Nu, col, base, HORM)
    # A1=0.16 m²=160000 mm² ; Bn_col=0.85·25·160000/1000=3400 kN
    # Bn_base=2·3400=6800 -> gobierna columna ; φBn=0.65·3400=2210 kN
    assert math.isclose(v.capacidad, 0.65 * 0.85 * 25.0 * 160000.0 / 1000.0, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


def test_sqrt_a2a1_columna_excentrica():
    """Columna corrida hacia +x: el crecimiento de A2 queda limitado por el
    lado corto (+x), reduciendo k_contorno respecto del caso centrado."""
    base = _base()
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)
    # crecimiento_x = min(1.0-0.8, 0.4-(-1.0)) = min(0.2, 1.4) = 0.2
    # k_contorno_x = (0.4+2*0.2)/0.4 = 2.0 ; k_contorno_y = 2/0.4 = 5 (sin cambios)
    # k_pendiente = 1+4*0.4/0.4 = 5 ; k = min(5, min(2.0,5)) = 2.0 -> cap a 2 igual
    assert math.isclose(_sqrt_A2_A1(col, base), 2.0, rel_tol=1e-9)

    # Con menor recorrido de aplastamiento (columna más grande) se ve la
    # reducción real (sin el tope de 2.0).
    col2 = Columna(bx=1.0, by=1.0, pos_x=0.4)   # cara +x en 0.9 ; borde en 1.0
    base2 = Base(L=2.0, B=2.0, h=0.10, Df=1.0, recubrimiento=0.075)
    # crecimiento_x = min(1.0-0.9, 0.9-(-1.0)) = min(0.1, 1.9) = 0.1
    # k_contorno_x = (1.0+0.2)/1.0 = 1.2 ; k_contorno_y = 2.0/1.0 = 2.0
    # k_pendiente = 1+4*0.1/1.0 = 1.4 ; k = min(1.4, 1.2) = 1.2
    assert math.isclose(_sqrt_A2_A1(col2, base2), 1.2, rel_tol=1e-9)


def test_armadura_espera_minima():
    col = _col()
    # 0.005·0.16 m² = 0.0008 m² = 800 mm²
    assert math.isclose(armadura_espera_minima(col), 800.0, rel_tol=1e-9)


# --- B.7 Corte por fricción ----------------------------------------------
def _ultima(**k):
    return Combinacion("U", TipoCombinacion.ULTIMA, **k)


def test_corte_friccion_solo_armadura():
    # As=800 mm², μ=0.6, sin compresión permanente: Vn=0.6·800·420/1000=201.6 kN
    v = verif_corte_friccion(_ultima(N=300.0, Vx=60.0, Vy=80.0, N_permanente=0.0), 800.0, _col(), HORM, ACERO)
    assert math.isclose(v.demanda, 100.0, rel_tol=1e-12)            # √(60² + 80²)
    assert math.isclose(v.capacidad, 0.75 * 0.6 * 800.0 * 0.42, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


def test_corte_friccion_cuenta_solo_la_compresion_permanente():
    """Art. 22.9.4.5: solo la compresión permanente (0.9·N_D), no la de la sobrecarga."""
    v = verif_corte_friccion(_ultima(N=700.0, Vx=100.0, N_permanente=300.0), 800.0, _col(), HORM, ACERO)
    assert math.isclose(v.capacidad, 0.75 * 0.6 * (800.0 * 0.42 + 0.9 * 300.0), rel_tol=1e-9)


def test_corte_friccion_en_traccion_descuenta_la_espera_que_ya_trabaja():
    """Art. 22.9.4.6: la tracción neta consume espera; la fricción solo cuenta con el resto."""
    sin = verif_corte_friccion(_ultima(N=0.0, Vx=50.0), 800.0, _col(), HORM, ACERO)
    con = verif_corte_friccion(_ultima(N=-100.0, Vx=50.0), 800.0, _col(), HORM, ACERO)
    As_t = 100.0 / (0.9 * 0.42)
    assert math.isclose(con.capacidad, sin.capacidad * (800.0 - As_t) / 800.0, rel_tol=1e-9)


def test_espera_en_traccion():
    v = verif_traccion_espera(_ultima(N=-250.0), 800.0, _col(), ACERO)
    assert math.isclose(v.capacidad, 0.9 * 800.0 * 0.42, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA
    assert verif_traccion_espera(_ultima(N=-350.0), 800.0, _col(), ACERO).estado is Estado.NO_VERIFICA


def test_armadura_espera_crece_con_la_traccion_y_el_corte():
    col = _col()
    assert armadura_espera([_ultima(N=500.0)], col, ACERO) == armadura_espera_minima(col)
    As = armadura_espera([_ultima(N=-350.0, Vx=60.0)], col, ACERO)
    esperado = 350e3 / (0.9 * 420.0) + 60e3 / (0.75 * 0.6 * 420.0)
    assert math.isclose(As, esperado, rel_tol=1e-9)
