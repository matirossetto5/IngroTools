"""
Validación de torsión de la sección ARMADA "espalda con espalda"
(`torsion_seccion.propiedades_torsion`): el punto de unión de los dos
canales genera una bifurcación en la línea media, que no es una polilínea
secuencial única y se recorre como grafo.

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
     (requiere el separador, ver `torsion_seccion._con_separador`).
"""

import math

from ingrocz.catalogo import CATALOGO_C
from ingrocz.dominio import Acero, ConfiguracionArmado, PerfilCZ, TipoArmado
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.torsion_seccion import propiedades_torsion

ACERO = Acero(Fy=23.0, Fu=41.0)


def _perfil(tipo="C", H=20.0, B=6.0):
    return PerfilCZ(tipo=tipo, H=H, B=B, D=2.0, t=0.2, R=0.3, acero=ACERO)


def _torsion(p, separacion_almas):
    return propiedades_torsion(p, ConfiguracionArmado(TipoArmado.ESPALDA_ESPALDA, separacion_almas))


def test_centro_de_corte_coincide_con_baricentro_separacion_cero():
    p = _perfil("C")
    tor = _torsion(p, separacion_almas=0.0)
    assert math.isclose(tor.x0, 0.0, abs_tol=1e-6)
    assert math.isclose(tor.y0, 0.0, abs_tol=1e-6)


def test_centro_de_corte_coincide_con_baricentro_con_separacion():
    p = _perfil("C")
    tor = _torsion(p, separacion_almas=1.0)
    assert math.isclose(tor.x0, 0.0, abs_tol=1e-6)
    assert math.isclose(tor.y0, 0.0, abs_tol=1e-6)


def test_Cw_del_orden_de_magnitud_de_doble_T_ideal():
    p = _perfil("C", H=20.0, B=6.0)
    bruta = propiedades_brutas(p, ConfiguracionArmado(TipoArmado.ESPALDA_ESPALDA))
    tor = _torsion(p, separacion_almas=0.0)

    h = p.H - p.t   # distancia aprox. entre baricentros de "alas" (alto del alma)
    Cw_doble_T = bruta.Iy * h ** 2 / 4.0

    ratio = tor.Cw / Cw_doble_T
    assert 0.5 < ratio < 2.0   # mismo orden de magnitud, no igualdad exacta


def test_no_lanza_error_de_ciclo_cerrado():
    """La sección espalda-con-espalda es ABIERTA (no un tubo) — no debe
    disparar la detección de ciclo cerrado, ni con almas superpuestas
    (separacion=0) ni con el separador (separacion>0)."""
    p = _perfil("C")
    _torsion(p, separacion_almas=0.0)      # no debe lanzar
    _torsion(p, separacion_almas=3.0)      # no debe lanzar


def test_con_separador_funciona_en_todo_el_catalogo():
    """El separador tiene que encontrar las dos almas con cualquier medida."""
    for entrada in CATALOGO_C:
        for separacion in (0.3, 1.0, 2.0):
            tor = _torsion(entrada.a_perfil_cz(ACERO), separacion_almas=separacion)
            assert math.isclose(tor.x0, 0.0, abs_tol=1e-6) and tor.Cw > 0
