"""
Tests de `ingrocz/entrada.py` — traducción del "caso" (dict plano, lo que se
guarda en un proyecto) a las dataclasses del motor de cálculo.
"""
from __future__ import annotations

import math

import pytest

from ingrocz.dominio import GeometriaPortico, OpcionesCombinacion, PerfilCZ, TipoArmado
from ingrocz.entrada import (
    calcular_caso,
    caso_por_defecto,
    construir_entrada,
    entero,
    numero,
    numero_opcional,
    opciones_de_caso,
    solapes_automaticos,
)
from ingrocz.main import ConfiguracionCorrea


def test_caso_por_defecto_tiene_las_5_secciones():
    caso = caso_por_defecto()
    assert set(caso.keys()) == {"perfil", "geometria", "hipotesis", "opciones", "configuracion"}


def test_construir_entrada_caso_por_defecto():
    entrada = construir_entrada(caso_por_defecto())
    assert isinstance(entrada.perfil, PerfilCZ)
    assert isinstance(entrada.geo, GeometriaPortico)
    assert isinstance(entrada.config, ConfiguracionCorrea)
    assert len(entrada.hipotesis) == 3
    assert entrada.perfil_intermedio is None
    assert entrada.geo.solapes == []


@pytest.mark.parametrize("tipo", ["cubierta", "lateral", "frente_posterior", "entrepiso"])
def test_los_casos_por_defecto_verifican(tipo):
    """Una correa nueva arranca con un ejemplo que cumple."""
    assert all(r.verifica_global for r in calcular_caso(caso_por_defecto(tipo)).values())


def test_caso_por_defecto_por_tipo():
    lateral = construir_entrada(caso_por_defecto("lateral")).geo
    assert lateral.correa_lateral and lateral.pendiente_grados == 0.0
    cubierta = construir_entrada(caso_por_defecto("cubierta")).geo
    assert not cubierta.correa_lateral and cubierta.pendiente_grados > 0.0


def test_cada_caso_por_defecto_es_una_copia():
    caso_por_defecto()["geometria"]["n_tillas"] = 99
    assert caso_por_defecto()["geometria"]["n_tillas"] != 99


def test_correa_de_entrepiso_es_horizontal_y_no_lateral():
    """Aunque el caso traiga pendiente o la marca de lateral de cuando era de otro tipo."""
    caso = caso_por_defecto("entrepiso")
    caso["geometria"].update(pendiente_grados=15.0, correa_lateral=True)
    geo = construir_entrada(caso).geo
    assert geo.pendiente_grados == 0.0 and not geo.correa_lateral


def test_lo_que_no_se_usa_no_se_valida():
    """Un dato mal cargado en un campo que no interviene no impide calcular."""
    caso = caso_por_defecto()
    caso["geometria"].update(longitud_solape_m="xx", t_intermedio_mm="")     # correa simple: sin empalme
    caso["perfil"].update(H_mm="", armado_separacion_almas_mm="zz")          # perfil de catálogo, simple
    caso["configuracion"]["apoyo_N_cm"] = ""                                 # sin verificar el apoyo
    assert construir_entrada(caso).calcular()


def test_caso_guardado_por_una_version_anterior():
    """Sin las claves que se agregaron después, valen los valores de entonces."""
    caso = caso_por_defecto()
    for seccion, clave in (("perfil", "armado_tipo"), ("perfil", "armado_separacion_almas_mm"),
                           ("geometria", "usar_t_intermedio"), ("geometria", "correa_lateral"),
                           ("configuracion", "denominador_flecha"), ("configuracion", "ltb_Cb_calculado")):
        del caso[seccion][clave]
    del caso["opciones"]
    entrada = construir_entrada(caso)
    assert entrada.armado.tipo is TipoArmado.SIMPLE and entrada.config.denominador_flecha is None
    assert entrada.calcular()


def test_limite_de_flecha_propio():
    caso = caso_por_defecto()
    normal = calcular_caso(caso)["extremo"].v_flecha
    caso["configuracion"]["denominador_flecha"] = "300"
    estricto = calcular_caso(caso)["extremo"].v_flecha
    assert estricto.demanda == normal.demanda
    assert estricto.capacidad == pytest.approx(caso["geometria"]["separacion_porticos_m"] / 300)


def test_solapes_automaticos_uno_por_apoyo_interior():
    solapes = solapes_automaticos(n_luces=4, longitud_m=0.6)
    assert [s.apoyo_id for s in solapes] == [1, 2, 3]
    assert all(s.longitud == 0.6 for s in solapes)


def test_solapes_automaticos_longitud_cero_no_genera_solapes():
    assert solapes_automaticos(n_luces=4, longitud_m=0.0) == []


def test_lectura_de_numeros():
    assert numero("3,5", "x") == numero(" 3.5 ", "x") == numero(3.5, "x") == 3.5
    assert numero_opcional("", "x") is None and numero_opcional(None, "x") is None
    assert numero_opcional("3.5", "x") == 3.5
    assert entero("4", "x") == entero(4.0, "x") == 4


@pytest.mark.parametrize("malo", ["", "abc", None, "nan", "inf", math.nan, -math.inf])
def test_lo_que_no_es_un_numero_se_rechaza_diciendo_cual_es(malo):
    with pytest.raises(ValueError, match="Luz entre pórticos"):
        numero(malo, "Luz entre pórticos")


