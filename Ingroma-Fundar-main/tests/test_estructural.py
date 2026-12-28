"""
Tests del Bloque B (parcial): B.1 altura útil, B.2 corte 1 dir, B.4 flexión, B.5 cuantía.

Validación (caso céntrico, q_u uniforme):
  - Mu en cara = q·b·voladizo²/2 (analítico).
  - Vu a 'd' = q·b·(voladizo − d) (analítico).
  - As por flexión contra cálculo a mano; As_min = 0.0018·Ag.
"""

import math

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.parametros import FactoresProyecto
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.calculo.estructural import (
    altura_util,
    verif_altura_util_min,
    campo_presion_mayorada,
    momentos_en_fundacion,
    momentos_mayorados,
    peso_base_mayorado,
    corte_una_direccion_Vu,
    dimensionar_flexion,
    verif_corte_una_direccion,
    es_traccion,
    verif_levantamiento,
    verif_anclaje_traccion_espera,
    ldh_traccion_con_pasos,
    verif_estabilidad_vuelco,
    _beta1,
)
from fundar.calculo.traslado import peso_propio_base, peso_relleno

HORM = Hormigon(fc=25.0)
ACERO = Acero(fy=420.0)
SUELO = Suelo(q_adm=200.0, peso_especifico=18.0)


def _vuelco(combo, base, col):
    return verif_estabilidad_vuelco(
        combo.N, *momentos_en_fundacion(combo, base, col),
        peso_base_mayorado(combo, base, col, SUELO, HORM), combo.factor_D, base)


def _momento(combo, base, col, direccion):
    campo = campo_presion_mayorada(combo, base, col, SUELO, HORM)
    return momentos_mayorados(campo, base, col, direccion)[0]


def _corte(combo, base, col, d, direccion):
    return corte_una_direccion_Vu(campo_presion_mayorada(combo, base, col, SUELO, HORM), base, col, d, direccion)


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
    Mu = _momento(combo, base, col, "x")
    # q = 800/4 = 200 kPa ; voladizo = (2-0.4)/2 = 0.8 ; Mu = q·B·v²/2
    q, v = Nu / base.area, (base.L - col.bx) / 2.0
    Mu_analitico = q * base.B * v**2 / 2.0
    assert math.isclose(Mu, Mu_analitico, rel_tol=1e-12)   # 128 kN·m


def test_corte_centrico_vs_analitico():
    base, col = _base(), _col()
    Nu = 800.0
    d = 0.34
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu)
    Vu = _corte(combo, base, col, d, "x")
    q, v = Nu / base.area, (base.L - col.bx) / 2.0
    Vu_analitico = q * base.B * (v - d)     # 200·2·(0.8-0.34)=184 kN
    assert math.isclose(Vu, Vu_analitico, rel_tol=1e-12)


def test_flexion_dimensionado():
    base = _base()
    Mu = 128.0
    d = 0.34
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
    Mu = _momento(combo, base, col, "x")
    q = Nu / base.area
    v_neg = col.cara_x_neg - (-base.L / 2.0)   # 0.4 - (-1.0) = 1.4 (voladizo largo)
    v_pos = base.L / 2.0 - col.cara_x_pos       # 1.0 - 0.8 = 0.2 (voladizo corto)
    Mu_analitico = q * base.B * max(v_neg, v_pos) ** 2 / 2.0
    assert math.isclose(Mu, Mu_analitico, rel_tol=1e-12)


def test_corte_columna_excentrica_voladizo_asimetrico():
    base = _base()
    col = Columna(bx=0.40, by=0.40, pos_x=0.6)
    Nu = 800.0
    d = 0.34
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu, My=-Nu * col.pos_x)
    Vu = _corte(combo, base, col, d, "x")
    q = Nu / base.area
    v_neg = col.cara_x_neg - (-base.L / 2.0)
    Vu_analitico = q * base.B * (v_neg - d)
    assert math.isclose(Vu, Vu_analitico, rel_tol=1e-12)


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


