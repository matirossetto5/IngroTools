"""
Tests del Bloque B (parcial): B.1 altura útil, B.2 corte 1 dir, B.4 flexión, B.5 cuantía.

Validación (caso céntrico, q_u uniforme):
  - Mu en cara = q·b·voladizo²/2 (analítico).
  - Vu a 'd' = q·b·(voladizo − d) (analítico).
  - As por flexión contra cálculo a mano; As_min = 0.0018·Ag.
"""

import math

import pytest

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.parametros import FactoresProyecto
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.calculo.estructural import (
    altura_util,
    verif_altura_util_min,
    momento_mayorado,
    corte_una_direccion_Vu,
    dimensionar_flexion,
    verif_corte_una_direccion,
    es_traccion,
    verif_levantamiento,
    verif_anclaje_traccion_espera,
    longitud_desarrollo_traccion,
    resultante_dentro_de_base,
    verif_estabilidad_vuelco,
    _beta1,
)
from fundar.calculo.traslado import peso_propio_base, peso_relleno

HORM = Hormigon(fc=25.0)
ACERO = Acero(fy=420.0)


def _base():
    return Base(L=2.0, B=2.0, h=0.40, Df=1.0, recubrimiento=0.075)


def _col():
    return Columna(bx=0.40, by=0.40)


def test_beta1():
    assert _beta1(25.0) == 0.85
    assert math.isclose(_beta1(35.0), 0.85 - 0.05 * (35 - 28) / 7, rel_tol=1e-9)
    assert _beta1(60.0) == 0.65


def test_altura_util_capas():
    base = _base()
    d_inf = altura_util(base, db=0.016, capa_inferior=True)
    d_sup = altura_util(base, db=0.016, capa_inferior=False)
    assert math.isclose(d_inf, 0.40 - 0.075 - 0.008, rel_tol=1e-12)
    assert math.isclose(d_sup, d_inf - 0.016, rel_tol=1e-12)
    assert verif_altura_util_min(d_inf).estado is Estado.VERIFICA


def test_momento_centrico_vs_analitico():
    base, col = _base(), _col()
    Nu = 800.0
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu)
    Mu = momento_mayorado(combo, base, col, "x")
    # q = 800/4 = 200 kPa ; voladizo = (2-0.4)/2 = 0.8 ; Mu = q·B·v²/2
    q, v = Nu / base.area, (base.L - col.bx) / 2.0
    Mu_analitico = q * base.B * v**2 / 2.0
    assert math.isclose(Mu, Mu_analitico, rel_tol=2e-3)   # 128 kN·m


def test_corte_centrico_vs_analitico():
    base, col = _base(), _col()
    Nu = 800.0
    d = 0.34
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu)
    Vu = corte_una_direccion_Vu(combo, base, col, d, "x")
    q, v = Nu / base.area, (base.L - col.bx) / 2.0
    Vu_analitico = q * base.B * (v - d)     # 200·2·(0.8-0.34)=184 kN
    # Integración numérica sobre grilla: ~0.4% por discretización del borde.
    assert math.isclose(Vu, Vu_analitico, rel_tol=1e-2)


def test_flexion_dimensionado():
    base = _base()
    Mu = 128.0
    d = 0.34
    b = base.L   # franja de ancho B=2 m
    rf = dimensionar_flexion(Mu, b=base.B, d=d, base=base, horm=HORM, acero=ACERO)
    # As_req ≈ 1010 mm² ; As_min = 0.0018·2000·400 = 1440 mm² -> gobierna mínimo
    assert math.isclose(rf.As_requerida, 1010.0, rel_tol=3e-2)
    assert math.isclose(rf.As_minima, 0.0018 * 2000 * 400, rel_tol=1e-9)
    assert rf.As_adoptada == rf.As_minima
    assert rf.controlada_por_traccion
    assert rf.verificacion.estado is Estado.VERIFICA


