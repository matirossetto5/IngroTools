"""
Tests de `ingrocz/entrada.py` — traducción del "caso" (dict plano) a las
dataclasses del motor de cálculo, SIN pasar por Tkinter (Fase D: antes
`app.py` no tenía tests directos; esta lógica vive en `entrada.py`
precisamente para poder probarla sin arrastrar la GUI).
"""
from __future__ import annotations

from ingrocz.dominio import GeometriaPortico, PerfilCZ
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

    perfil, *_ = construir_entrada(caso)
    assert perfil.tipo == "Z"
    assert perfil.H == 20.0   # mm -> cm
    assert perfil.B == 7.5
