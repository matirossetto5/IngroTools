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


# ---------------------------------------------------------------------------
# Columnas de BORDE y de ESQUINA (medianera/lindero): perímetro recortado
# ---------------------------------------------------------------------------
import re

from fundar.core.geometria import columna_excentrica
from fundar.calculo.estructural import (
    seccion_critica_punzonado,
    propiedades_seccion_critica,
)

D = 0.43


def _aci_borde(c1, c2, d):
    """Fig. R8.4.4.2.3 del ACI 318 (columna de borde, momento perpendicular al
    borde): c1 = lado de la columna perpendicular al borde, c2 = paralelo."""
    b1, b2 = c1 + d / 2.0, c2 + d
    c_ab = b1 ** 2 / (2 * b1 + b2)
    Ac = d * (2 * c1 + c2 + 2 * d)
    J = 2 * (b1 * d ** 3 / 12 + d * b1 ** 3 / 12 + b1 * d * (b1 / 2 - c_ab) ** 2) + b2 * d * c_ab ** 2
    return Ac, c_ab, b1 - c_ab, J


def _aci_esquina(c1, c2, d):
    b1, b2 = c1 + d / 2.0, c2 + d / 2.0
    c_ab = b1 ** 2 / (2 * (b1 + b2))
    Ac = d * (c1 + c2 + d)
    J = (b1 * d ** 3 / 12 + d * b1 ** 3 / 12 + b1 * d * (b1 / 2 - c_ab) ** 2) + b2 * d * c_ab ** 2
    return Ac, c_ab, b1 - c_ab, J


def _base2():
    return Base(L=2.0, B=2.0, h=0.50, Df=1.0, recubrimiento=0.05)


def test_seccion_critica_interior_tiene_4_lados_y_reproduce_jc_del_aci():
    col = Columna(bx=0.35, by=0.30)
    sec = seccion_critica_punzonado(_base2(), col, D)
    assert sec.n_lados == 4 and sec.tipo == "interior"
    pr = propiedades_seccion_critica(sec, D)
    Jc_x, _cx, _g = _jc_y_gamma(col.bx, col.by, D)
    Jc_y, _cy, _g = _jc_y_gamma(col.by, col.bx, D)
    assert math.isclose(pr.Jx, Jc_x, rel_tol=1e-12)
    assert math.isclose(pr.Jy, Jc_y, rel_tol=1e-12)
    assert math.isclose(sec.bo, 2 * (col.bx + D + col.by + D), rel_tol=1e-12)


def test_seccion_critica_borde_reproduce_las_expresiones_del_aci():
    # Columna 0.30×0.30 pegada al borde +x: 3 lados.
    col = columna_excentrica(0.30, 0.30, _base2(), {"+x"}, 0.0)
    sec = seccion_critica_punzonado(_base2(), col, D)
    assert sec.n_lados == 3 and sec.tipo == "borde"
    pr = propiedades_seccion_critica(sec, D)
    Ac, c_ab, c_cd, J = _aci_borde(0.30, 0.30, D)
    assert math.isclose(sec.bo, Ac / D, rel_tol=1e-12)           # 1.76 m
    assert math.isclose(pr.Ac, Ac, rel_tol=1e-12)
    assert math.isclose(pr.Jx, J, rel_tol=1e-12)
    # el centroide queda a c_cd del borde libre
    assert math.isclose(1.0 - pr.xc, c_cd, rel_tol=1e-12)
    assert math.isclose(sec.xa, col.cara_x_neg - D / 2.0, rel_tol=1e-12)


def test_seccion_critica_esquina_reproduce_las_expresiones_del_aci():
    col = columna_excentrica(0.30, 0.40, _base2(), {"+x", "+y"}, 0.0)
    sec = seccion_critica_punzonado(_base2(), col, D)
    assert sec.n_lados == 2 and sec.tipo == "esquina"
    pr = propiedades_seccion_critica(sec, D)
    Ac, _c_ab, c_cd, J = _aci_esquina(0.30, 0.40, D)    # c1 ⟂ al borde x, c2 ⟂ al borde y
    assert math.isclose(pr.Ac, Ac, rel_tol=1e-12)
    assert math.isclose(pr.Jx, J, rel_tol=1e-12)
    assert math.isclose(1.0 - pr.xc, c_cd, rel_tol=1e-12)
    # y la otra dirección con los lados intercambiados
    Ac2, _c, c_cd2, J2 = _aci_esquina(0.40, 0.30, D)
    assert math.isclose(pr.Jy, J2, rel_tol=1e-12)
    assert math.isclose(1.0 - pr.yc, c_cd2, rel_tol=1e-12)


def test_columna_a_mas_de_medio_d_del_borde_sigue_siendo_interior():
    col = columna_excentrica(0.30, 0.30, _base2(), {"+x"}, D / 2.0 + 0.01)
    assert seccion_critica_punzonado(_base2(), col, D).n_lados == 4


