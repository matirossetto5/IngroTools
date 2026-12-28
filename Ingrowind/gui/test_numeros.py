"""Lectura de números: coma o punto, y nada de «nan»/«inf» (``float`` los acepta y rompían el cálculo)."""

import json

import pytest

import web_api
from gui.numeros import a_numero


@pytest.mark.parametrize("texto, valor", [("12", 12.0), (" 1,5 ", 1.5), ("-0.25", -0.25), ("1e3", 1000.0)])
def test_numeros_validos(texto, valor):
    assert a_numero(texto) == valor


@pytest.mark.parametrize("texto", ["", "abc", "nan", "NaN", "inf", "-inf", "infinity", "1e999", "1,2,3"])
def test_no_son_numeros(texto):
    assert a_numero(texto) is None


@pytest.mark.parametrize("texto", ["nan", "inf"])
def test_la_web_avisa_en_todas_las_tipologias(texto):
    for tipologia in json.loads(web_api.catalogos())["tipologias"]:
        datos = dict(tipologia["defectos"], v=texto)
        r = json.loads(web_api.calcular(tipologia["id"], json.dumps(datos)))
        assert "no es un número válido" in (r.get("error") or ""), tipologia["id"]


def test_el_modo_interactivo_rechaza_lo_que_no_es_un_numero(monkeypatch):
    from gui import interactivo
    respuestas = iter(["nan", "inf", "doce", "12,5"])
    monkeypatch.setattr("builtins.input", lambda _mensaje: next(respuestas))
    assert interactivo._pedir_float("Altura", 8.0) == 12.5
    monkeypatch.setattr("builtins.input", lambda _mensaje: "nan")
    assert interactivo._pedir_float_opcional("G") is None
