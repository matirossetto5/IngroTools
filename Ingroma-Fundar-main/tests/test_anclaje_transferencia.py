"""
Tests de B.6 (anclaje, art. 25.4.2) y B.7 (transferencia columna-base,
art. 22.8 aplastamiento, 16.3.4.1 armadura de espera, 22.9 corte por fricción).
"""

import math

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.resultado import Estado
from fundar.calculo.estructural import (
    longitud_desarrollo_traccion,
    verif_anclaje,
    verif_aplastamiento,
    armadura_espera_minima,
    verif_corte_friccion,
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
    ld = longitud_desarrollo_traccion(0.020, HORM, ACERO, confinamiento_favorable=True)
    ld_esperado = 420.0 * 1.0 * 1.0 * 1.0 / (1.7 * 1.0 * 5.0) * 20.0  # mm
    assert math.isclose(ld * 1000.0, ld_esperado, rel_tol=1e-9)   # ~988 mm


def test_ld_minimo_300():
    # Barra fina con f'c alto -> domina el mínimo de 300 mm.
    ld = longitud_desarrollo_traccion(0.006, Hormigon(fc=30.0), ACERO)
    assert math.isclose(ld, 0.300, rel_tol=1e-9)


def test_anclaje_verifica():
    base, col = _base(), _col()
    # disponible = (2-0.4)/2 - 0.075 = 0.725 m ; ld(db20) ~0.988 -> NO verifica
    ld = longitud_desarrollo_traccion(0.020, HORM, ACERO)
    v = verif_anclaje(ld, base, col, "x")
    assert math.isclose(v.capacidad, (2.0 - 0.4) / 2 - 0.075, rel_tol=1e-9)
    assert v.estado is Estado.NO_VERIFICA   # requiere ganchos
    # Con barra más chica (db12, favorable) sí entra recta.
    ld2 = longitud_desarrollo_traccion(0.012, HORM, ACERO)
    assert verif_anclaje(ld2, base, col, "x").estado is Estado.VERIFICA


def test_anclaje_columna_excentrica_gobierna_lado_corto():
    base = _base()
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)   # lado +x: 0.2 m ; lado -x: 1.2 m
    ld = longitud_desarrollo_traccion(0.012, HORM, ACERO)
    v = verif_anclaje(ld, base, col, "x")
    disp_pos = base.L / 2.0 - col.cara_x_pos - base.recubrimiento   # 1.0-0.8-0.075
    disp_neg = col.cara_x_neg - (-base.L / 2.0) - base.recubrimiento
    assert math.isclose(v.capacidad, min(disp_pos, disp_neg), rel_tol=1e-9)
    assert math.isclose(v.capacidad, disp_pos, rel_tol=1e-9)   # el lado corto gobierna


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
def test_corte_friccion():
    col = _col()
    # As=800 mm², μ=0.6, Nu=0 (sin compresión) : Vn=0.6·800·420/1000=201.6 kN
    v = verif_corte_friccion(
        Vu_h=100.0, As_dowel=800.0, Nu=0.0, columna=col, horm=HORM,
        acero=ACERO, superficie="no_rugoso", compresion_permanente=False,
    )
    Vn = 0.6 * 800.0 * 420.0 / 1000.0
    assert math.isclose(v.capacidad, 0.75 * Vn, rel_tol=1e-6)
    assert v.estado is Estado.VERIFICA


def test_corte_friccion_con_compresion():
    col = _col()
    # Con compresión permanente Nu se suma: Vn=0.6·(800·420/1000 + 300)
    v = verif_corte_friccion(
        Vu_h=100.0, As_dowel=800.0, Nu=300.0, columna=col, horm=HORM,
        acero=ACERO, superficie="no_rugoso", compresion_permanente=True,
    )
    Vn = 0.6 * (800.0 * 420.0 / 1000.0 + 300.0)
    assert math.isclose(v.capacidad, 0.75 * Vn, rel_tol=1e-6)
