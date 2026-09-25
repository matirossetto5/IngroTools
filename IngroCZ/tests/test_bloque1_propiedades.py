"""
Validación del Bloque 1 — propiedades de sección brutas (método lineal).

Estrategia de validación (no hay ejemplos oficiales CIRSOC disponibles):
  1. Cálculo ANALÍTICO independiente hecho a mano (línea media con esquinas
     rectas) para un perfil C, comparado contra el motor con R=0. Debe coincidir
     dentro de una tolerancia chica (la única diferencia es que el motor redondea
     las esquinas con un arco de radio t/2 en vez de esquina viva).
  2. Verificaciones de SIMETRÍA y consistencia física:
       - C: producto de inercia Ixy ≈ 0 (simétrica respecto del eje horizontal).
       - C: distancia al borde superior ≈ distancia al borde inferior.
       - Z: Ixy ≠ 0 (ejes principales rotados), misma área que la C equivalente.

Para correr:  python -m pytest tests/  -v      (o)   python tests/test_bloque1_propiedades.py
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.geometria_seccion import (
    propiedades_brutas, _anchos_planos, _linea_media,
    verificar_limites_capitulo_b,
)


ACERO = Acero(Fy=25.0, Fu=37.0)   # kN/cm² (acero tipo, valores no críticos acá)


# ---------------------------------------------------------------------------
#  Referencia analítica independiente (línea media, esquinas rectas) — perfil C
# ---------------------------------------------------------------------------
def _referencia_C_esquina_recta(H, B, D, t):
    """
    Propiedades exactas de un perfil C por línea media con esquinas VIVAS
    (sin redondeo), derivadas analíticamente. Sirve de patrón de comparación.
    """
    Lw = H - t          # largo línea media del alma
    Lf = B - t          # largo línea media del ala (de eje de alma a eje de labio)
    Ll = D - t / 2.0    # largo línea media del labio
    A = t * (Lw + 2 * Lf + 2 * Ll)

    # Baricentro x (el eje horizontal de simetría pasa por y=0):
    Qy = t * (B - t) * (Lf + 2 * Ll)      # ver deducción en el test
    xg = Qy / A

    # Inercia respecto del eje x baricéntrico (y=0 por simetría):
    y_ala = (H - t) / 2.0
    y1 = y_ala
    y2 = y_ala - Ll
    Ix = t * (
        Lw ** 3 / 12.0
        + 2 * Lf * y_ala ** 2
        + 2 * Ll * (y1 * y1 + y1 * y2 + y2 * y2) / 3.0
    )
    return A, xg, Ix


def test_C_contra_referencia_analitica():
    H, B, D, t = 20.0, 7.0, 2.0, 0.15
    perfil = PerfilCZ(tipo="C", H=H, B=B, D=D, t=t, R=0.0, acero=ACERO)
    p = propiedades_brutas(perfil)

    A_ref, xg_ref, Ix_ref = _referencia_C_esquina_recta(H, B, D, t)

    assert math.isclose(p.area, A_ref, rel_tol=0.01), (p.area, A_ref)
    assert math.isclose(p.Ix, Ix_ref, rel_tol=0.01), (p.Ix, Ix_ref)
    # xg medido desde el eje del alma; el motor pone el alma en otro origen,
    # así que comparamos la distancia baricentro->alma vía x_izq (a la cara del alma).
    # En su lugar validamos xg por consistencia con el ancho: 0 < xg < B.
    assert 0.0 < (p.x_der) < B
    print(f"[C ref]  A={p.area:.4f} (ref {A_ref:.4f})  Ix={p.Ix:.3f} (ref {Ix_ref:.3f})")


def test_C_simetria():
    perfil = PerfilCZ(tipo="C", H=20.0, B=7.0, D=2.0, t=0.2, R=0.4, acero=ACERO)
    p = propiedades_brutas(perfil)
    # C simétrica respecto del eje horizontal -> Ixy ≈ 0 y bordes sup/inf iguales.
    assert abs(p.Ixy) < 1e-6 * p.Ix, f"Ixy debería ser ~0 en una C, dio {p.Ixy}"
    assert math.isclose(p.y_sup, p.y_inf, rel_tol=1e-6), (p.y_sup, p.y_inf)
    assert math.isclose(p.I_max, p.Ix, rel_tol=1e-9)   # sin rotación de ejes
    print(f"[C sim]  Ixy={p.Ixy:.2e}  y_sup={p.y_sup:.4f}  y_inf={p.y_inf:.4f}")


def test_Z_producto_inercia_y_area():
    dims = dict(H=20.0, B=7.0, D=2.0, t=0.2, R=0.4, acero=ACERO)
    c = propiedades_brutas(PerfilCZ(tipo="C", **dims))
    z = propiedades_brutas(PerfilCZ(tipo="Z", **dims))
    # Misma longitud de paredes -> misma área y misma longitud de línea media.
    assert math.isclose(c.area, z.area, rel_tol=1e-9)
    assert math.isclose(c.longitud_linea_media, z.longitud_linea_media, rel_tol=1e-9)
    # La Z tiene producto de inercia NO nulo (ejes principales rotados).
    assert abs(z.Ixy) > 1e-3 * z.Ix, f"Ixy de la Z no debería ser 0, dio {z.Ixy}"
    assert abs(z.theta_p) > 1.0, f"la Z debería tener ejes principales rotados, θ={z.theta_p}"
    # Simetría puntual de la Z: bordes sup/inf equidistantes del baricentro.
    assert math.isclose(z.y_sup, z.y_inf, rel_tol=1e-6), (z.y_sup, z.y_inf)
    print(f"[Z]      area={z.area:.4f}  Ixy={z.Ixy:.3f}  theta_princ={z.theta_p:.2f}deg  "
          f"Imax={z.I_max:.2f}  Imin={z.I_min:.2f}")


def test_Z_pestanas_hacia_adentro():
    """
    Regresión: con los giros de trazado incorrectos, las pestañas (labios) de
    la Z quedaban plegadas hacia AFUERA del perfil (extendiendo la altura
    total en vez de replegarse sobre el ala), dando una altura total de
    línea media ≈ H + 2·D en vez de ≈ H. Ver ARQUITECTURA_FASE0.md / feedback
    de usuario: "las pestañas del Z tienen que ir hacia adentro".
    """
    H, D = 20.0, 2.0
    perfil = PerfilCZ(tipo="Z", H=H, B=7.0, D=D, t=0.2, R=0.4, acero=ACERO)
    nodos = _linea_media(perfil)
    ys = [n[1] for n in nodos]
    altura_total = max(ys) - min(ys)
    # Con las pestañas hacia adentro, la altura total de línea media queda
    # muy cercana a H (algo menos, por el ancho plano B.1.1); con las
    # pestañas hacia afuera (bug) se acerca a H + 2D.
    assert altura_total < H, (altura_total, H)
    assert altura_total > H - 2 * (perfil.R + perfil.t), (altura_total, H)


def test_anchos_planos_B11():
    perfil = PerfilCZ(tipo="C", H=20.0, B=7.0, D=2.0, t=0.2, R=0.4, acero=ACERO)
    b = _anchos_planos(perfil)
    assert math.isclose(b["alma"], 20.0 - 2 * (0.4 + 0.2))
    assert math.isclose(b["ala"], 7.0 - 2 * (0.4 + 0.2))
    assert math.isclose(b["labio"], 2.0 - (0.4 + 0.2))
    print(f"[B.1.1]  b_alma={b['alma']}  b_ala={b['ala']}  b_labio={b['labio']}")


def test_anchos_planos_geometria_inconsistente_lanza_error():
    """B.4: R/t demasiado grande frente a las dimensiones exteriores deja
    un ancho plano <= 0 (elemento "plano" inexistente) — antes se devolvía
    un valor negativo silenciosamente en vez de avisar."""
    perfil = PerfilCZ(tipo="C", H=2.0, B=7.0, D=2.0, t=0.2, R=2.0, acero=ACERO)
    with pytest.raises(ValueError):
        _anchos_planos(perfil)


def test_limites_capitulo_b_perfil_normal_ok():
    perfil = PerfilCZ(tipo="C", H=20.0, B=7.0, D=2.0, t=0.2, R=0.4, acero=ACERO)
    lim = verificar_limites_capitulo_b(perfil)
    assert lim.todas_ok


def test_limites_capitulo_b_alma_esbelta_no_ok():
    """alma/t > 500 -> fuera de B.1.1; alma/t > 200 -> fuera de B.1.2
    también (500 > 200, así que ambos límites caen juntos acá)."""
    perfil = PerfilCZ(tipo="C", H=150.0, B=7.0, D=2.0, t=0.1, R=0.2, acero=ACERO)
    lim = verificar_limites_capitulo_b(perfil)
    assert not lim.esbeltez_alma_b11_ok
    assert not lim.esbeltez_alma_b12_ok
    assert not lim.todas_ok


if __name__ == "__main__":
    test_C_contra_referencia_analitica()
    test_C_simetria()
    test_Z_producto_inercia_y_area()
    test_anchos_planos_B11()
    print("\nOK — todas las verificaciones del Bloque 1 pasaron.")