def test_columna_a_menos_de_medio_d_del_borde_acorta_los_brazos_hasta_el_borde():
    g = 0.10                                         # < d/2 = 0.215
    col = columna_excentrica(0.30, 0.30, _base2(), {"+x"}, g)
    sec = seccion_critica_punzonado(_base2(), col, D)
    assert sec.n_lados == 3
    # brazos: de x = cara_neg − d/2 hasta el borde (+1.0)
    assert math.isclose(sec.xb, 1.0, rel_tol=1e-12)
    assert math.isclose(sec.bo, 2 * (1.0 - sec.xa) + (0.30 + D), rel_tol=1e-9)


def _vu_de_detalle(v):
    return float(re.search(r"Vu=([-\d.]+) kN", v.detalle).group(1))


def test_punzonado_columna_de_borde_axial_puro_contra_expresiones_del_aci():
    base = _base2()
    col = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    v = verif_punzonado_biaxial(combo, base, col, D, D, HORM, tipo_columna="borde")
    Vu = _vu_de_detalle(v)
    Ac, c_ab, c_cd, J = _aci_borde(0.30, 0.30, D)
    # centroide de la columna a c1/2 del borde; el de la sección a c_cd: g = c_cd − c1/2
    g = c_cd - 0.30 / 2.0
    vu_cd = Vu / Ac + Vu * g * c_cd / J           # lado del borde libre (el más cargado)
    assert math.isclose(v.demanda * 1000.0, vu_cd, rel_tol=2e-3)
    assert "3 lados" in v.detalle


def test_columna_de_borde_ya_no_se_trata_como_interior():
    """El perímetro completo (2.92 m) subestimaba la tensión ~40 % en una medianera."""
    base = _base2()
    col = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    v = verif_punzonado_biaxial(combo, base, col, D, D, HORM, tipo_columna="borde")
    Vu = _vu_de_detalle(v)
    vu_perimetro_completo = Vu / (2 * ((0.30 + D) * 2) * D) / 1000.0     # lo que daba antes
    assert v.demanda > 1.5 * vu_perimetro_completo


def test_ubicacion_declarada_interior_se_corrige_con_la_geometria():
    base = _base2()
    col = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    v_int = verif_punzonado_biaxial(combo, base, col, D, D, HORM, tipo_columna="interior")
    v_bor = verif_punzonado_biaxial(combo, base, col, D, D, HORM, tipo_columna="borde")
    assert math.isclose(v_int.demanda, v_bor.demanda, rel_tol=1e-12)
    assert math.isclose(v_int.capacidad, v_bor.capacidad, rel_tol=1e-12)   # αs = 30 en ambos
    assert "αs = 30" in " ".join(v_int.pasos) and "se usa la más desfavorable" in " ".join(v_int.pasos)


def test_ubicacion_declarada_mas_desfavorable_que_la_geometrica_se_respeta():
    base = _base2()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    centrada = Columna(0.30, 0.30)
    v_i = verif_punzonado_biaxial(combo, base, centrada, D, D, HORM, tipo_columna="interior")
    v_b = verif_punzonado_biaxial(combo, base, centrada, D, D, HORM, tipo_columna="borde")
    assert v_b.capacidad <= v_i.capacidad                    # αs menor, nunca mayor
    assert math.isclose(v_b.demanda, v_i.demanda, rel_tol=1e-12)


def test_punzonado_borde_simetria_de_espejo():
    """Columna en el borde −x con momento espejado = columna en el borde +x."""
    base = _base2()
    colp = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    coln = columna_excentrica(0.30, 0.30, base, {"-x"}, 0.0)
    cp = Combinacion("U", TipoCombinacion.ULTIMA, N=700.0, My=60.0, Vx=15.0, Mx=25.0)
    cn = Combinacion("U", TipoCombinacion.ULTIMA, N=700.0, My=-60.0, Vx=-15.0, Mx=25.0)
    vp = verif_punzonado_biaxial(cp, base, colp, D, D, HORM, tipo_columna="borde")
    vn = verif_punzonado_biaxial(cn, base, coln, D, D, HORM, tipo_columna="borde")
    assert math.isclose(vp.demanda, vn.demanda, rel_tol=1e-6)


def test_punzonado_esquina_aumenta_respecto_del_borde_y_del_interior():
    """Con la MISMA reacción de suelo uniforme (campo= dado), solo cambia el perímetro."""
    import numpy as np

    base = _base2()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=600.0)

    def uniforme(x, y):
        return np.full_like(x, 600.0 / base.area, dtype=float)

    interior = verif_punzonado_biaxial(
        combo, base, Columna(0.30, 0.30), D, D, HORM, campo=uniforme)
    borde = verif_punzonado_biaxial(
        combo, base, columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0), D, D, HORM, "borde",
        campo=uniforme)
    esquina = verif_punzonado_biaxial(
        combo, base, columna_excentrica(0.30, 0.30, base, {"+x", "+y"}, 0.0), D, D, HORM,
        "esquina", campo=uniforme)
    assert interior.demanda < borde.demanda < esquina.demanda
    assert esquina.capacidad <= borde.capacidad <= interior.capacidad
