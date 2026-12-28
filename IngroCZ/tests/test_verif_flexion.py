"""
Tests de verif_flexion.py (CIRSOC 303 C.3.1.1, Procedimiento I).
"""
import pytest

from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.seccion_calculo import SeccionCalculo
from ingrocz.seccion_efectiva import propiedades_efectivas_flexion
from ingrocz.verif_flexion import modulo_efectivo_fuerte, resistencia_nominal_flexion

ACERO = Acero(Fy=25.0, Fu=37.0)


def _perfil_c(ht, bt, dt, t):
    entry = next(e for e in CATALOGO_C if e.ht == ht and e.bt == bt and e.dt == dt and e.t == t)
    return entry.a_perfil_cz(ACERO)


def _perfil_z(D, Bi, Bj, d, t):
    entry = next(e for e in CATALOGO_Z if e.D == D and e.Bi == Bi and e.Bj == Bj and e.d == d and e.t == t)
    return entry.a_perfil_cz(ACERO)


class TestModuloResistenteEfectivo:
    def test_usa_Sx_sup_cuando_comprime_superior(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        r = propiedades_efectivas_flexion(perfil, "superior")
        assert modulo_efectivo_fuerte(SeccionCalculo(perfil), "superior") == pytest.approx(r.propiedades.Sx_sup)

    def test_usa_Sx_inf_cuando_comprime_inferior(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        r = propiedades_efectivas_flexion(perfil, "inferior")
        assert modulo_efectivo_fuerte(SeccionCalculo(perfil), "inferior") == pytest.approx(r.propiedades.Sx_inf)


class TestResistenciaNominal:
    def test_perfil_robusto_Mn_cercano_a_seccion_bruta(self):
        # Perfil chico y espeso: la sección efectiva es casi la bruta, así
        # que Mn debe acercarse a Sx_bruta·Fy/100 (misma referencia que el
        # test análogo de test_seccion_efectiva.py).
        perfil = _perfil_c(60, 40, 15, 3.2)
        bruta = propiedades_brutas(perfil)
        Mn = resistencia_nominal_flexion(perfil, "superior")
        Mn_bruta = bruta.Sx_sup * ACERO.Fy / 100.0
        assert Mn <= Mn_bruta + 1e-9   # la sección efectiva nunca puede dar más capacidad que la bruta
        assert Mn / Mn_bruta > 0.97

    def test_Mn_nunca_supera_a_partir_de_seccion_bruta(self):
        for ht, bt, dt, t in [(100, 50, 15, 2.0), (300, 80, 30, 2.0), (200, 60, 20, 1.6)]:
            perfil = _perfil_c(ht, bt, dt, t)
            bruta = propiedades_brutas(perfil)
            for lado, Sx_bruta in (("superior", bruta.Sx_sup), ("inferior", bruta.Sx_inf)):
                Mn = resistencia_nominal_flexion(perfil, lado)
                assert Mn <= Sx_bruta * ACERO.Fy / 100.0 + 1e-9

    def test_simetria_C_mismo_Mn_arriba_o_abajo(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        Mn_sup = resistencia_nominal_flexion(perfil, "superior")
        Mn_inf = resistencia_nominal_flexion(perfil, "inferior")
        assert Mn_sup == pytest.approx(Mn_inf, rel=1e-6)

    def test_simetria_Z_normal_B_igual_B2_mismo_Mn_arriba_o_abajo(self):
        # Con B=B2 (Z "standard", no anidable) sí hay simetría puntual
        # COMPLETA -> Mn debe ser igual comprimiendo cualquiera de las alas.
        perfil = PerfilCZ(tipo="Z", H=20.0, B=6.0, D=2.0, t=0.25, R=0.4, acero=ACERO)
        Mn_sup = resistencia_nominal_flexion(perfil, "superior")
        Mn_inf = resistencia_nominal_flexion(perfil, "inferior")
        assert Mn_sup == pytest.approx(Mn_inf, rel=1e-6)

    def test_Z_anidable_B_distinto_B2_da_Mn_distinto_segun_lado(self):
        # OJO: con Bi != Bj (anidable) la sección efectiva TIENE la misma Ix
        # y área comprimiendo arriba o abajo (ver test_seccion_efectiva.py,
        # simetría puntual de la geometría), pero Se se mide a la fibra
        # extrema COMPRIMIDA, y esa distancia (y_sup vs y_inf) NO es
        # simétrica cuando B != B2 -> Mn SÍ puede (y en este caso, debe)
        # diferir según qué ala se comprime. Si este test fallara con
        # Mn_sup==Mn_inf, sería señal de un bug (ambos lados devolviendo el
        # mismo Se por error), no de que el perfil sea "más simétrico" de
        # lo que en realidad es.
        perfil = _perfil_z(200, 80, 72, 25, 2.5)
        r_sup = propiedades_efectivas_flexion(perfil, "superior")
        r_inf = propiedades_efectivas_flexion(perfil, "inferior")
        assert r_sup.propiedades.Ix == pytest.approx(r_inf.propiedades.Ix, rel=1e-6)
        Mn_sup = resistencia_nominal_flexion(perfil, "superior")
        Mn_inf = resistencia_nominal_flexion(perfil, "inferior")
        assert Mn_sup != pytest.approx(Mn_inf, rel=1e-3)

    def test_unidades_consistentes_manual(self):
        # Chequeo manual directo de la fórmula C.3.1.1-1 con números redondos.
        perfil = _perfil_c(200, 60, 20, 1.6)
        Se = propiedades_efectivas_flexion(perfil, "superior").propiedades.Sx_sup
        Mn = resistencia_nominal_flexion(perfil, "superior")
        assert Mn == pytest.approx(Se * ACERO.Fy / 100.0, rel=1e-12)


def test_dos_secciones_superpuestas_resisten_el_doble_que_una():
    """En el empalme cada chapa tiene SU espesor: los anchos efectivos son los de una sola."""
    seccion = SeccionCalculo(_perfil_c(200, 60, 20, 1.6))
    assert resistencia_nominal_flexion(seccion.superpuesta(2), "superior") == pytest.approx(
        2.0 * resistencia_nominal_flexion(seccion, "superior"))
