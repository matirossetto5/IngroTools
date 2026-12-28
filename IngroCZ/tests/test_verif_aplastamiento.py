"""
Tests de verif_aplastamiento.py (CIRSOC 303 C.3.4.1 — aplastamiento del alma).
"""
import math
import pytest

from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.seccion_calculo import SeccionCalculo
from ingrocz.verif_aplastamiento import (
    altura_plana_alma, resistencia_nominal_aplastamiento, verificar_limites_aplastamiento,
    verificar_aplastamiento, TABLA_C33_PERFIL_C,
)

ACERO = Acero(Fy=25.0, Fu=37.0)  # kN/cm² (=250 MPa)


def _perfil(tipo="C", H=20.0, B=6.0, D=2.0, t=0.16, R=0.4):
    return PerfilCZ(tipo=tipo, H=H, B=B, D=D, t=t, R=R, acero=ACERO)


class TestResistenciaNominalAplastamiento:
    def test_formula_C341_reproducida_a_mano(self):
        perfil = _perfil()
        N = 5.0
        h, t, R = altura_plana_alma(perfil), perfil.t, perfil.R
        fila = TABLA_C33_PERFIL_C[("unida", "un_ala", "extrema")]
        esperado = (
            fila.C * t ** 2 * ACERO.Fy * math.sin(math.radians(90.0))
            * (1 - fila.CR * math.sqrt(R / t))
            * (1 + fila.CN * math.sqrt(N / t))
            * (1 - fila.Ch * math.sqrt(h / t))
        )
        Pn = resistencia_nominal_aplastamiento(perfil, N, "unida", "un_ala", "extrema")
        assert Pn == pytest.approx(esperado, rel=1e-12)

    def test_N_mayor_aumenta_Pn(self):
        perfil = _perfil()
        Pn_bajo = resistencia_nominal_aplastamiento(perfil, N=3.0, union_apoyo="unida",
                                                      caso_carga="un_ala", posicion="extrema")
        Pn_alto = resistencia_nominal_aplastamiento(perfil, N=8.0, union_apoyo="unida",
                                                      caso_carga="un_ala", posicion="extrema")
        assert Pn_alto > Pn_bajo

    def test_perfil_Z_usa_tabla_C34_distinta_de_C33(self):
        # En la fila "dos_alas" las Tablas C.3-3 y C.3-4 difieren (C vs CR
        # vs CN vs Ch distintos) -> Pn debe dar distinto para C y Z con la
        # misma geometría/N.
        perfil_c = _perfil(tipo="C")
        perfil_z = _perfil(tipo="Z")
        N = 5.0
        Pn_c = resistencia_nominal_aplastamiento(perfil_c, N, "unida", "dos_alas", "interior")
        Pn_z = resistencia_nominal_aplastamiento(perfil_z, N, "unida", "dos_alas", "interior")
        assert Pn_c != pytest.approx(Pn_z)

    def test_combinacion_invalida_lanza_valueerror(self):
        perfil = _perfil()
        with pytest.raises(ValueError):
            resistencia_nominal_aplastamiento(perfil, N=5.0, union_apoyo="mal",
                                               caso_carga="un_ala", posicion="extrema")


