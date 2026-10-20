"""Tests de `ingrocz/seleccion_catalogo.py` — propuesta de perfil de catálogo."""

from __future__ import annotations

import pytest

from ingrocz.dominio import (
    HipotesisDeCarga, TipoAccion, OpcionesCombinacion, GeometriaPortico, Solape,
    ConfiguracionArmado, TipoArmado,
)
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


GEO_Z = GeometriaPortico(
    separacion_porticos=6.0, separacion_correas=1.50, n_tillas=1,
    condicion_apoyo="continua", n_luces=3, pendiente_grados=10.0,
    solapes=[Solape(1, 1.2), Solape(2, 1.2)],
)
CONFIG_GENERAL = ConfiguracionCorrea(
    ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
    ltb_succion=ConfigLTBSuccion(metodo="general"),
)


def test_con_solapes_usa_el_mismo_calculo_que_el_boton_calcular():
    """Con empalme, cada candidato se verifica igual que en la interfaz
    (tramo con y sin empalme) y se guarda el reporte del tramo más exigido."""
    from ingrocz.main import calcular_correa_verificacion_empalmes
    r = proponer_perfil_catalogo("Z", GEO_Z, HIPOTESIS, OpcionesCombinacion(), CONFIG_GENERAL, F_24)
    for c in r.candidatos[:8]:
        perfil = next(e for e in CATALOGO_Z if e.nombre == c.nombre).a_perfil_cz(F_24)
        emp = calcular_correa_verificacion_empalmes(
            perfil, GEO_Z, HIPOTESIS, OpcionesCombinacion(), CONFIG_GENERAL)
        assert c.verifica == emp.verifica_global
        assert c.reporte.ratio_max_global == pytest.approx(
            max(emp.con_empalme.ratio_max_global, emp.sin_empalme.ratio_max_global))


def test_armado_con_empalme_se_rechaza_igual_que_en_la_interfaz():
    with pytest.raises(ValueError, match="ARMADA"):
        proponer_perfil_catalogo("Z", GEO_Z, HIPOTESIS, OpcionesCombinacion(), CONFIG_GENERAL, F_24,
                                 armado=ConfiguracionArmado(tipo=TipoArmado.ESPALDA_ESPALDA))


def test_armado_espalda_espalda_cuenta_el_area_de_los_dos_perfiles():
    from ingrocz.geometria_seccion import propiedades_brutas
    armado = ConfiguracionArmado(tipo=TipoArmado.ESPALDA_ESPALDA)
    r = proponer_perfil_catalogo("C", GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG_GENERAL, F_24,
                                 armado=armado)
    c = r.candidatos[0]
    perfil = next(e for e in CATALOGO_C if e.nombre == c.nombre).a_perfil_cz(F_24)
    assert c.area == pytest.approx(2 * propiedades_brutas(perfil).area)
    assert all(x.reporte is None or x.reporte.armado == armado for x in r.candidatos)


def test_progreso_se_informa_por_cada_perfil():
    avances = []
    proponer_perfil_catalogo("Z", GEO, HIPOTESIS, OpcionesCombinacion(), CONFIG, F_24,
                             progreso=lambda h, t, n: avances.append((h, t)))
    assert avances[0] == (0, len(CATALOGO_Z))
    assert avances[-1] == (len(CATALOGO_Z), len(CATALOGO_Z))


def test_peso_igual_criterio_que_el_estudio_parametrico():
    """Propuesta y estudio paramétrico calculan el kg/m igual (desarrollo
    exterior × t × ρ, criterio de la planilla de la empresa)."""
    from ingrocz.estudio_correas import PerfilStock
    r = _proponer("Z")
    c = next(x for x in r.candidatos if x.nombre == CATALOGO_Z[5].nombre)
    e = CATALOGO_Z[5]
    stock = PerfilStock("Z", e.D, e.Bi, e.Bj, e.d, e.t)
    assert c.peso_kg_m == pytest.approx(stock.peso_kg_m(7850.0))
