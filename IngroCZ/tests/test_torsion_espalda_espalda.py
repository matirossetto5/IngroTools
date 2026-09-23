"""
Validación de torsión de la sección ARMADA "espalda con espalda" —
`torsion_seccion.propiedades_torsion_espalda_espalda` / el cálculo por
GRAFO (`_omega_por_grafo`, `propiedades_torsion_desde_grafo`), necesario
porque el punto de unión de los dos canales genera una bifurcación en la
línea media (no es una polilínea secuencial única).

Estrategia de validación (no hay ejemplos oficiales CIRSOC para este
caso, igual que en `test_torsion_seccion.py`):
  1. Por SIMETRÍA (sección doblemente simétrica cuando separacion_almas
     ubica las almas simétricamente respecto del baricentro): el centro de
     corte debe coincidir EXACTAMENTE con el baricentro (x0=y0=0) — esto es
     un resultado exacto de la teoría de Vlasov, independiente del método
     numérico, así que sirve de verificación cruzada real.
  2. Cota de orden de magnitud contra la fórmula clásica de una doble-T
     ideal (Cw = Iy·h²/4, Timoshenko/Vlasov) — la sección real no es una I
     ideal (tiene alma doble y labios), así que no debe dar IGUAL, pero sí
     del mismo orden.
  3. Test de robustez: no debe lanzar `ValueError` de "ciclo cerrado" (la
     sección es abierta), ni con almas en contacto (separacion_almas=0,
     segmentos de ambas almas literalmente superpuestos) ni con separación
     (requiere el segmento "puente", ver docstring de la función).
"""

import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.geometria_seccion import propiedades_brutas_espalda_espalda
from ingrocz.torsion_seccion import propiedades_torsion_espalda_espalda

ACERO = Acero(Fy=23.0, Fu=41.0)


def _perfil(tipo="C", H=20.0, B=6.0):
    return PerfilCZ(tipo=tipo, H=H, B=B, D=2.0, t=0.2, R=0.3, acero=ACERO)


def test_centro_de_corte_coincide_con_baricentro_separacion_cero():
    p = _perfil("C")
    tor = propiedades_torsion_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(tor.x0, 0.0, abs_tol=1e-6)
    assert math.isclose(tor.y0, 0.0, abs_tol=1e-6)


def test_centro_de_corte_coincide_con_baricentro_con_separacion():
    p = _perfil("C")
    tor = propiedades_torsion_espalda_espalda(p, separacion_almas=1.0)
    assert math.isclose(tor.x0, 0.0, abs_tol=1e-6)
    assert math.isclose(tor.y0, 0.0, abs_tol=1e-6)


def test_funciona_tambien_para_perfil_Z():
    p = _perfil("Z")
    tor = propiedades_torsion_espalda_espalda(p, separacion_almas=0.0)
    assert math.isclose(tor.x0, 0.0, abs_tol=1e-6)
    assert math.isclose(tor.y0, 0.0, abs_tol=1e-6)


def test_Cw_del_orden_de_magnitud_de_doble_T_ideal():
    p = _perfil("C", H=20.0, B=6.0)
    bruta = propiedades_brutas_espalda_espalda(p, separacion_almas=0.0)
    tor = propiedades_torsion_espalda_espalda(p, separacion_almas=0.0)

    h = p.H - p.t   # distancia aprox. entre baricentros de "alas" (alto del alma)
    Cw_doble_T = bruta.Iy * h ** 2 / 4.0

    ratio = tor.Cw / Cw_doble_T
    assert 0.5 < ratio < 2.0   # mismo orden de magnitud, no igualdad exacta


def test_no_lanza_error_de_ciclo_cerrado():
    """La sección espalda-con-espalda es ABIERTA (no un tubo) — no debe
    disparar la detección de ciclo cerrado de `_omega_por_grafo`, ni con
    almas superpuestas (separacion=0) ni con el segmento puente
    (separacion>0)."""
    p = _perfil("C")
    propiedades_torsion_espalda_espalda(p, separacion_almas=0.0)      # no debe lanzar
    propiedades_torsion_espalda_espalda(p, separacion_almas=3.0)      # no debe lanzar


def test_convergencia_con_mas_subdivisiones():
    """Igual que `test_torsion_seccion.py`: duplicar la subdivisión de los
    tramos rectos no debe cambiar Cw más que un 1e-3 relativo."""
    p = _perfil("C")
    tor_60 = propiedades_torsion_espalda_espalda(p, separacion_almas=0.0, n_subdiv=60)
    tor_120 = propiedades_torsion_espalda_espalda(p, separacion_almas=0.0, n_subdiv=120)
    assert math.isclose(tor_60.Cw, tor_120.Cw, rel_tol=1e-3)