def test_momento_columna_excentrica_voladizo_asimetrico():
    """Columna corrida hacia +x: el voladizo -x (más largo) debe gobernar,
    y coincidir con el cálculo analítico de ese lado.

    Para aislar la asimetría GEOMÉTRICA (y no la excentricidad de carga que
    el propio corrimiento de columna introduce respecto del centro de la
    base), se aplica My = -Nu*pos_x para cancelar esa excentricidad y
    obtener presión uniforme q = Nu/A en toda la planta.
    """
    base = _base()      # L=2.0
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)   # cara -x en 0.4, cara +x en 0.8
    Nu = 800.0
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu, My=-Nu * col.pos_x)
    Mu = momento_mayorado(combo, base, col, "x")
    q = Nu / base.area
    v_neg = col.cara_x_neg - (-base.L / 2.0)   # 0.4 - (-1.0) = 1.4 (voladizo largo)
    v_pos = base.L / 2.0 - col.cara_x_pos       # 1.0 - 0.8 = 0.2 (voladizo corto)
    Mu_analitico = q * base.B * max(v_neg, v_pos) ** 2 / 2.0
    assert math.isclose(Mu, Mu_analitico, rel_tol=2e-3)


def test_corte_columna_excentrica_voladizo_asimetrico():
    base = _base()
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)
    Nu = 800.0
    d = 0.34
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu, My=-Nu * col.pos_x)
    Vu = corte_una_direccion_Vu(combo, base, col, d, "x")
    q = Nu / base.area
    v_neg = col.cara_x_neg - (-base.L / 2.0)
    Vu_analitico = q * base.B * (v_neg - d)
    assert math.isclose(Vu, Vu_analitico, rel_tol=1e-2)


def test_corte_una_direccion_verifica():
    base = _base()
    Vu = 184.0
    d = 0.34
    v = verif_corte_una_direccion(Vu, bw=base.B, d=d, horm=HORM)
    # Vc = 0.17·1·5·2·0.34·1000 = 578 kN ; φVc = 433.5 kN ≥ 184
    assert math.isclose(v.capacidad, 0.75 * 0.17 * 5.0 * 2.0 * 0.34 * 1000.0, rel_tol=1e-6)
    assert v.estado is Estado.VERIFICA


# ---------------------------------------------------------------------------
# B.9 — Levantamiento (Nu ≤ 0)
# ---------------------------------------------------------------------------
def test_es_traccion():
    combo_compresion = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    combo_traccion = Combinacion("U", TipoCombinacion.ULTIMA, N=-34.36 * 9.80665)  # Ton -> kN aprox
    combo_nula = Combinacion("U", TipoCombinacion.ULTIMA, N=0.0)
    assert not es_traccion(combo_compresion)
    assert es_traccion(combo_traccion)
    assert es_traccion(combo_nula)  # N=0 tampoco tiene reacción de suelo


def test_momento_mayorado_lanza_error_en_traccion():
    """_campo_presion_mayorada (y por lo tanto momento_mayorado) no aplica a
    Nu ≤ 0: el pipeline rutea a verif_levantamiento en ese caso."""
    base, col = _base(), _col()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=-100.0)
    with pytest.raises(ValueError):
        momento_mayorado(combo, base, col, "x")


# ---------------------------------------------------------------------------
# B.0 — Estabilidad al vuelco bajo cargas mayoradas (resultante fuera de la base)
# ---------------------------------------------------------------------------
def test_resultante_dentro_de_base():
    base, col = _base(), _col()   # L=B=2.0 -> L/2=B/2=1.0
    # Céntrica: dentro.
    assert resultante_dentro_de_base(
        Combinacion("U", TipoCombinacion.ULTIMA, N=800.0), base, col)
    # e_y = Mx/N = 500/800 = 0.625 < 1.0: dentro (aunque fuera del kern).
    assert resultante_dentro_de_base(
        Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=500.0), base, col)
    # e_y = 1600/800 = 2.0 > 1.0: fuera de la base (vuelca).
    assert not resultante_dentro_de_base(
        Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=1600.0), base, col)


def test_momento_mayorado_lanza_error_si_resultante_fuera_de_base():
    """Antes, la resultante fuera de la huella hacía divergir el solver de
    despegue biaxial y devolvía presiones ~10¹⁵ kPa (Mu absurdo). Ahora se
    detecta y se levanta ValueError en lugar de propagar basura."""
    base, col = _base(), _col()
    # e_x y e_y ambos relevantes y fuera de la base -> rama biaxial.
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=400.0, Mx=1600.0, My=1600.0)
    assert not resultante_dentro_de_base(combo, base, col)
    with pytest.raises(ValueError):
        momento_mayorado(combo, base, col, "x")


