"""
Tests de verif_interacciones.py (CIRSOC 303 C.3.3 y C.3.5).
"""
import pytest

from ingrocz.dominio import Acero
from ingrocz.catalogo import CATALOGO_C
from ingrocz.verif_flexion import (
    PHI_B_ALA_RIGIDIZADA, resistencia_nominal_flexion,
    resistencia_nominal_flexion_debil,
)
from ingrocz.verif_corte import PHI_V, resistencia_nominal_corte
from ingrocz.verif_aplastamiento import resistencia_nominal_aplastamiento, TABLA_C33_PERFIL_C
from ingrocz.verif_interacciones import (
    verificar_interaccion_flexion_corte, verificar_interaccion_flexion_aplastamiento,
    lado_debil_critico, verificar_interaccion_biaxial,
)

ACERO = Acero(Fy=25.0, Fu=37.0)


def _perfil_c(ht, bt, dt, t):
    entry = next(e for e in CATALOGO_C if e.ht == ht and e.bt == bt and e.dt == dt and e.t == t)
    return entry.a_perfil_cz(ACERO)


class TestInteraccionFlexionCorte:
    def _base(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        Mnxo = resistencia_nominal_flexion(perfil, "superior")
        Vn = resistencia_nominal_corte(perfil)
        return perfil, Mnxo, Vn

    def test_verifica_cuando_ambos_bajos(self):
        perfil, Mnxo, Vn = self._base()
        Mu = 0.3 * PHI_B_ALA_RIGIDIZADA * Mnxo
        Vu = 0.3 * PHI_V * Vn
        rv = verificar_interaccion_flexion_corte(perfil, "superior", Mu, Vu)
        assert rv.verifica
        assert rv.ratio == pytest.approx(0.3 ** 2 + 0.3 ** 2, rel=1e-9)

    def test_no_verifica_cuando_suma_supera_1(self):
        perfil, Mnxo, Vn = self._base()
        Mu = 0.9 * PHI_B_ALA_RIGIDIZADA * Mnxo
        Vu = 0.9 * PHI_V * Vn
        rv = verificar_interaccion_flexion_corte(perfil, "superior", Mu, Vu)
        assert not rv.verifica
        assert rv.ratio > 1.0

    def test_solo_flexion_pura_equivale_a_termino_M_al_cuadrado(self):
        # Vu=0 -> ratio = (Mu/(phi_b*Mnxo))^2 exactamente.
        perfil, Mnxo, Vn = self._base()
        Mu = 0.5 * PHI_B_ALA_RIGIDIZADA * Mnxo
        rv = verificar_interaccion_flexion_corte(perfil, "superior", Mu=Mu, Vu=0.0)
        assert rv.ratio == pytest.approx(0.5 ** 2, rel=1e-9)

    def test_signo_de_Mu_Vu_no_afecta_ratio(self):
        perfil, Mnxo, Vn = self._base()
        rv_pos = verificar_interaccion_flexion_corte(perfil, "superior", Mu=1.0, Vu=1.0)
        rv_neg = verificar_interaccion_flexion_corte(perfil, "superior", Mu=-1.0, Vu=-1.0)
        assert rv_pos.ratio == pytest.approx(rv_neg.ratio)

    def test_campos_de_trazabilidad(self):
        perfil, Mnxo, Vn = self._base()
        rv = verificar_interaccion_flexion_corte(perfil, "superior", Mu=1.0, Vu=1.0)
        assert rv.articulo == "CIRSOC 303 C.3.3-1"
        assert rv.plano == "MAYORADA"


class TestInteraccionFlexionAplastamiento:
    def _base(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        Mnxo = resistencia_nominal_flexion(perfil, "superior")
        N = 5.0
        Pn = resistencia_nominal_aplastamiento(perfil, N, "unida", "un_ala", "extrema")
        phi_w = TABLA_C33_PERFIL_C[("unida", "un_ala", "extrema")].phi_w
        return perfil, Mnxo, phi_w * Pn

    def test_verifica_cuando_ambos_bajos(self):
        perfil, Mnxo, Pd = self._base()
        Mu = 0.1 * PHI_B_ALA_RIGIDIZADA * Mnxo
        Pu = 0.1 * Pd
        rv = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu, Pu, Pd)
        assert rv.verifica
        esperado = (1.07 * 0.1 + 0.1) / 1.42
        assert rv.ratio == pytest.approx(esperado, rel=1e-9)

    def test_no_verifica_cuando_suma_supera_142(self):
        perfil, Mnxo, Pd = self._base()
        Mu = 0.9 * PHI_B_ALA_RIGIDIZADA * Mnxo
        Pu = 0.9 * Pd
        rv = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu, Pu, Pd)
        assert not rv.verifica

    def test_solo_aplastamiento_puro_termino_P_con_coeficiente_107(self):
        perfil, Mnxo, Pd = self._base()
        Pu = 0.4 * Pd
        rv = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu=0.0, Pu=Pu, Pd=Pd)
        assert rv.ratio == pytest.approx((1.07 * 0.4) / 1.42, rel=1e-9)

    def test_signo_de_Mu_Pu_no_afecta_ratio(self):
        perfil, Mnxo, Pd = self._base()
        rv_pos = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu=1.0, Pu=1.0, Pd=Pd)
        rv_neg = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu=-1.0, Pu=-1.0, Pd=Pd)
        assert rv_pos.ratio == pytest.approx(rv_neg.ratio)

    def test_campos_de_trazabilidad(self):
        perfil, Mnxo, Pd = self._base()
        rv = verificar_interaccion_flexion_aplastamiento(perfil, "superior", Mu=1.0, Pu=1.0, Pd=Pd)
        assert rv.articulo == "CIRSOC 303 C.3.5-1"
        assert rv.plano == "MAYORADA"


