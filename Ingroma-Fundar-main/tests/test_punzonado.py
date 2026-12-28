"""
Tests de B.3 — punzonado biaxial (art. 22.6 + 8.4.4, λs=1.0 por art. 13.2.6.2b).

Validación:
  - vc (Tabla 22.5.6.2) contra cálculo a mano del menor de las tres expresiones.
  - Vu y vu del caso céntrico contra cálculo analítico.
  - El momento desbalanceado aumenta vu (γv·Msc·c/Jc > 0).
"""

import math
import re

import pytest

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.calculo.contacto import CampoPresion
from fundar.calculo.estructural import (
    vc_punzonado,
    campo_presion_mayorada,
    propiedades_seccion_critica,
    secciones_criticas_punzonado,
    verif_punzonado_biaxial,
    _gamma_v,
)
from fundar.core.geometria import columna_excentrica
from fundar.core.suelo import Suelo

HORM = Hormigon(fc=25.0)
SUELO = Suelo(q_adm=200.0, peso_especifico=18.0)


def _punzonado(combo, base, col, d, tipo="interior", campo=None):
    campo = campo or campo_presion_mayorada(combo, base, col, SUELO, HORM)
    return verif_punzonado_biaxial(combo, base, col, d, d, HORM, campo, tipo)


def _base():
    return Base(L=2.0, B=2.0, h=0.40, Df=1.0, recubrimiento=0.075)


def _col():
    return Columna(bx=0.40, by=0.40)


def test_vc_punzonado_columna_cuadrada():
    # β=1, d=0.34, bo=2.96, αs=40, λs=1, √25=5
    d, bo = 0.34, 2.96
    vc = vc_punzonado(HORM, beta_col=1.0, d=d, bo=bo, alfa_s=40.0)
    va = 0.33 * 5.0
    vb = 0.17 * (1 + 2 / 1.0) * 5.0
    vc_c = 0.083 * (2 + 40.0 * d / bo) * 5.0
    assert math.isclose(vc, min(va, vb, vc_c), rel_tol=1e-9)
    assert math.isclose(vc, 0.33 * 5.0, rel_tol=1e-9)   # gobierna (a) = 1.65 MPa


def test_punzonado_centrico():
    base, col = _base(), _col()
    Nu = 800.0
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=Nu)
    v = _punzonado(combo, base, col, 0.34)
    # d=0.34; b1=0.74; bo=2.96; Ac=1.0064; q=200; Acrit=0.5476
    # Vu = 800 - 200·0.5476 = 690.48 kN ; vu = Vu/Ac/1000 = 0.6861 MPa
    Ac = 2.96 * 0.34
    Vu = 800.0 - 200.0 * 0.74 * 0.74
    vu_esperado = Vu / Ac / 1000.0
    assert math.isclose(v.demanda, vu_esperado, rel_tol=1e-9)
    # φvc = 0.75·1.65 = 1.2375 MPa
    assert math.isclose(v.capacidad, 0.75 * 0.33 * 5.0, rel_tol=1e-9)
    assert v.estado is Estado.VERIFICA


def test_momento_aumenta_vu():
    base, col = _base(), _col()
    Nu = 800.0
    sin_M = _punzonado(Combinacion("U", TipoCombinacion.ULTIMA, N=Nu), base, col, 0.34)
    con_M = _punzonado(Combinacion("U+M", TipoCombinacion.ULTIMA, N=Nu, Mx=80.0, My=60.0), base, col, 0.34)
    # La transferencia de momento debe elevar vu.
    assert con_M.demanda > sin_M.demanda


