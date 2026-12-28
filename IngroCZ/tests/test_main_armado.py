"""
Tests del orquestador `ingrocz/main.py` para la sección ARMADA
"espalda con espalda" (`ConfiguracionArmado(tipo=TipoArmado.ESPALDA_ESPALDA)`).

Estrategia: reusa el mismo perfil/geometría/hipótesis de `test_main.py`
(caso ya validado para el perfil SIMPLE) y verifica que:
  1. El camino ARMADO corre de punta a punta sin excepciones y produce un
     `ReporteCorrea` completo.
  2. Las propiedades de sección (bruta) dan exactamente el doble que el
     caso simple con el mismo perfil — ver `test_geometria_espalda_espalda.py`
     para la prueba de esa propiedad a nivel de `geometria_seccion.py`.
  3. El método `factor_R` (C.3.1.3) se rechaza en una sección armada: los
     valores de R son empíricos, para un perfil C o Z solo.
"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from ingrocz.dominio import (
    HipotesisDeCarga, TipoAccion, OpcionesCombinacion, GeometriaPortico,
    ConfiguracionArmado, TipoArmado,
)
from ingrocz.materiales import F_24
from ingrocz.catalogo import CATALOGO_C
from ingrocz.main import calcular_correa, ConfiguracionCorrea, ConfigLTBGravedad, ConfigLTBSuccion

PERFIL = CATALOGO_C[92].a_perfil_cz(F_24)   # C 180x100x30x2.5, mismo caso de test_main.py

GEO = GeometriaPortico(
    separacion_porticos=6.0, separacion_correas=1.50, n_tillas=1,
    condicion_apoyo="simple", pendiente_grados=10.0,
)

HIPOTESIS = [
    HipotesisDeCarga.desde_ton("Peso propio + cubierta", TipoAccion.D, 0.0150),
    HipotesisDeCarga.desde_ton("Sobrecarga de cubierta", TipoAccion.Lr, 0.0400),
    HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900),
]

# Ambos artículos de LTB en 'general' — 'factor_R'/'abulonada' del perfil
# simple asumen detalle constructivo (tornillos, tabla C.3-1).
CONFIG_ARMADA = ConfiguracionCorrea(
    ltb_gravedad=ConfigLTBGravedad(metodo="general"),
    ltb_succion=ConfigLTBSuccion(metodo="general"),
)

ARMADO = ConfiguracionArmado(tipo=TipoArmado.ESPALDA_ESPALDA, separacion_almas=0.0)


def test_reporte_armado_corre_sin_excepciones():
    r = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    assert r.armado.tipo == TipoArmado.ESPALDA_ESPALDA
    assert len(r.verificaciones_normativas) > 0
    assert r.gobernante in r.verificaciones_normativas


def test_bruta_armada_es_el_doble_de_la_simple():
    r_simple = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA)
    r_armada = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    assert math.isclose(r_armada.bruta.area, 2.0 * r_simple.bruta.area, rel_tol=1e-9)
    assert math.isclose(r_armada.bruta.Ix, 2.0 * r_simple.bruta.Ix, rel_tol=1e-9)
    assert r_armada.armado.tipo == TipoArmado.ESPALDA_ESPALDA
    assert r_simple.armado.tipo == TipoArmado.SIMPLE


def test_armada_verifica_con_mas_holgura_que_simple():
    """Para el MISMO Mu, una sección con el doble de material debe dar un
    ratio demanda/capacidad menor (más holgura) en LTB — sanity check
    cruzado, no una igualdad exacta (las fórmulas de Fe/Fc no son lineales)."""
    r_simple = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA)
    r_armada = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    assert r_armada.v_gravedad.ratio < r_simple.v_gravedad.ratio


def test_advertencia_normativa_presente_en_notas_de_ltb():
    r = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    assert "AISI S100" in r.v_gravedad.notas
    assert "AISI S100" in r.v_succion.notas


@pytest.mark.parametrize("tipo", [TipoArmado.ESPALDA_ESPALDA, TipoArmado.TUBO])
def test_factor_R_no_soportado_para_seccion_armada(tipo):
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="general"),
        ltb_succion=ConfigLTBSuccion(metodo="factor_R"),
    )
    with pytest.raises(ValueError, match="factor R"):
        calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), config, armado=ConfiguracionArmado(tipo))


def test_separar_las_almas_no_empeora_el_eje_debil():
    """Con una planchuela entre los perfiles la sección es más ancha: sube Iy."""
    def reporte(separacion):
        return calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA,
                               armado=ConfiguracionArmado(TipoArmado.ESPALDA_ESPALDA, separacion))
    juntas, separadas = reporte(0.0), reporte(1.0)
    assert separadas.bruta.Iy > juntas.bruta.Iy
    assert separadas.v_flecha_debil.ratio < juntas.v_flecha_debil.ratio


@pytest.mark.parametrize("tipo", [TipoArmado.ESPALDA_ESPALDA, TipoArmado.TUBO])
def test_el_corte_lo_resisten_las_dos_almas(tipo):
    simple = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA)
    armada = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA,
                             armado=ConfiguracionArmado(tipo))
    assert armada.v_corte.demanda == pytest.approx(simple.v_corte.demanda)
    assert armada.v_corte.capacidad == pytest.approx(2.0 * simple.v_corte.capacidad)


# ===========================================================================
#  Sección ARMADA "tubo" (celda CERRADA, dos perfiles C enfrentados por las
#  alas) — ver `dominio.TipoArmado.TUBO`, `geometria_seccion.reflejo_segundo_perfil`
#  y `verif_ltb.ADVERTENCIAS_ARMADO`.
# ===========================================================================
ARMADO_TUBO = ConfiguracionArmado(tipo=TipoArmado.TUBO)


def test_reporte_tubo_corre_sin_excepciones():
    r = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO_TUBO)
    assert r.armado.tipo == TipoArmado.TUBO
    assert len(r.verificaciones_normativas) > 0
    assert r.gobernante in r.verificaciones_normativas


def test_bruta_tubo_es_el_doble_de_la_simple_en_A_e_Ix():
    r_simple = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA)
    r_tubo = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO_TUBO)
    assert math.isclose(r_tubo.bruta.area, 2.0 * r_simple.bruta.area, rel_tol=1e-9)
    assert math.isclose(r_tubo.bruta.Ix, 2.0 * r_simple.bruta.Ix, rel_tol=1e-9)


def test_J_tubo_mucho_mayor_que_espalda_espalda():
    """El J de Bredt (celda cerrada) debe ser órdenes de magnitud mayor que
    el J de St. Venant de la sección abierta espalda-con-espalda con el
    MISMO perfil — es la propiedad física central del armado tubo."""
    r_ee = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    r_tubo = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO_TUBO)
    assert r_tubo.bruta.J > 100.0 * r_ee.bruta.J


def test_tubo_verifica_ltb_con_mucha_mas_holgura_que_espalda_espalda():
    """Consecuencia esperada del J enorme: para el MISMO Mu, el ratio de
    LTB del tubo debe ser menor o igual al de la sección espalda-con-espalda
    (misma cantidad de material, pero mucho más rígida a torsión)."""
    r_ee = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO)
    r_tubo = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO_TUBO)
    # <= con tolerancia: en este caso ambas ya saturan en Fc=Fy (el J de la
    # espalda-con-espalda alcanza para eso con este Mu), así que pueden dar
    # ratios iguales — lo que NO puede pasar es que el tubo dé PEOR (mayor).
    assert r_tubo.v_gravedad.ratio <= r_ee.v_gravedad.ratio + 1e-9
    assert r_tubo.v_succion.ratio <= r_ee.v_succion.ratio + 1e-9


def test_advertencia_tubo_presente_en_notas_de_ltb():
    r = calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA, armado=ARMADO_TUBO)
    assert "AISI S100" in r.v_gravedad.notas
    assert "AISI S100" in r.v_succion.notas


@pytest.mark.parametrize("tipo", [TipoArmado.ESPALDA_ESPALDA, TipoArmado.TUBO])
def test_seccion_armada_solo_con_perfiles_C(tipo):
    with pytest.raises(ValueError, match="perfiles C"):
        calcular_correa(replace(PERFIL, tipo="Z"), GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_ARMADA,
                        armado=ConfiguracionArmado(tipo))
