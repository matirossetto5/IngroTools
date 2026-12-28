"""
Tests de verif_corte.py (CIRSOC 303 C.3.2.1).
"""
import math
from dataclasses import replace

import pytest

from ingrocz.dominio import Acero, ConfiguracionArmado, PerfilCZ, TipoArmado
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.materiales import F_24
from ingrocz.seccion_calculo import SeccionCalculo
from ingrocz.verif_corte import (
    altura_plana_alma, tension_nominal_corte, resistencia_nominal_corte,
    verificar_corte, KV_ALMA_NO_RIGIDIZADA, PHI_V,
)

ACERO = Acero(Fy=25.0, Fu=37.0)  # kN/cm² (=250 MPa)


def _perfil(H, B, D, t, R=0.4):
    return PerfilCZ(tipo="C", H=H, B=B, D=D, t=t, R=R, acero=ACERO)


class TestAlturaPlanaAlma:
    def test_formula_B11(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        h = altura_plana_alma(perfil)
        assert h == pytest.approx(20.0 - 2 * (0.4 + 0.16))


class TestTensionNominalCorte:
    def test_alma_robusta_rango_a_Fv_06Fy(self):
        # h/t bajo (alma gruesa/corta) -> rango (a): Fv = 0,60 Fy
        perfil = _perfil(H=10.0, B=6.0, D=2.0, t=1.0, R=0.4)
        h = altura_plana_alma(perfil)
        limite1 = math.sqrt(KV_ALMA_NO_RIGIDIZADA * ACERO.E / ACERO.Fy)
        assert h / perfil.t <= limite1   # confirma que cae en rango (a)
        Fv = tension_nominal_corte(perfil)
        assert Fv == pytest.approx(0.60 * ACERO.Fy)

    def test_alma_esbelta_rango_c_pandeo_elastico(self):
        # h/t alto (alma delgada y alta) -> rango (c): Fv = 0,904 kv E /(h/t)^2
        perfil = _perfil(H=40.0, B=6.0, D=2.0, t=0.06, R=0.1)
        h = altura_plana_alma(perfil)
        esbeltez = h / perfil.t
        limite1 = math.sqrt(KV_ALMA_NO_RIGIDIZADA * ACERO.E / ACERO.Fy)
        limite2 = 1.51 * limite1
        assert esbeltez > limite2   # confirma que cae en rango (c)
        Fv = tension_nominal_corte(perfil)
        esperado = 0.904 * KV_ALMA_NO_RIGIDIZADA * ACERO.E / esbeltez ** 2
        assert Fv == pytest.approx(esperado)

    def test_continuidad_en_el_limite1(self):
        # En h/t = límite1, las fórmulas (a) y (b) deben coincidir (Fv
        # continua, sin salto). Se arma un perfil con esa esbeltez exacta.
        Fy, E, kv, t = ACERO.Fy, ACERO.E, KV_ALMA_NO_RIGIDIZADA, 0.5
        limite1 = math.sqrt(kv * E / Fy)
        h = limite1 * t
        perfil = _perfil(H=h + 2 * (0.1 + t), B=6.0, D=2.0, t=t, R=0.1)
        assert altura_plana_alma(perfil) / t == pytest.approx(limite1, rel=1e-9)
        Fv = tension_nominal_corte(perfil)
        assert Fv == pytest.approx(0.60 * Fy, rel=1e-6)

    def test_continuidad_en_el_limite2(self):
        # Las constantes publicadas (0,60 / 0,904 / 1,51) están redondeadas
        # (0,904 ≈ π²/(12·(1-μ²)) con μ=0,3), así que el reglamento NO
        # empalma perfectamente en x=límite2 — hay un salto de ~0,2%, algo
        # ya documentado en la bibliografía AISI de origen. Se verifica que
        # el salto sea chico (no un error de fórmula), no que sea nulo.
        Fy, E, kv, t = ACERO.Fy, ACERO.E, KV_ALMA_NO_RIGIDIZADA, 0.5
        limite2 = 1.51 * math.sqrt(kv * E / Fy)
        h = limite2 * t
        perfil = _perfil(H=h + 2 * (0.1 + t), B=6.0, D=2.0, t=t, R=0.1)
        Fv_b = 0.60 * math.sqrt(kv * E * Fy) / limite2
        Fv_c = 0.904 * kv * E / limite2 ** 2
        assert Fv_b == pytest.approx(Fv_c, rel=5e-3)
        Fv = tension_nominal_corte(perfil)
        assert Fv == pytest.approx(Fv_b, rel=1e-6)

    def test_kv_mayor_aumenta_Fv_en_rango_elastico(self):
        perfil = _perfil(H=40.0, B=6.0, D=2.0, t=0.06, R=0.1)
        Fv_kv_normal = tension_nominal_corte(perfil, kv=KV_ALMA_NO_RIGIDIZADA)
        Fv_kv_mayor = tension_nominal_corte(perfil, kv=KV_ALMA_NO_RIGIDIZADA * 2)
        assert Fv_kv_mayor > Fv_kv_normal


class TestResistenciaNominalCorte:
    def test_Vn_es_Aw_por_Fv(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        h = altura_plana_alma(perfil)
        Aw = h * perfil.t
        Fv = tension_nominal_corte(perfil)
        Vn = resistencia_nominal_corte(perfil)
        assert Vn == pytest.approx(Aw * Fv, rel=1e-12)


class TestVerificarCorte:
    def test_verifica_cuando_Vu_bajo(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        Vn = resistencia_nominal_corte(perfil)
        rv = verificar_corte(perfil, Vu=0.1 * PHI_V * Vn)
        assert rv.verifica
        assert rv.ratio == pytest.approx(0.1, rel=1e-9)

    def test_no_verifica_cuando_Vu_alto(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        Vn = resistencia_nominal_corte(perfil)
        rv = verificar_corte(perfil, Vu=1.5 * PHI_V * Vn)
        assert not rv.verifica
        assert rv.ratio == pytest.approx(1.5, rel=1e-9)

    def test_Vu_negativo_se_toma_en_valor_absoluto(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        rv_pos = verificar_corte(perfil, Vu=3.0)
        rv_neg = verificar_corte(perfil, Vu=-3.0)
        assert rv_pos.ratio == pytest.approx(rv_neg.ratio)

    def test_campos_de_trazabilidad(self):
        perfil = _perfil(H=20.0, B=6.0, D=2.0, t=0.16, R=0.4)
        rv = verificar_corte(perfil, Vu=1.0)
        assert rv.articulo == "CIRSOC 303 C.3.2.1"
        assert rv.plano == "MAYORADA"


class TestVariosPerfiles:
    """Dos almas paralelas resisten el doble que una, con la esbeltez de UNA: con una chapa de
    espesor 2t el alma dejaría de abollarse y daría hasta casi 3 veces más."""

    def test_empalme_y_seccion_armada(self):
        perfil = _perfil(H=24.0, B=8.0, D=2.0, t=0.16, R=0.16)
        Vn = resistencia_nominal_corte(perfil)
        for seccion in (SeccionCalculo(perfil, capas=2),
                        SeccionCalculo(perfil, ConfiguracionArmado(TipoArmado.ESPALDA_ESPALDA)),
                        SeccionCalculo(perfil, ConfiguracionArmado(TipoArmado.TUBO))):
            assert resistencia_nominal_corte(seccion) == pytest.approx(2.0 * Vn)
        assert resistencia_nominal_corte(replace(perfil, t=0.32)) > 2.5 * 2.0 * Vn


class TestCorteEjeDebil:
    """Corte paralelo a las alas: lo resisten las dos alas (C.3.2.1 aplicado
    a cada una con su ancho plano), no el alma."""

    def test_vn_es_la_suma_de_las_dos_alas(self):
        from ingrocz.geometria_seccion import anchos_planos
        from ingrocz.verif_corte import resistencia_nominal_corte_debil
        perfil = CATALOGO_C[92].a_perfil_cz(F_24)
        b = anchos_planos(perfil)["ala"]
        # ala compacta (b/t chico): Fv = 0,6·Fy en cada una
        assert b / perfil.t < (KV_ALMA_NO_RIGIDIZADA * perfil.acero.E / perfil.acero.Fy) ** 0.5
        assert resistencia_nominal_corte_debil(perfil) == pytest.approx(2 * b * perfil.t * 0.6 * perfil.acero.Fy)

    def test_z_anidable_usa_el_ancho_de_cada_ala(self):
        from ingrocz.geometria_seccion import anchos_planos
        from ingrocz.verif_corte import resistencia_nominal_corte_debil
        perfil = CATALOGO_Z[0].a_perfil_cz(F_24)
        a = anchos_planos(perfil)
        assert a["ala"] != a["ala2"]
        assert resistencia_nominal_corte_debil(perfil) == pytest.approx(
            (a["ala"] + a["ala2"]) * perfil.t * 0.6 * perfil.acero.Fy)

    def test_verificacion_debil_lleva_la_advertencia(self):
        from ingrocz.verif_corte import verificar_corte_debil
        rv = verificar_corte_debil(CATALOGO_C[92].a_perfil_cz(F_24), Vu=1.0)
        assert rv.verifica and "alas" in rv.articulo and "extensión" in rv.notas
