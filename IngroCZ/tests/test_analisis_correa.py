"""
Tests de la integración cargas.py <-> viga_continua.py (ingrocz/analisis_correa.py).
"""
import pytest

from ingrocz.dominio import (
    GeometriaPortico, HipotesisDeCarga, TipoAccion, TipoCombinacion,
)
from ingrocz.cargas import generar_todas
from ingrocz.analisis_correa import (
    resolver_combinacion_correa, envolvente_correa,
)

L = 6.0
EI_NORMAL = 20000.0 * 100.0
EI_SOLAPE = 2 * EI_NORMAL


def _geo_simple():
    return GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, pendiente_grados=0.0)


def _hipotesis_basicas():
    return [
        HipotesisDeCarga("Peso propio", TipoAccion.D, 0.20, es_valor_lineal=True),
        HipotesisDeCarga("Sobrecarga cubierta", TipoAccion.Lr, 0.50, es_valor_lineal=True),
        HipotesisDeCarga("Viento succión", TipoAccion.W, -0.80, es_valor_lineal=True),
    ]


class TestResolverUnaCombinacion:
    def test_combinacion_D_sola_da_qL2_8(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        serv1 = next(c for c in combos if c.nombre.startswith("Serv-1"))
        r = resolver_combinacion_correa(serv1, geo, EI_NORMAL, EI_SOLAPE)
        assert r.M_max_abs == pytest.approx(serv1.q_fuerte * L ** 2 / 8, rel=1e-9)
        assert r.combinacion is serv1

    def test_flecha_max_es_positiva_con_carga_no_nula(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        serv1 = next(c for c in combos if c.nombre.startswith("Serv-1"))
        r = resolver_combinacion_correa(serv1, geo, EI_NORMAL, EI_SOLAPE)
        assert r.flecha_max > 0


class TestEnvolvente:
    def test_gobernantes_no_mezclan_servicio_y_ultima(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        env = envolvente_correa(combos, geo, EI_NORMAL, EI_SOLAPE)

        assert env.gobernante_momento.combinacion.tipo is TipoCombinacion.ULTIMA
        assert env.gobernante_corte.combinacion.tipo is TipoCombinacion.ULTIMA
        assert env.gobernante_flecha.combinacion.tipo is TipoCombinacion.SERVICIO

    def test_gobernante_momento_es_el_maximo_absoluto_entre_ultimas(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        env = envolvente_correa(combos, geo, EI_NORMAL, EI_SOLAPE)

        ultimas = [r for r in env.resultados if r.combinacion.tipo is TipoCombinacion.ULTIMA]
        assert env.gobernante_momento.M_max_abs == max(r.M_max_abs for r in ultimas)
        assert env.gobernante_corte.V_max_abs == max(r.V_max_abs for r in ultimas)

    def test_gobernante_flecha_es_el_maximo_absoluto_entre_servicio(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        env = envolvente_correa(combos, geo, EI_NORMAL, EI_SOLAPE)

        servicio = [r for r in env.resultados if r.combinacion.tipo is TipoCombinacion.SERVICIO]
        assert env.gobernante_flecha.flecha_max == max(r.flecha_max for r in servicio)

    def test_sin_combinaciones_de_un_tipo_devuelve_none(self):
        geo = _geo_simple()
        combos = generar_todas(_hipotesis_basicas(), geo)
        solo_ultimas = [c for c in combos if c.tipo is TipoCombinacion.ULTIMA]
        env = envolvente_correa(solo_ultimas, geo, EI_NORMAL, EI_SOLAPE)
        assert env.gobernante_flecha is None
        assert env.gobernante_momento is not None

    def test_funciona_con_correa_continua(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=3)
        combos = generar_todas(_hipotesis_basicas(), geo)
        env = envolvente_correa(combos, geo, EI_NORMAL, EI_SOLAPE)
        assert env.gobernante_momento is not None
        assert env.gobernante_corte is not None
        assert env.gobernante_flecha is not None
