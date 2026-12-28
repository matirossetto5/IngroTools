"""Tests de `ingrocz/seleccion_catalogo.py` — propuesta de perfil de catálogo."""

from __future__ import annotations

import copy

import pytest

from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.dominio import TipoArmado
from ingrocz.entrada import EntradaCorrea, calcular_caso, caso_por_defecto, construir_entrada
from ingrocz.seleccion_catalogo import (
    ESPESORES_CATALOGO_MM,
    ResultadoSeleccionCatalogo,
    proponer_espesor_intermedio,
    proponer_perfil_catalogo,
)


def _caso(**geometria):
    caso = caso_por_defecto("cubierta")
    caso["geometria"].update(geometria)
    return caso


@pytest.fixture(scope="module")
def propuesta_c():
    return proponer_perfil_catalogo("C", _caso())


def _proponer(tipo="C"):
    return proponer_perfil_catalogo(tipo, _caso())


def test_recorre_todo_el_catalogo_c(propuesta_c):
    r = propuesta_c
    assert isinstance(r, ResultadoSeleccionCatalogo)
    assert len(r.candidatos) == len(CATALOGO_C)


def test_recorre_todo_el_catalogo_z():
    r = _proponer("Z")
    assert len(r.candidatos) == len(CATALOGO_Z)


def test_candidatos_ordenados_por_area_ascendente(propuesta_c):
    r = propuesta_c
    areas = [c.area for c in r.candidatos]
    assert areas == sorted(areas)


def test_propuesta_es_la_de_menor_area_que_verifica(propuesta_c):
    r = propuesta_c
    propuesta = r.propuesta
    assert propuesta is not None
    assert propuesta.verifica
    # ningún candidato de área MENOR a la propuesta puede verificar
    # (si lo hiciera, sería él la propuesta, no este)
    for c in r.candidatos:
        if c.area < propuesta.area:
            assert not c.verifica


def test_ningun_candidato_desaparece_por_error(propuesta_c):
    """Todo perfil del catálogo aparece en la lista, aunque el cálculo haya
    fallado para él (queda con `error` seteado y `verifica=False`)."""
    for c in propuesta_c.candidatos:
        if c.reporte is None:
            assert c.error is not None
            assert not c.verifica


def test_tipo_invalido_lanza_valueerror():
    with pytest.raises(ValueError):
        _proponer("X")


def test_propuesta_none_si_nada_verifica():
    """Con una correa de luz absurdamente grande, ningún perfil del
    catálogo debería verificar -> `propuesta` es `None`, no explota."""
    r = proponer_perfil_catalogo("C", _caso(separacion_porticos_m=30.0))
    assert r.propuesta is None


def test_falla_esperada_se_muestra_en_el_candidato(monkeypatch):
    def falla(self):
        raise ValueError("sección fuera de rango")

    monkeypatch.setattr(EntradaCorrea, "calcular", falla)
    r = _proponer("C")
    assert all(c.reporte is None and c.error == "sección fuera de rango" for c in r.candidatos)


def test_bug_interno_se_loguea_y_se_distingue_del_error_esperado(monkeypatch, caplog):
    import logging

    def bug(self):
        raise TypeError("'NoneType' object is not subscriptable")

    monkeypatch.setattr(EntradaCorrea, "calcular", bug)
    with caplog.at_level(logging.ERROR, logger="ingrocz.seleccion_catalogo"):
        r = _proponer("C")
    assert all(c.error.startswith("Error interno (TypeError)") for c in r.candidatos)
    assert len(caplog.records) == len(r.candidatos)      # cada bug queda en el log


def test_calcula_lo_mismo_que_el_boton_calcular():
    """Cada candidato se verifica igual que en la interfaz (en una Z, tramo con y sin
    empalme) y se guarda el reporte del tramo más exigido."""
    caso = _caso(n_luces=3)
    r = proponer_perfil_catalogo("Z", caso)
    for c in r.candidatos[:8]:
        con_perfil = copy.deepcopy(caso)
        con_perfil["perfil"]["nombre_catalogo"] = c.nombre
        reportes = calcular_caso(con_perfil)
        assert set(reportes) == {"con_empalme", "sin_empalme"}
        assert c.verifica == all(x.verifica_global for x in reportes.values())
        assert c.reporte.ratio_max_global == pytest.approx(max(x.ratio_max_global for x in reportes.values()))


def test_no_modifica_el_caso():
    caso = _caso()
    antes = copy.deepcopy(caso)
    proponer_perfil_catalogo("Z", caso)
    assert caso == antes


def test_armado_con_empalme_se_rechaza_igual_que_en_la_interfaz():
    caso = _caso(condicion_apoyo="continua", n_luces=3, longitud_solape_m=1.2)
    caso["perfil"]["armado_tipo"] = "espalda_espalda"
    with pytest.raises(ValueError, match="armada"):
        proponer_perfil_catalogo("C", caso)


def test_armado_espalda_espalda_cuenta_el_area_de_los_dos_perfiles():
    caso = _caso()
    caso["perfil"]["armado_tipo"] = "espalda_espalda"
    c = proponer_perfil_catalogo("C", caso).candidatos[0]
    caso["perfil"]["nombre_catalogo"] = c.nombre
    entrada = construir_entrada(caso)
    from ingrocz.geometria_seccion import propiedades_brutas
    assert c.area == pytest.approx(2 * propiedades_brutas(entrada.perfil).area)
    assert c.reporte.armado.tipo is TipoArmado.ESPALDA_ESPALDA


def test_progreso_se_informa_por_cada_perfil():
    avances = []
    proponer_perfil_catalogo("Z", _caso(), progreso=lambda h, t, n: avances.append((h, t)))
    assert avances[0] == (0, len(CATALOGO_Z))
    assert avances[-1] == (len(CATALOGO_Z), len(CATALOGO_Z))


# ---------------------------------------------------------------------------
#  Espesor de los vanos intermedios
# ---------------------------------------------------------------------------
def test_espesor_intermedio_es_el_mas_delgado_que_verifica():
    caso = _caso(condicion_apoyo="continua", n_luces=4)
    propuesta = proponer_espesor_intermedio(caso)
    assert propuesta.t_mm in ESPESORES_CATALOGO_MM and propuesta.t_mm < propuesta.t_extremo_mm == 2.5

    def intermedios_verifican(t_mm):
        c = copy.deepcopy(caso)
        c["geometria"].update(usar_t_intermedio=True, t_intermedio_mm=t_mm)
        return calcular_caso(c)["intermedio"].verifica_global

    assert intermedios_verifican(propuesta.t_mm)
    assert not any(intermedios_verifican(t) for t in ESPESORES_CATALOGO_MM if t < propuesta.t_mm)


def test_espesor_intermedio_necesita_vanos_intermedios():
    with pytest.raises(ValueError, match="intermedios"):
        proponer_espesor_intermedio(_caso(condicion_apoyo="continua", n_luces=2))


def test_peso_igual_criterio_que_el_estudio_parametrico():
    """Propuesta y estudio paramétrico calculan el kg/m igual (desarrollo
    exterior × t × ρ, criterio de la planilla de la empresa)."""
    from ingrocz.estudio_correas import PerfilStock
    r = _proponer("Z")
    c = next(x for x in r.candidatos if x.nombre == CATALOGO_Z[5].nombre)
    e = CATALOGO_Z[5]
    stock = PerfilStock("Z", e.D, e.Bi, e.Bj, e.d, e.t)
    assert c.peso_kg_m == pytest.approx(stock.peso_kg_m(7850.0))
