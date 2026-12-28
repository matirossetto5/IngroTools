"""Tests de humo: confirman que el esqueleto del core carga y opera."""

import pytest

from fundar.core.materiales import Acero, Hormigon
from fundar.core.normativa import ref, EstadoRef
from fundar.core.resultado import Estado, Verificacion, verificacion_gobernante


def test_materiales_basicos():
    assert Hormigon(fc=25.0).nombre == "H-25"
    assert Hormigon(fc=25.0).raiz_fc == 5.0
    assert Acero(fy=420.0).nombre == "ADN 420"


def test_hormigon_invalido():
    with pytest.raises(ValueError):
        Hormigon(fc=0)


def test_referencia_confirmada_no_marca():
    # Punzonado quedó validado contra el PDF -> CONFIRMADA, sin marca.
    r = ref("corte_dos_direcciones")
    assert "CIRSOC 201-2025" in r.cita()
    assert r.estado is EstadoRef.CONFIRMADA
    assert "POR CONFIRMAR" not in r.cita()


def test_referencia_no_validada_marca_por_confirmar():
    # El límite de despegue es un criterio de proyecto, aún sin artículo firme.
    r = ref("despegue_limite")
    assert r.estado is EstadoRef.POR_CONFIRMAR
    assert "POR CONFIRMAR" in r.cita()


def test_verificacion_estado():
    v_ok = Verificacion(
        nombre="Ejemplo",
        demanda=80.0,
        capacidad=100.0,
        unidad="kN",
        referencia=ref("flexion"),
    )
    assert v_ok.estado is Estado.VERIFICA
    assert abs(v_ok.aprovechamiento - 0.8) < 1e-9

    v_mal = Verificacion(
        nombre="Ejemplo",
        demanda=120.0,
        capacidad=100.0,
        unidad="kN",
        referencia=ref("flexion"),
    )
    assert v_mal.estado is Estado.NO_VERIFICA


def _v(nombre, demanda, capacidad):
    return Verificacion(nombre, demanda, capacidad, "kN", ref("flexion"))


def test_un_empate_por_redondeo_verifica():
    """Armadura adoptada = requerida: demanda y capacidad son iguales salvo el último dígito."""
    assert _v("justa", 100.0 * (1.0 + 1e-14), 100.0).estado is Estado.VERIFICA
    assert _v("pasada", 100.001, 100.0).estado is Estado.NO_VERIFICA


def test_gobernante_prioriza_lo_que_no_verifica():
    assert verificacion_gobernante([]) is None
    assert verificacion_gobernante([_v("A", 10, 20), _v("B", 18, 20)]).nombre == "B"
    assert verificacion_gobernante([_v("A", 10, 20), _v("sin capacidad", 5, 0)]).nombre == "sin capacidad"