def test_gamma_v_columna_cuadrada():
    # Para columna cuadrada b1=b2 -> γf = 1/(1+2/3) = 0.6 ; γv = 0.4
    assert math.isclose(_gamma_v(0.74, 0.74), 0.4, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# Columnas de BORDE y de ESQUINA (medianera/lindero): perímetro recortado
# ---------------------------------------------------------------------------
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
    sec, = secciones_criticas_punzonado(_base2(), col, D)
    assert sec.n_lados == 4 and sec.tipo == "interior"
    pr = propiedades_seccion_critica(sec, D)
    b1, b2 = col.bx + D, col.by + D            # Fig. R8.4.4.2.3 del ACI 318, columna interior

    def Jc(a, b):
        return D * a ** 3 / 6.0 + a * D ** 3 / 6.0 + D * b * a ** 2 / 2.0
    assert math.isclose(pr.Jx, Jc(b1, b2), rel_tol=1e-12)
    assert math.isclose(pr.Jy, Jc(b2, b1), rel_tol=1e-12)
    assert math.isclose(sec.bo, 2 * (col.bx + D + col.by + D), rel_tol=1e-12)


def test_seccion_critica_borde_reproduce_las_expresiones_del_aci():
    # Columna 0.30×0.30 pegada al borde +x: 3 lados.
    col = columna_excentrica(0.30, 0.30, _base2(), {"+x"}, 0.0)
    sec, = secciones_criticas_punzonado(_base2(), col, D)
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
    sec, = secciones_criticas_punzonado(_base2(), col, D)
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


def test_columna_centrada_solo_tiene_el_perimetro_cerrado():
    """El perímetro abierto de una columna LEJOS del borde puede tener menos bo, pero encierra más
    reacción del suelo: adoptarlo daría una tensión menor que la del método clásico."""
    assert [s.n_lados for s in secciones_criticas_punzonado(_base(), _col(), 0.34)] == [4]


@pytest.mark.parametrize("lados, lados_perimetro", [({"+x"}, 3), ({"+x", "+y"}, 2)])
def test_columna_a_menos_de_d_del_borde_tambien_se_evalua_abierta(lados, lados_perimetro):
    """C 22.6.4.1: cerca de un borde el perímetro puede extenderse hasta él. A poco más de d/2 el
    cerrado todavía entra en la base y antes era el único que se miraba."""
    base, g = _base2(), D / 2.0 + 0.01
    col = columna_excentrica(0.30, 0.30, base, lados, g)
    secciones = secciones_criticas_punzonado(base, col, D)
    assert secciones[0].n_lados == 4
    abierta = min(secciones, key=lambda s: s.bo)
    assert abierta.n_lados == lados_perimetro
    brazo = 0.30 + D / 2.0 + g                       # del perímetro interior al borde
    esperado = 2.0 * brazo + (0.30 + D) if lados_perimetro == 3 else 2.0 * brazo
    assert math.isclose(abierta.bo, esperado, rel_tol=1e-9)
    # gobierna la de mayor vu/φ·vc entre todas
    N = 600.0
    centrar = {"My": -N * col.pos_x, "Mx": -N * col.pos_y}       # presión uniforme
    v = _punzonado(Combinacion("U", TipoCombinacion.ULTIMA, N=N, **centrar), base, col, D)
    pr = propiedades_seccion_critica(secciones[0], D)
    q = N / base.area
    vu_minima = (N - q * (0.30 + D) ** 2) / pr.Ac / 1000.0       # cerrado, solo corte directo
    assert v.demanda > vu_minima


def test_columna_a_menos_de_medio_d_del_borde_acorta_los_brazos_hasta_el_borde():
    g = 0.10                                         # < d/2 = 0.215
    col = columna_excentrica(0.30, 0.30, _base2(), {"+x"}, g)
    sec, = secciones_criticas_punzonado(_base2(), col, D)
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
    v = _punzonado(combo, base, col, D, "borde")
    Vu = _vu_de_detalle(v)
    Ac, c_ab, c_cd, J = _aci_borde(0.30, 0.30, D)
    # centroide de la columna a c1/2 del borde; el de la sección a c_cd: g = c_cd − c1/2
    g = c_cd - 0.30 / 2.0
    vu_cd = Vu / Ac + Vu * g * c_cd / J           # lado del borde libre (el más cargado)
    assert math.isclose(v.demanda * 1000.0, vu_cd, rel_tol=1e-4)      # Vu del detalle, redondeado
    assert "3 lados" in v.detalle


def test_columna_de_borde_ya_no_se_trata_como_interior():
    """El perímetro completo (2.92 m) subestimaba la tensión ~40 % en una medianera."""
    base = _base2()
    col = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    v = _punzonado(combo, base, col, D, "borde")
    Vu = _vu_de_detalle(v)
    vu_perimetro_completo = Vu / (2 * ((0.30 + D) * 2) * D) / 1000.0     # lo que daba antes
    assert v.demanda > 1.5 * vu_perimetro_completo


def test_ubicacion_declarada_interior_se_corrige_con_la_geometria():
    base = _base2()
    col = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    v_int = _punzonado(combo, base, col, D, "interior")
    v_bor = _punzonado(combo, base, col, D, "borde")
    assert math.isclose(v_int.demanda, v_bor.demanda, rel_tol=1e-12)
    assert math.isclose(v_int.capacidad, v_bor.capacidad, rel_tol=1e-12)   # αs = 30 en ambos
    assert "αs = 30" in " ".join(v_int.pasos) and "se usa «borde»" in " ".join(v_int.pasos)


def test_ubicacion_declarada_mas_desfavorable_que_la_geometrica_se_respeta():
    base = _base2()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=800.0)
    centrada = Columna(0.30, 0.30)
    v_i = _punzonado(combo, base, centrada, D, "interior")
    v_b = _punzonado(combo, base, centrada, D, "borde")
    assert v_b.capacidad <= v_i.capacidad                    # αs menor, nunca mayor
    assert math.isclose(v_b.demanda, v_i.demanda, rel_tol=1e-12)