def test_una_cantidad_no_admite_decimales():
    with pytest.raises(ValueError, match="Cantidad de tillas.*entero"):
        entero("1,5", "Cantidad de tillas")


def test_el_empalme_se_verifica_solo_si_lo_hay():
    caso = caso_por_defecto()
    caso["geometria"]["condicion_apoyo"] = "continua"
    caso["geometria"]["n_luces"] = 3
    caso["geometria"]["longitud_solape_m"] = 0.0
    assert set(calcular_caso(caso)) == {"extremo"}

    caso["geometria"]["longitud_solape_m"] = 0.6
    assert set(calcular_caso(caso)) == {"con_empalme", "sin_empalme"}


def test_construir_entrada_perfil_manual():
    caso = caso_por_defecto()
    caso["perfil"]["modo"] = "manual"
    caso["perfil"]["tipo"] = "Z"
    caso["perfil"]["H_mm"] = 200.0
    caso["perfil"]["B_mm"] = 75.0
    caso["perfil"]["D_mm"] = 20.0
    caso["perfil"]["t_mm"] = 2.0
    caso["perfil"]["R_mm"] = 3.0
    caso["geometria"]["n_luces"] = 2   # Z: siempre continua (>= 2 luces)

    perfil = construir_entrada(caso).perfil
    assert perfil.tipo == "Z"
    assert perfil.H == 20.0   # mm -> cm
    assert perfil.B == 7.5


def test_z_siempre_continua_con_empalme_20_por_ciento():
    """Correas Z: condición 'continua' y empalme total = 20% de la luz en
    cada apoyo interno (10% a cada lado), ignorando lo que traiga el caso."""
    caso = caso_por_defecto()
    caso["perfil"]["modo"] = "manual"
    caso["perfil"]["tipo"] = "Z"
    caso["geometria"].update({"condicion_apoyo": "simple", "n_luces": 3,
                              "separacion_porticos_m": 6.0, "longitud_solape_m": 0.0,
                              "usar_t_intermedio": True})
    entrada = construir_entrada(caso)
    geo = entrada.geo
    assert geo.condicion_apoyo == "continua"
    assert [s.apoyo_id for s in geo.solapes] == [1, 2]
    assert all(abs(s.longitud - 1.2) < 1e-9 for s in geo.solapes)
    assert set(entrada.calcular()) == {"con_empalme", "sin_empalme"}
    assert entrada.perfil_intermedio is None


def test_c_no_se_fuerza_continua():
    geo = construir_entrada(caso_por_defecto()).geo
    assert geo.condicion_apoyo == "simple"
    assert geo.solapes == []


def test_factor_de_viento_se_lee_del_caso_y_los_demas_factores_son_fijos():
    caso = caso_por_defecto()
    assert opciones_de_caso(caso).factor_viento == 1.6          # default: W de servicio
    caso["opciones"] = {"f1": 1.0, "f2": 1.0, "factor_viento": 1.0, "incluir_industrial": True}
    op = opciones_de_caso(caso)
    assert op.factor_viento == 1.0                              # W último (CIRSOC 102-25)
    assert (op.f1, op.f2, op.incluir_industrial) == (0.5, 0.2, False)
    del caso["opciones"]["factor_viento"]                       # caso guardado antes de la opción
    assert opciones_de_caso(caso).factor_viento == 1.6
    caso["opciones"]["factor_viento"] = "1,5"                   # coma decimal
    assert opciones_de_caso(caso).factor_viento == 1.5


def test_factor_de_viento_invalido_se_rechaza_con_mensaje():
    caso = caso_por_defecto()
    for malo in (0.0, 2.2, "abc", 1.3):
        caso["opciones"] = {"factor_viento": malo}
        with pytest.raises(ValueError, match="iento"):
            opciones_de_caso(caso)


def test_ltb_y_opciones_fijas_ignoran_el_caso():
    caso = caso_por_defecto()
    caso["opciones"] = {"f1": 1.0, "f2": 1.0, "factor_viento": 1.6, "incluir_industrial": True}
    caso["configuracion"].update({
        "ltb_gravedad_metodo": "general", "ltb_gravedad_separacion_tornillos_cm": 99.0,
        "ltb_gravedad_Cb": 1.7, "ltb_succion_metodo": "factor_R",
        "ltb_succion_Ly_cm": 50.0, "ltb_succion_Cb": 1.3,
    })
    entrada = construir_entrada(caso)
    assert entrada.opciones == OpcionesCombinacion()
    g, s = entrada.config.ltb_gravedad, entrada.config.ltb_succion
    assert (g.metodo, g.separacion_tornillos_cm, g.Cb) == ("abulonada", 30.0, 1.0)
    assert (s.metodo, s.Ly_cm, s.Lt_cm, s.Cb) == ("general", None, None, 1.0)


def test_Cb_calculado_opcional_y_compatible_con_casos_viejos():
    caso = caso_por_defecto()
    assert construir_entrada(caso).config.ltb_succion.Cb_calculado is False
    caso["configuracion"]["ltb_Cb_calculado"] = True
    assert construir_entrada(caso).config.ltb_succion.Cb_calculado is True
    del caso["configuracion"]["ltb_Cb_calculado"]          # caso guardado antes de la opción
    assert construir_entrada(caso).config.ltb_succion.Cb_calculado is False
