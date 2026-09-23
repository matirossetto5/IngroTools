"""
Validación de B.4.2 — ala con rigidizador de borde (el labio de la C/Z).

Estrategia (igual criterio que el resto del proyecto, no hay ejemplos
oficiales CIRSOC): casos límite de la Tabla B.4-1 que son verificables por
pura consistencia física, no solo por transcripción de la fórmula:
  - RI=0 (labio sin ningún aporte) debe dar k=0,43, EXACTAMENTE lo mismo
    que un elemento no rigidizado (B.3.1) — el ala "no ve" el labio.
  - RI=1 y D/b≤0,25 (labio totalmente efectivo, geometría favorable) debe
    dar k=4,00, EXACTAMENTE lo mismo que un elemento totalmente rigidizado
    (B.2.1, k=4) — el labio actúa como si fuera una segunda alma.
Estos dos límites eran los "extremos" físicos de la interpolación B.4-1;
que la fórmula transcripta los reproduzca exactos es una verificación
independiente de que no hay un error de signo/coeficiente.
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.ancho_efectivo import (
    ancho_efectivo_b42, coeficiente_k_b42, valor_S, momento_inercia_rigidizador,
)

E = 20000.0
MU = 0.30


def test_k_en_RI_cero_igual_a_no_rigidizado():
    k = coeficiente_k_b42(RI=0.0, n=1.0 / 3.0, D=1.0, b=10.0)
    assert math.isclose(k, 0.43)


def test_k_en_RI_uno_Db_bajo_igual_a_rigidizado():
    k = coeficiente_k_b42(RI=1.0, n=1.0 / 3.0, D=2.0, b=10.0)   # D/b=0,2 ≤0,25
    assert math.isclose(k, 4.0, rel_tol=1e-9)


def test_k_tope_en_4_aunque_la_formula_de_mas():
    # D/b muy chico -> 3,57*RI^n con RI algo >... nunca supera 1, pero el
    # tope explícito "≤4" de la tabla debe respetarse igual.
    k = coeficiente_k_b42(RI=1.0, n=1.0 / 3.0, D=0.5, b=10.0)
    assert k <= 4.0


def test_Db_fuera_de_rango_lanza_error():
    try:
        coeficiente_k_b42(RI=1.0, n=1.0 / 3.0, D=9.0, b=10.0)  # D/b=0,9 > 0,8
        assert False, "debería haber lanzado ValueError"
    except ValueError:
        pass


def test_bt_bajo_no_requiere_rigidizador():
    # b/t muy chico -> b/t ≤ 0,328 S siempre (S depende de f, no de b/t).
    r = ancho_efectivo_b42(b=1.0, t=0.5, d=1.0, D=1.5, f=5.0, f3=5.0, E=E, mu=MU)
    assert r.requiere_rigidizador is False
    assert r.Ia == 0.0
    assert math.isclose(r.be, 1.0)
    assert math.isclose(r.be1, 0.5)
    assert math.isclose(r.be2, 0.5)


def test_bt_alto_requiere_rigidizador_y_reduce():
    # Ala esbelta con labio corto (poco Is) -> RI bajo -> k cercano a 0,43
    # -> be reducido respecto del ancho pleno.
    r = ancho_efectivo_b42(b=8.0, t=0.15, d=0.6, D=0.9, f=25.0, f3=25.0, E=E, mu=MU)
    assert r.requiere_rigidizador is True
    assert 0.0 <= r.RI <= 1.0
    assert r.be < 8.0
    assert math.isclose(r.be1 + r.be2, r.be, rel_tol=1e-9)
    assert r.ds <= 0.6  # ds reducido nunca puede superar el ancho real del labio


def test_ds_nunca_supera_d_prima_s():
    r = ancho_efectivo_b42(b=8.0, t=0.15, d=1.5, D=1.9, f=25.0, f3=25.0, E=E, mu=MU)
    # RI <= 1 -> ds = d's * RI <= d's
    from ingrocz.ancho_efectivo import ancho_efectivo_labio_b32
    d_prima_s = ancho_efectivo_labio_b32(1.5, 0.15, f3=25.0, E=E, mu=MU).be
    assert r.ds <= d_prima_s + 1e-9


def test_valor_S_y_momento_inercia_formulas():
    S = valor_S(f=25.0, E=E)
    assert math.isclose(S, 1.28 * math.sqrt(E / 25.0))
    Is = momento_inercia_rigidizador(d=2.0, t=0.2, theta_grados=90.0)
    assert math.isclose(Is, (2.0 ** 3 * 0.2) / 12.0)   # sen(90°)=1


def test_perfil_catalogo_C_100x50x15_labio_efectivo():
    # Caso realista: C 100x50x15x1.6 (PENTA-KA). b_ala y d_labio a partir
    # de los anchos planos B.1.1, con f=Fy (verificación de resistencia).
    Fy = 23.5   # kN/cm² (acero típico ~235 MPa)
    R = t = 0.16
    B, D = 5.0, 1.5   # cm (exteriores, ver catálogo)
    b_ala = B - 2.0 * (R + t)     # ancho plano del ala, B.1.1
    d_labio = D - (R + t)         # ancho plano del labio, B.1.1
    r = ancho_efectivo_b42(b=b_ala, t=t, d=d_labio, D=D, f=Fy, f3=Fy, E=E, mu=MU)
    assert r.be <= b_ala
    assert r.be > 0.0


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"OK  {t.__name__}")
    print(f"\n{len(tests)} tests de B.4.2 (rigidizador de borde) pasaron.")
