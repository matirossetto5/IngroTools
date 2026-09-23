"""
Validación de Bloque 2 (primera entrega) — anchos efectivos B.2.1/B.3.1/B.2.3.

Estrategia (no hay ejemplos oficiales CIRSOC disponibles, ver memoria del
proyecto): verificaciones de consistencia física (límites, monotonía) más
un cruce contra un valor de referencia AMPLIAMENTE conocido de la
bibliografía AISI/Schafer: el coeficiente de abolladura de un alma en
FLEXIÓN PURA (ψ=1, borde comprimido = borde traccionado en magnitud) vale
k=24 — es el valor "de manual" que aparece en cualquier texto de
conformados en frío, y sale directo de la fórmula B.2.3-2 con ψ=1.
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.ancho_efectivo import (
    ancho_efectivo_b21, ancho_efectivo_b31, anchos_efectivos_alma_b23,
    tension_critica_abolladura,
)

E = 20000.0   # kN/cm² (acero, ver dominio.py)
MU = 0.30


def test_totalmente_efectivo_cuando_lambda_bajo():
    # b/t chico -> Fcr alto -> λ bajo -> be = b (sin reducción).
    r = ancho_efectivo_b21(b=5.0, t=0.5, f=25.0, k=4.0, E=E, mu=MU)
    assert r.lam < 0.673
    assert r.rho == 1.0
    assert math.isclose(r.be, r.b)


def test_reduccion_cuando_lambda_alto():
    # b/t grande -> Fcr bajo -> λ alto -> be < b.
    r = ancho_efectivo_b21(b=30.0, t=0.15, f=25.0, k=4.0, E=E, mu=MU)
    assert r.lam > 0.673
    assert 0.0 < r.rho < 1.0
    assert r.be < r.b


def test_continuidad_en_el_limite_lambda_0673():
    # En λ=0,673 la fórmula post-pandeo debe empalmar con be=b (sin salto).
    # Se busca (b,t) tal que λ dé casi exactamente 0,673.
    fcr_objetivo = 25.0 / (0.673 ** 2)
    # Fcr = k pi^2 E / (12 (1-mu^2) (b/t)^2)  -> despejar b/t
    bt = math.sqrt(4.0 * math.pi ** 2 * E / (12.0 * (1 - MU ** 2) * fcr_objetivo))
    t = 0.2
    b = bt * t
    r = ancho_efectivo_b21(b=b, t=t, f=25.0, k=4.0, E=E, mu=MU)
    assert math.isclose(r.lam, 0.673, rel_tol=1e-3)
    assert math.isclose(r.be, r.b, rel_tol=1e-3)


def test_rho_nunca_supera_1():
    for bt in [10, 50, 100, 200]:
        r = ancho_efectivo_b21(b=bt * 0.2, t=0.2, f=25.0, k=4.0, E=E, mu=MU)
        assert r.rho <= 1.0


def test_b31_es_b21_con_k_043():
    r31 = ancho_efectivo_b31(b=10.0, t=0.2, f=25.0, E=E, mu=MU)
    r21 = ancho_efectivo_b21(b=10.0, t=0.2, f=25.0, k=0.43, E=E, mu=MU)
    assert r31.be == r21.be
    assert r31.k == 0.43


def test_espesor_cero_lanza_error():
    try:
        tension_critica_abolladura(b=10.0, t=0.0, k=4.0, E=E, mu=MU)
        assert False, "debería haber lanzado ValueError"
    except ValueError:
        pass


def test_fcr_no_positivo_lanza_error():
    # k=0 -> Fcr=0 -> lam=sqrt(f/fcr) indefinido, debe lanzar antes de dividir.
    try:
        ancho_efectivo_b21(b=10.0, t=0.2, f=25.0, k=0.0, E=E, mu=MU)
        assert False, "debería haber lanzado ValueError"
    except ValueError:
        pass


def test_b31_mas_conservador_que_b21_alma():
    # Un elemento NO rigidizado (k=0,43) reduce antes (o igual) que uno
    # rigidizado (k=4) para la misma geometría y tensión: be31 <= be21.
    r21 = ancho_efectivo_b21(b=10.0, t=0.2, f=25.0, k=4.0, E=E, mu=MU)
    r31 = ancho_efectivo_b31(b=10.0, t=0.2, f=25.0, E=E, mu=MU)
    assert r31.be <= r21.be


def test_fcr_proporcional_a_k():
    fcr1 = tension_critica_abolladura(b=10.0, t=0.2, k=4.0, E=E, mu=MU)
    fcr2 = tension_critica_abolladura(b=10.0, t=0.2, k=0.43, E=E, mu=MU)
    assert math.isclose(fcr1 / fcr2, 4.0 / 0.43, rel_tol=1e-9)


# --- B.2.3: alma con tensión linealmente variable ---------------------------
def test_k_igual_24_en_flexion_pura_simetrica():
    # ψ=1 (f2 = -f1, flexión pura simétrica) -> k = 4+2(2)^3+2(2) = 24,
    # el valor "de manual" (AISI/Schafer) para un alma en flexión pura.
    r = anchos_efectivos_alma_b23(
        b_alma=40.0, t=0.2, f1=25.0, f2=-25.0, h0=40.0, b0=7.0,
        E=E, mu=MU, f2_es_traccion=True,
    )
    assert math.isclose(r.k, 24.0)
    assert math.isclose(r.psi, 1.0)


def test_be1_be2_suman_menos_que_bee_flexion_pura():
    # h0/b0 = 40/15 ≈ 2,67 ≤ 4 -> rama (B.2.3-3)/(B.2.3-4).
    r = anchos_efectivos_alma_b23(
        b_alma=40.0, t=0.2, f1=25.0, f2=-25.0, h0=40.0, b0=15.0,
        E=E, mu=MU, f2_es_traccion=True,
    )
    # psi=1 > 0,236 -> be2 = bee/2 (B.2.3-4); be1 = bee/(3+1) = bee/4.
    assert math.isclose(r.be1, r.bee / 4.0)
    assert math.isclose(r.be2, r.bee / 2.0)


def test_rama_h0_b0_mayor_a_4():
    r = anchos_efectivos_alma_b23(
        b_alma=40.0, t=0.2, f1=25.0, f2=-10.0, h0=40.0, b0=6.0,  # h0/b0 = 6,67 > 4
        E=E, mu=MU, f2_es_traccion=True,
    )
    psi = 10.0 / 25.0
    assert math.isclose(r.be1, r.bee / (3.0 + psi))
    assert math.isclose(r.be2, r.bee / (1.0 + psi) - r.be1)


def test_ambas_tensiones_de_compresion_b232():
    r = anchos_efectivos_alma_b23(
        b_alma=20.0, t=0.2, f1=25.0, f2=10.0, h0=20.0, b0=7.0,
        E=E, mu=MU, f2_es_traccion=False,
    )
    psi = 10.0 / 25.0
    k_esperado = 4.0 + 2.0 * (1 - psi) ** 3 + 2.0 * (1 - psi)
    assert math.isclose(r.k, k_esperado)
    assert math.isclose(r.be1, r.bee / (3.0 - psi))
    assert math.isclose(r.be2, r.bee - r.be1)


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"OK  {t.__name__}")
    print(f"\n{len(tests)} tests de ancho efectivo (B.2.1/B.3.1/B.2.3) pasaron.")
