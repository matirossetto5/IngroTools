"""
Tests de verif_flecha.py (servicio — flecha admisible L/xxx).
"""
import pytest

from ingrocz.verif_flecha import (
    DENOMINADOR_CUBIERTA_LATERAL, DENOMINADOR_ENTREPISO,
    denominador_limite, flecha_admisible, verificar_flecha,
)


class TestDenominadorLimite:
    def test_cubierta_y_lateral_dan_150(self):
        assert denominador_limite("cubierta") == DENOMINADOR_CUBIERTA_LATERAL == 150.0
        assert denominador_limite("lateral") == DENOMINADOR_CUBIERTA_LATERAL

    def test_entrepiso_da_300(self):
        assert denominador_limite("entrepiso") == DENOMINADOR_ENTREPISO == 300.0

    def test_tipo_invalido_lanza_valueerror(self):
        with pytest.raises(ValueError):
            denominador_limite("techo")

    def test_denominador_propio_reemplaza_al_del_uso(self):
        assert denominador_limite("cubierta", 200.0) == 200.0
        r = verificar_flecha(6.0, 0.03, "cubierta", denominador=200.0)
        assert r.capacidad == pytest.approx(0.03) and r.ratio == pytest.approx(1.0)
        assert "L/200" in r.notas and "indicado por el usuario" in r.notas

    @pytest.mark.parametrize("malo", [0.0, -150.0, 5.0, 1e6])
    def test_denominador_propio_sin_sentido_se_rechaza(self, malo):
        with pytest.raises(ValueError, match="entre 50 y 2000"):
            denominador_limite("cubierta", malo)


class TestFlechaAdmisible:
    def test_formula_L_sobre_denominador(self):
        L = 6.0
        assert flecha_admisible(L, "cubierta") == pytest.approx(6.0 / 150.0)
        assert flecha_admisible(L, "entrepiso") == pytest.approx(6.0 / 300.0)

    def test_entrepiso_es_mas_estricto_que_cubierta(self):
        L = 6.0
        assert flecha_admisible(L, "entrepiso") < flecha_admisible(L, "cubierta")


class TestVerificarFlecha:
    def test_flecha_menor_que_admisible_verifica(self):
        L = 6.0
        admisible = flecha_admisible(L, "cubierta")
        r = verificar_flecha(L, flecha_max=admisible * 0.5, tipo_elemento="cubierta")
        assert r.verifica
        assert r.ratio == pytest.approx(0.5, rel=1e-9)
        assert r.plano == "SERVICIO"

    def test_flecha_mayor_que_admisible_no_verifica(self):
        L = 6.0
        admisible = flecha_admisible(L, "cubierta")
        r = verificar_flecha(L, flecha_max=admisible * 1.5, tipo_elemento="cubierta")
        assert not r.verifica
        assert r.ratio == pytest.approx(1.5, rel=1e-9)

    def test_flecha_negativa_se_toma_en_valor_absoluto(self):
        L = 6.0
        admisible = flecha_admisible(L, "cubierta")
        r_pos = verificar_flecha(L, flecha_max=admisible * 0.5, tipo_elemento="cubierta")
        r_neg = verificar_flecha(L, flecha_max=-admisible * 0.5, tipo_elemento="cubierta")
        assert r_pos.ratio == pytest.approx(r_neg.ratio)
        assert r_neg.demanda == pytest.approx(admisible * 0.5)

    def test_ratio_exacto_en_el_limite_verifica(self):
        L = 6.0
        admisible = flecha_admisible(L, "entrepiso")
        r = verificar_flecha(L, flecha_max=admisible, tipo_elemento="entrepiso")
        assert r.ratio == pytest.approx(1.0)
        assert r.verifica

    def test_mismo_L_y_flecha_da_ratio_distinto_segun_tipo_elemento(self):
        L, flecha = 6.0, 0.03
        r_cubierta = verificar_flecha(L, flecha, "cubierta")
        r_entrepiso = verificar_flecha(L, flecha, "entrepiso")
        assert r_entrepiso.ratio > r_cubierta.ratio

    def test_articulo_aclara_que_no_es_limite_de_resistencia_cirsoc(self):
        r = verificar_flecha(6.0, 0.02, "cubierta")
        assert "no CIRSOC 303" in r.articulo
