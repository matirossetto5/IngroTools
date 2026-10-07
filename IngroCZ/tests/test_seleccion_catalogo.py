"""Tests de `ingrocz/seleccion_catalogo.py` — propuesta de perfil de catálogo."""

from __future__ import annotations

import pytest

from ingrocz.dominio import HipotesisDeCarga, TipoAccion, OpcionesCombinacion, GeometriaPortico
from ingrocz.materiales import F_24
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.main import ConfiguracionCorrea, ConfigLTBGravedad, ConfigLTBSuccion
from ingrocz.seleccion_catalogo import proponer_perfil_catalogo, ResultadoSeleccionCatalogo

GEO = GeometriaPortico(
    separacion_porticos=6.0, separacion_correas=1.50, n_tillas=1,
    condicion_apoyo="simple", pendiente_grados=10.0,
)

HIPOTESIS = [
    HipotesisDeCarga.desde_ton("Peso propio + cubierta", TipoAccion.D, 0.0150),
    HipotesisDeCarga.desde_ton("Sobrecarga de cubierta", TipoAccion.Lr, 0.0400),
    HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900),
]

CONFIG = ConfiguracionCorrea(
    ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
    ltb_succion=ConfigLTBSuccion(metodo="factor_R"),
)


def _proponer(tipo="C"):
    return proponer_perfil_catalogo(tipo, GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG, F_24)


def test_recorre_todo_el_catalogo_c():
    r = _proponer("C")
    assert isinstance(r, ResultadoSeleccionCatalogo)
    assert len(r.candidatos) == len(CATALOGO_C)


def test_recorre_todo_el_catalogo_z():
    r = _proponer("Z")
    assert len(r.candidatos) == len(CATALOGO_Z)


def test_candidatos_ordenados_por_area_ascendente():
    r = _proponer("C")
    areas = [c.area for c in r.candidatos]
    assert areas == sorted(areas)


def test_propuesta_es_la_de_menor_area_que_verifica():
    r = _proponer("C")
    propuesta = r.propuesta
    assert propuesta is not None
    assert propuesta.verifica
    # ningún candidato de área MENOR a la propuesta puede verificar
    # (si lo hiciera, sería él la propuesta, no este)
    for c in r.candidatos:
        if c.area < propuesta.area:
            assert not c.verifica


def test_ningun_candidato_desaparece_por_error():
    """Todo perfil del catálogo aparece en la lista, aunque `calcular_correa`
    haya fallado para él (queda con `error` seteado y `verifica=False`)."""
    r = _proponer("C")
    for c in r.candidatos:
        if c.reporte is None:
            assert c.error is not None
            assert not c.verifica


def test_tipo_invalido_lanza_valueerror():
    with pytest.raises(ValueError):
        _proponer("X")


def test_propuesta_none_si_nada_verifica():
    """Con una correa de luz absurdamente grande, ningún perfil del
    catálogo debería verificar -> `propuesta` es `None`, no explota."""
    geo_imposible = GeometriaPortico(
        separacion_porticos=30.0, separacion_correas=1.50, n_tillas=1,
        condicion_apoyo="simple", pendiente_grados=10.0,
    )
    r = proponer_perfil_catalogo("C", geo_imposible, HIPOTESIS, OpcionesCombinacion(), CONFIG, F_24)
    assert r.propuesta is None


def test_falla_esperada_se_muestra_en_el_candidato(monkeypatch):
    import ingrocz.seleccion_catalogo as sc

    def falla(perfil, *a, **k):
        raise ValueError("sección fuera de rango")

    monkeypatch.setattr(sc, "calcular_correa", falla)
    r = _proponer("C")
    assert all(c.reporte is None and c.error == "sección fuera de rango" for c in r.candidatos)


def test_bug_interno_se_loguea_y_se_distingue_del_error_esperado(monkeypatch, caplog):
    import logging

    import ingrocz.seleccion_catalogo as sc

    def bug(perfil, *a, **k):
        raise TypeError("'NoneType' object is not subscriptable")

    monkeypatch.setattr(sc, "calcular_correa", bug)
    with caplog.at_level(logging.ERROR, logger="ingrocz.seleccion_catalogo"):
        r = _proponer("C")
    assert all(c.error.startswith("Error interno (TypeError)") for c in r.candidatos)
    assert len(caplog.records) == len(r.candidatos)      # cada bug queda en el log