def test_punzonado_borde_simetria_de_espejo():
    """Columna en el borde −x con momento espejado = columna en el borde +x."""
    base = _base2()
    colp = columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0)
    coln = columna_excentrica(0.30, 0.30, base, {"-x"}, 0.0)
    cp = Combinacion("U", TipoCombinacion.ULTIMA, N=700.0, My=60.0, Vx=15.0, Mx=25.0)
    cn = Combinacion("U", TipoCombinacion.ULTIMA, N=700.0, My=-60.0, Vx=-15.0, Mx=25.0)
    vp = _punzonado(cp, base, colp, D, "borde")
    vn = _punzonado(cn, base, coln, D, "borde")
    assert math.isclose(vp.demanda, vn.demanda, rel_tol=1e-6)


def test_punzonado_esquina_aumenta_respecto_del_borde_y_del_interior():
    """Con la MISMA reacción de suelo uniforme, solo cambia el perímetro."""
    base = _base2()
    combo = Combinacion("U", TipoCombinacion.ULTIMA, N=600.0)
    uniforme = CampoPresion(600.0 / base.area, 0.0, 0.0, base.L, base.B)
    interior = _punzonado(combo, base, Columna(0.30, 0.30), D, campo=uniforme)
    borde = _punzonado(combo, base, columna_excentrica(0.30, 0.30, base, {"+x"}, 0.0), D, "borde", uniforme)
    esquina = _punzonado(
        combo, base, columna_excentrica(0.30, 0.30, base, {"+x", "+y"}, 0.0), D, "esquina", uniforme)
    assert interior.demanda < borde.demanda < esquina.demanda
    assert esquina.capacidad <= borde.capacidad <= interior.capacidad


def test_columna_en_traccion_punzona_hacia_arriba():
    """Con la base colgando de la columna, |Vu| y |Msc| producen la misma tensión que hacia abajo."""
    base, col = _base2(), Columna(0.30, 0.30)
    sin_suelo = CampoPresion(0.0, 0.0, 0.0, base.L, base.B)
    abajo = _punzonado(Combinacion("U", TipoCombinacion.ULTIMA, N=100.0, My=20.0), base, col, D, campo=sin_suelo)
    arriba = _punzonado(Combinacion("U", TipoCombinacion.ULTIMA, N=-100.0, My=-20.0), base, col, D, campo=sin_suelo)
    assert math.isclose(abajo.demanda, arriba.demanda, rel_tol=1e-12)