class TestLimitesAplastamiento:
    def test_todas_ok_dentro_de_rango(self):
        # h/t~118, R/t=2.5, N/t~31, N/h~0.26: dentro de todos los límites
        # de la fila "unida/un_ala/extrema" (Rt_max=9).
        perfil = _perfil()
        limites = verificar_limites_aplastamiento(perfil, N=5.0, union_apoyo="unida",
                                                    caso_carga="un_ala", posicion="extrema")
        assert limites.todas_ok

    def test_R_t_excede_limite_de_fila_mas_estricta(self):
        # Misma geometría (R/t=2.5) pero la fila "sin_unir/dos_alas/interior"
        # exige R/t<=3... to explicitly violate, usar un perfil con R/t=5.
        perfil = _perfil(R=0.8)  # R/t = 0.8/0.16 = 5
        limites = verificar_limites_aplastamiento(perfil, N=5.0, union_apoyo="sin_unir",
                                                    caso_carga="dos_alas", posicion="interior")
        assert not limites.esbeltez_R_ok
        assert not limites.todas_ok

    def test_N_menor_a_2cm_falla_limite(self):
        perfil = _perfil()
        limites = verificar_limites_aplastamiento(perfil, N=1.0, union_apoyo="unida",
                                                    caso_carga="un_ala", posicion="extrema")
        assert not limites.N_minimo_ok

    def test_theta_fuera_de_rango_falla(self):
        perfil = _perfil()
        limites = verificar_limites_aplastamiento(perfil, N=5.0, union_apoyo="unida",
                                                    caso_carga="un_ala", posicion="extrema",
                                                    theta_grados=30.0)
        assert not limites.theta_ok


class TestVerificarAplastamiento:
    def test_verifica_cuando_Pu_bajo(self):
        perfil = _perfil()
        Pn = resistencia_nominal_aplastamiento(perfil, N=5.0, union_apoyo="unida",
                                                caso_carga="un_ala", posicion="extrema")
        phi_w = TABLA_C33_PERFIL_C[("unida", "un_ala", "extrema")].phi_w
        rv = verificar_aplastamiento(perfil, Pu=0.1 * phi_w * Pn, N=5.0,
                                      union_apoyo="unida", caso_carga="un_ala", posicion="extrema")
        assert rv.verifica
        assert rv.ratio == pytest.approx(0.1, rel=1e-9)

    def test_no_verifica_cuando_Pu_alto(self):
        perfil = _perfil()
        Pn = resistencia_nominal_aplastamiento(perfil, N=5.0, union_apoyo="unida",
                                                caso_carga="un_ala", posicion="extrema")
        phi_w = TABLA_C33_PERFIL_C[("unida", "un_ala", "extrema")].phi_w
        rv = verificar_aplastamiento(perfil, Pu=1.5 * phi_w * Pn, N=5.0,
                                      union_apoyo="unida", caso_carga="un_ala", posicion="extrema")
        assert not rv.verifica
        assert rv.ratio == pytest.approx(1.5, rel=1e-9)

    def test_Pu_negativo_se_toma_en_valor_absoluto(self):
        perfil = _perfil()
        rv_pos = verificar_aplastamiento(perfil, Pu=1.0, N=5.0, union_apoyo="unida",
                                          caso_carga="un_ala", posicion="extrema")
        rv_neg = verificar_aplastamiento(perfil, Pu=-1.0, N=5.0, union_apoyo="unida",
                                          caso_carga="un_ala", posicion="extrema")
        assert rv_pos.ratio == pytest.approx(rv_neg.ratio)

    def test_campos_de_trazabilidad(self):
        perfil = _perfil()
        rv = verificar_aplastamiento(perfil, Pu=1.0, N=5.0, union_apoyo="unida",
                                      caso_carga="un_ala", posicion="extrema")
        assert rv.articulo == "CIRSOC 303 C.3.4.1"
        assert rv.plano == "MAYORADA"

    def test_en_el_empalme_resisten_dos_almas(self):
        """Las dos secciones superpuestas, cada una con su espesor: 2·Pn(t), no Pn(2t)."""
        perfil = _perfil()
        datos = dict(N=5.0, union_apoyo="unida", caso_carga="un_ala", posicion="interior")
        Pn = resistencia_nominal_aplastamiento(perfil, **datos)
        assert resistencia_nominal_aplastamiento(SeccionCalculo(perfil, capas=2), **datos) == pytest.approx(2.0 * Pn)
        rv = verificar_aplastamiento(SeccionCalculo(perfil, capas=2), Pu=1.0, **datos)
        assert rv.ratio == pytest.approx(verificar_aplastamiento(perfil, Pu=1.0, **datos).ratio / 2.0)