def test_sin_contacto_no_hay_campo_de_presiones():
    """La base se levanta (N + γD·W ≤ 0) o la resultante cae fuera de la planta."""
    base, col = _base(), _col()
    W = peso_propio_base(base, HORM) + peso_relleno(base, col, SUELO)
    levanta = Combinacion("U", TipoCombinacion.ULTIMA, N=-0.95 * W)      # más que 0.9·W
    vuelca = Combinacion("U", TipoCombinacion.ULTIMA, N=400.0, Mx=1600.0, My=1600.0)
    assert campo_presion_mayorada(levanta, base, col, SUELO, HORM) is None
    assert campo_presion_mayorada(vuelca, base, col, SUELO, HORM) is None


def test_tension_que_no_vence_al_peso_conserva_contacto():
    """Con 0 > N > −γD·W la base sigue apoyada: el peso que cuelga de la columna flexiona hacia
    arriba, con la misma carga neta N/A."""
    base, col = _base(), _col()
    campo = campo_presion_mayorada(Combinacion("U", TipoCombinacion.ULTIMA, N=-40.0), base, col, SUELO, HORM)
    Mu_inf, Mu_sup = momentos_mayorados(campo, base, col, "x")
    assert Mu_inf == 0.0
    assert math.isclose(Mu_sup, 40.0 / base.area * base.B * 0.8 ** 2 / 2.0, rel_tol=1e-9)


def test_despegue_parcial_se_resuelve_con_el_peso_propio():
    """Cuña de presiones de cálculo a mano: N_total = N + 0.9·W, largo en contacto 3·(L/2 − e)."""
    base, col = _base(), _col()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=300.0, My=180.0)
    W = 0.9 * (peso_propio_base(base, HORM) + peso_relleno(base, col, SUELO))
    e = 180.0 / (300.0 + W)
    assert e > base.L / 6.0
    largo = 3.0 * (base.L / 2.0 - e)
    sigma = 2.0 * (300.0 + W) / (base.B * largo)
    campo = campo_presion_mayorada(combo, base, col, SUELO, HORM)
    assert campo.hay_despegue
    assert math.isclose(campo.area_contacto, base.B * largo, rel_tol=1e-9)
    assert math.isclose(campo.sigma_max, sigma, rel_tol=1e-9)
    # voladizo +x (0.8 m, todo en contacto): trapecio de presiones menos el peso propio
    v, w = 0.8, W / base.area
    s0 = sigma * (largo - v) / largo
    Mu = base.B * ((s0 - w) * v ** 2 / 2.0 + (sigma - s0) * v ** 2 / 3.0)
    Mu_inf, Mu_sup = momentos_mayorados(campo, base, col, "x")
    assert math.isclose(Mu_inf, Mu, rel_tol=1e-9)
    assert Mu_sup > 0.0                       # del otro lado la base queda colgando


# ---------------------------------------------------------------------------
# B.0 — Estabilidad al vuelco bajo cargas mayoradas (resultante fuera de la base)
# ---------------------------------------------------------------------------
def test_verif_estabilidad_vuelco_no_verifica_y_aprovechamiento_finito():
    """El chequeo de vuelco mayorado reemplaza el 144.000.000 % espurio por un
    aprovechamiento finito y físicamente interpretable (índice de posición de
    la resultante respecto del borde de la base). El peso propio estabilizante
    se computa, pero con un momento volcador grande frente a (N + W) la
    resultante igual cae fuera de la base."""
    base, col = _base(), _col()   # B/2 = 1.0
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=1600.0)
    v = _vuelco(combo, base, col)
    assert v.estado is Estado.NO_VERIFICA
    # e_y = M/(N + W) con W = 0.9·(peso propio de base + relleno); idx = 2|e_y|/B.
    W = 0.9 * (peso_propio_base(base, HORM) + peso_relleno(base, col, SUELO))
    idx_esperado = 2.0 * (1600.0 / (800.0 + W)) / base.B
    assert math.isclose(v.demanda, idx_esperado, rel_tol=1e-9)
    assert v.demanda > 1.0
    assert v.capacidad == 1.0
    assert math.isfinite(v.aprovechamiento)
    assert v.aprovechamiento < 100.0   # muy lejos de los millones de % previos