def test_verif_estabilidad_vuelco_no_verifica_y_aprovechamiento_finito():
    """El chequeo de vuelco mayorado reemplaza el 144.000.000 % espurio por un
    aprovechamiento finito y físicamente interpretable (índice de posición de
    la resultante respecto del borde de la base). El peso propio estabilizante
    se computa, pero con un momento volcador grande frente a (N + W) la
    resultante igual cae fuera de la base."""
    base, col = _base(), _col()   # B/2 = 1.0
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=1600.0)
    v = verif_estabilidad_vuelco(combo, base, col, suelo, HORM)
    assert v.estado is Estado.NO_VERIFICA
    # e_y = M/(N + W) con W = peso propio de base + relleno; idx = 2|e_y|/B.
    W = peso_propio_base(base, HORM) + peso_relleno(base, col, suelo)
    idx_esperado = 2.0 * (1600.0 / (800.0 + W)) / base.B
    assert math.isclose(v.demanda, idx_esperado, rel_tol=1e-9)
    assert v.demanda > 1.0
    assert v.capacidad == 1.0
    assert math.isfinite(v.aprovechamiento)
    assert v.aprovechamiento < 100.0   # muy lejos de los millones de % previos


def test_verif_estabilidad_vuelco_verifica_dentro_de_la_base():
    base, col = _base(), _col()
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=500.0)
    v = verif_estabilidad_vuelco(combo, base, col, suelo, HORM)
    assert v.estado is Estado.VERIFICA


def test_verif_estabilidad_vuelco_peso_propio_estabiliza_axial_casi_nulo():
    """Regresión: con axial mayorado casi nulo (viento que equilibra la
    gravedad, 0.9D+1.6W) y un corte lateral, e_col = M/N → ∞ y el chequeo
    reportaba un vuelco inexistente aun con base sobredimensionada. Al incluir
    el peso propio estabilizante en la resultante vertical, la base verifica."""
    base = Base(L=5.0, B=5.0, h=0.40, Df=1.8, recubrimiento=0.075)
    col = Columna(bx=0.65, by=0.30)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0)
    # N ≈ 3 kN (casi nulo), Vx = -64 kN -> M = Vx·h grande frente a N.
    combo = Combinacion("0.9D+1.6W", TipoCombinacion.ULTIMA, N=3.0, Vx=-64.0)
    v = verif_estabilidad_vuelco(combo, base, col, suelo, HORM)
    assert v.estado is Estado.VERIFICA
    assert v.demanda < 1.0


def test_verif_levantamiento_verifica_con_peso_suficiente():
    base = _base()          # L=2, B=2, h=0.4 -> peso propio = 2*2*0.4*25 = 80 kN
    col = _col()             # 0.4x0.4
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0)
    Nu_traccion = 30.0       # kN de tracción neta (pequeña, footing debería resistir)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=-Nu_traccion)
    v = verif_levantamiento(combo, base, col, suelo, HORM, FactoresProyecto())
    peso_resistente = peso_propio_base(base, HORM) + peso_relleno(base, col, suelo)
    assert math.isclose(v.capacidad, peso_resistente / Nu_traccion, rel_tol=1e-9)
    assert v.demanda == FactoresProyecto().fs_levantamiento
    assert v.estado is Estado.VERIFICA


def test_verif_levantamiento_no_verifica_con_traccion_excesiva():
    base = _base()
    col = _col()
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0)
    Nu_traccion = 5000.0    # tracción muy superior al peso resistente
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=-Nu_traccion)
    v = verif_levantamiento(combo, base, col, suelo, HORM)
    assert v.estado is Estado.NO_VERIFICA


def test_verif_anclaje_traccion_espera():
    base = _base()   # h=0.40, recubrimiento=0.075 -> disponible = 0.325 m
    ld = longitud_desarrollo_traccion(db=0.016, horm=HORM, acero=ACERO)
    v = verif_anclaje_traccion_espera(ld, base)
    assert math.isclose(v.demanda, ld, rel_tol=1e-12)
    assert math.isclose(v.capacidad, 0.325, rel_tol=1e-12)
