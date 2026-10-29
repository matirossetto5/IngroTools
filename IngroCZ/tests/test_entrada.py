"""
Tests de `ingrocz/entrada.py` — traducción del "caso" (dict plano) a las
dataclasses del motor de cálculo, SIN pasar por Tkinter (Fase D: antes
`app.py` no tenía tests directos; esta lógica vive en `entrada.py`
precisamente para poder probarla sin arrastrar la GUI).
"""
from __future__ import annotations

from ingrocz.dominio import GeometriaPortico, PerfilCZ, OpcionesCombinacion
from ingrocz.entrada import (
    caso_por_defecto, caso_por_defecto_para_tipo, entrada_comun,
    construir_entrada, solapes_automaticos, f_opt,
)
from ingrocz.main import ConfiguracionCorrea


def test_caso_por_defecto_tiene_las_5_secciones():
    caso = caso_por_defecto()
    assert set(caso.keys()) == {"perfil", "geometria", "hipotesis", "opciones", "configuracion"}


def test_construir_entrada_caso_por_defecto():
    perfil, geo, hipotesis, opciones, config, perfil_intermedio, verificar_empalme, armado = \
        construir_entrada(caso_por_defecto())
    assert isinstance(perfil, PerfilCZ)
    assert isinstance(geo, GeometriaPortico)
    assert isinstance(config, ConfiguracionCorrea)
    assert len(hipotesis) == 3
    assert perfil_intermedio is None
    assert verificar_empalme is False


def test_entrada_comun_no_requiere_perfil():
    """`entrada_comun` es la parte de `construir_entrada` reusada por la
    propuesta de catálogo, que corre ANTES de tener un perfil elegido."""
    geo, hipotesis, opciones, config = entrada_comun(caso_por_defecto())
    assert isinstance(geo, GeometriaPortico)
    assert len(hipotesis) == 3


def test_caso_por_defecto_para_tipo_lateral_no_proyecta_por_pendiente():
    caso = caso_por_defecto_para_tipo("lateral")
    assert caso["geometria"]["correa_lateral"] is True


def test_caso_por_defecto_para_tipo_cubierta_default():
    caso = caso_por_defecto_para_tipo("cubierta")
    assert caso["geometria"]["correa_lateral"] is False


def test_solapes_automaticos_uno_por_apoyo_interior():
    solapes = solapes_automaticos(n_luces=4, longitud_solape_m=0.6)
    assert [s.apoyo_id for s in solapes] == [1, 2, 3]
    assert all(s.longitud == 0.6 for s in solapes)


def test_solapes_automaticos_longitud_cero_no_genera_solapes():
    assert solapes_automaticos(n_luces=4, longitud_solape_m=0.0) == []


def test_f_opt():
    assert f_opt("") is None
    assert f_opt(None) is None
    assert f_opt("3.5") == 3.5
    assert f_opt(3.5) == 3.5


def test_verificar_empalme_se_activa_solo_automaticamente():
    """`verificar_empalme` ya no es una opción manual (no hay
    `geometria.verificar_empalme` en el caso): se deriva de si hay solape
    configurado (`longitud_solape_m > 0`, ver `entrada.construir_entrada`)."""
    caso = caso_por_defecto()
    caso["geometria"]["condicion_apoyo"] = "continua"
    caso["geometria"]["n_luces"] = 3
    caso["geometria"]["longitud_solape_m"] = 0.0
    *_, verificar_empalme, _ = construir_entrada(caso)
    assert verificar_empalme is False

    caso["geometria"]["longitud_solape_m"] = 0.6
    *_, verificar_empalme, _ = construir_entrada(caso)
    assert verificar_empalme is True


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

    perfil, *_ = construir_entrada(caso)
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
    _, geo, _, _, _, perfil_intermedio, verificar_empalme, _ = construir_entrada(caso)
    assert geo.condicion_apoyo == "continua"
    assert [s.apoyo_id for s in geo.solapes] == [1, 2]
    assert all(abs(s.longitud - 1.2) < 1e-9 for s in geo.solapes)
    assert verificar_empalme is True
    assert perfil_intermedio is None


def test_c_no_se_fuerza_continua():
    _, geo, *_ = construir_entrada(caso_por_defecto())
    assert geo.condicion_apoyo == "simple"
    assert geo.solapes == []


def test_factor_de_viento_se_lee_del_caso_y_los_demas_factores_son_fijos():
    caso = caso_por_defecto()
    assert entrada_comun(caso)[2].factor_viento == 1.6          # default: W de servicio
    caso["opciones"] = {"f1": 1.0, "f2": 1.0, "factor_viento": 1.0, "incluir_industrial": True}
    op = entrada_comun(caso)[2]
    assert op.factor_viento == 1.0                              # W último (CIRSOC 102-25)
    assert (op.f1, op.f2, op.incluir_industrial) == (0.5, 0.2, False)
    del caso["opciones"]["factor_viento"]                       # caso guardado antes de la opción
    assert entrada_comun(caso)[2].factor_viento == 1.6
    caso["opciones"]["factor_viento"] = "1,5"                   # coma decimal
    assert entrada_comun(caso)[2].factor_viento == 1.5


def test_factor_de_viento_invalido_se_rechaza_con_mensaje():
    import pytest
    caso = caso_por_defecto()
    for malo in (0.0, 2.2, "abc", 1.3):
        caso["opciones"] = {"factor_viento": malo}
        with pytest.raises(ValueError, match="iento"):
            entrada_comun(caso)


def test_ltb_y_opciones_fijas_ignoran_el_caso():
    caso = caso_por_defecto()
    caso["opciones"] = {"f1": 1.0, "f2": 1.0, "factor_viento": 1.6, "incluir_industrial": True}
    caso["configuracion"].update({
        "ltb_gravedad_metodo": "general", "ltb_gravedad_separacion_tornillos_cm": 99.0,
        "ltb_gravedad_Cb": 1.7, "ltb_succion_metodo": "factor_R",
        "ltb_succion_Ly_cm": 50.0, "ltb_succion_Cb": 1.3,
    })
    _, _, opciones, config = entrada_comun(caso)
    assert opciones == OpcionesCombinacion()
    g, s = config.ltb_gravedad, config.ltb_succion
    assert (g.metodo, g.separacion_tornillos_cm, g.Cb) == ("abulonada", 30.0, 1.0)
    assert (s.metodo, s.Ly_cm, s.Lt_cm, s.Cb) == ("general", None, None, 1.0)


def test_Cb_calculado_opcional_y_compatible_con_casos_viejos():
    from ingrocz.entrada import caso_por_defecto, entrada_comun
    caso = caso_por_defecto()
    assert entrada_comun(caso)[3].ltb_succion.Cb_calculado is False
    caso["configuracion"]["ltb_Cb_calculado"] = True
    assert entrada_comun(caso)[3].ltb_succion.Cb_calculado is True
    del caso["configuracion"]["ltb_Cb_calculado"]          # caso guardado antes de la opción
    assert entrada_comun(caso)[3].ltb_succion.Cb_calculado is False