def test_verif_estabilidad_vuelco_verifica_dentro_de_la_base():
    base, col = _base(), _col()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0, Mx=500.0)
    v = _vuelco(combo, base, col)
    assert v.estado is Estado.VERIFICA


def test_verif_estabilidad_vuelco_peso_propio_estabiliza_axial_casi_nulo():
    """Regresión: con axial mayorado casi nulo (viento que equilibra la
    gravedad, 0.9D+1.6W) y un corte lateral, e_col = M/N → ∞ y el chequeo
    reportaba un vuelco inexistente aun con base sobredimensionada. Al incluir
    el peso propio estabilizante en la resultante vertical, la base verifica."""
    base = Base(L=5.0, B=5.0, h=0.40, Df=1.8, recubrimiento=0.075)
    col = Columna(bx=0.65, by=0.30)
    # N ≈ 3 kN (casi nulo), Vx = -64 kN -> M = Vx·h grande frente a N.
    combo = Combinacion("0.9D+1.6W", TipoCombinacion.ULTIMA, N=3.0, Vx=-64.0)
    v = _vuelco(combo, base, col)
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
    # Disponible: h − recubrimiento − las dos capas de la malla inferior.
    v = verif_anclaje_traccion_espera(_base(), _col(), 0.016, 0.016, HORM, ACERO)
    assert math.isclose(v.capacidad, 0.40 - 0.075 - 0.032, rel_tol=1e-12)
    assert v.estado is Estado.NO_VERIFICA              # recta no entra; con gancho, sí
    con_gancho = verif_anclaje_traccion_espera(_base(), _col(), 0.016, 0.016, HORM, ACERO, con_gancho=True)
    assert con_gancho.estado is Estado.VERIFICA


def test_ldh_del_gancho_estandar():
    """Art. 25.4.3.1: (0.24·fy·ψe·ψs·ψcc·ψr/(λ·√f'c))·db. Para Ø16, fy 420 y H-25 da 322 mm, o 226 mm
    con recubrimiento lateral ≥ 65 mm y ≥ 50 mm en la prolongación (ψcc = 0.7)."""
    sin_factor, _ = ldh_traccion_con_pasos(0.016, HORM, ACERO, 0.040, 0.040)
    con_factor, _ = ldh_traccion_con_pasos(0.016, HORM, ACERO, 0.075, 0.075)
    assert math.isclose(sin_factor, 0.24 * 420.0 / 5.0 * 0.016, rel_tol=1e-9)
    assert math.isclose(con_factor, 0.7 * sin_factor, rel_tol=1e-9)


def test_flexion_justa_verifica():
    """As adoptada = As requerida da φMn = Mu salvo el redondeo: no puede informar NO VERIFICA."""
    base = _base()
    for k in range(60):
        Mu = 200.0 + 0.7 * k
        rf = dimensionar_flexion(Mu, b=base.B, d=0.34, base=base, horm=HORM, acero=ACERO)
        assert rf.As_adoptada == rf.As_requerida
        assert rf.verificacion.estado is Estado.VERIFICA


def test_flexion_mas_alla_del_control_por_traccion_no_verifica():
    """El límite es φMn con εt = εty + 0.003 (no la rotura por aplastamiento)."""
    base, d = _base(), 0.34
    c = d * 0.003 / (0.003 + 420.0 / 200e3 + 0.003)
    a = 0.85 * c
    phiMn = 0.9 * 0.85 * 25e3 * base.B * a * (d - a / 2.0)
    assert dimensionar_flexion(0.999 * phiMn, base.B, d, base, HORM, ACERO).verificacion.estado is Estado.VERIFICA
    assert dimensionar_flexion(1.001 * phiMn, base.B, d, base, HORM, ACERO).verificacion.estado is Estado.NO_VERIFICA