class TestInteraccionBiaxial:
    def _base(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        Mnx = resistencia_nominal_flexion(perfil, "superior")
        Mny = min(resistencia_nominal_flexion_debil(perfil, lado) for lado in ("izquierda", "derecha"))
        return perfil, Mnx, Mny

    def test_verifica_cuando_ambos_bajos(self):
        perfil, Mnx, Mny = self._base()
        Mux = 0.3 * PHI_B_ALA_RIGIDIZADA * Mnx
        Muy = 0.3 * PHI_B_ALA_RIGIDIZADA * Mny
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux, Muy)
        assert rv.verifica
        assert rv.ratio == pytest.approx(0.3 + 0.3, rel=1e-9)

    def test_no_verifica_cuando_suma_supera_1(self):
        perfil, Mnx, Mny = self._base()
        Mux = 0.7 * PHI_B_ALA_RIGIDIZADA * Mnx
        Muy = 0.7 * PHI_B_ALA_RIGIDIZADA * Mny
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux, Muy)
        assert not rv.verifica

    def test_solo_flexion_debil_termino_x_nulo(self):
        perfil, Mnx, Mny = self._base()
        Muy = 0.4 * PHI_B_ALA_RIGIDIZADA * Mny
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux=0.0, Muy=Muy)
        assert rv.ratio == pytest.approx(0.4, rel=1e-9)

    def test_signo_de_Mux_Muy_no_afecta_ratio(self):
        perfil, Mnx, Mny = self._base()
        rv_pos = verificar_interaccion_biaxial(perfil, "superior", Mux=1.0, Muy=1.0)
        rv_neg = verificar_interaccion_biaxial(perfil, "superior", Mux=-1.0, Muy=-1.0)
        assert rv_pos.ratio == pytest.approx(rv_neg.ratio)

    def test_campos_de_trazabilidad(self):
        perfil, Mnx, Mny = self._base()
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux=1.0, Muy=1.0)
        assert rv.articulo == "CIRSOC 303 C.5.2.1-1 (Pu=0)"
        assert rv.plano == "MAYORADA"

    def test_notas_advierte_que_eje_debil_no_es_normativo(self):
        """El ancho efectivo del eje débil es una extensión de ingeniería
        propia, no CIRSOC 303 literal: tiene que decirlo la memoria."""
        perfil, Mnx, Mny = self._base()
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux=1.0, Muy=1.0)
        assert "extensión de los artículos B.2 y B.3" in rv.notas
        assert lado_debil_critico(perfil) in rv.notas


class TestBiaxialConPandeoLateralTorsional:
    """C.5.2.1: Mnx sale de C.3.1 completo — si el pandeo lateral-torsional
    da una resistencia de diseño menor que φb·Mnx de C.3.1.1, gobierna esa."""

    def _base(self):
        perfil = _perfil_c(200, 60, 20, 1.6)
        return perfil, PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion(perfil, "superior")

    def test_ltb_menor_gobierna(self):
        perfil, Mdx = self._base()
        Mux = 0.4 * Mdx
        rv = verificar_interaccion_biaxial(perfil, "superior", Mux=Mux, Muy=0.0,
                                           Mdx_ltb=0.5 * Mdx, articulo_ltb="CIRSOC 303 C.3.1.2.1")
        assert rv.ratio == pytest.approx(0.8)
        assert "C.3.1.2.1" in rv.notas

    def test_ltb_mayor_no_cambia_nada(self):
        perfil, Mdx = self._base()
        Mux = 0.4 * Mdx
        sin = verificar_interaccion_biaxial(perfil, "superior", Mux=Mux, Muy=0.0)
        con = verificar_interaccion_biaxial(perfil, "superior", Mux=Mux, Muy=0.0, Mdx_ltb=2.0 * Mdx)
        assert con.ratio == pytest.approx(sin.ratio) == pytest.approx(0.4)
