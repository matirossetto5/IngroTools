"""
Tests de la exportacion a Word (`reporte.word`).

Si `python-docx` no esta instalado, se saltan (la dependencia es opcional).
"""

import pytest

from ingrohydra.reporte import word

docx = pytest.importorskip("docx",
                           reason="python-docx no instalado (dependencia opcional)")


def _segmentos_demo():
    return [
        ("titulo", "MEMORIA DE PRUEBA"),
        ("seccion", " SECCION"),
        ("sub", "  Subtitulo"),
        ("formula", "      Q = V · A"),
        ("resultado", "      Q_{bi} = 5 lts/s"),
        ("dato", "      dato alineado ...: 3"),
        ("ok", "      VERIFICA"),
        ("sep", ""),
    ]


def test_exportar_crea_docx(tmp_path):
    ruta = tmp_path / "memoria.docx"
    devuelta = word.exportar([("Demo", _segmentos_demo())], str(ruta))
    assert devuelta == str(ruta)
    assert ruta.exists() and ruta.stat().st_size > 0


def test_exportar_marca_super_y_subindices(tmp_path):
    ruta = tmp_path / "m.docx"
    word.exportar([("Demo", _segmentos_demo())], str(ruta))
    doc = docx.Document(str(ruta))
    subs = [r for p in doc.paragraphs for r in p.runs if r.font.subscript]
    # El "Q_{bi}" del resultado deja un run subindice "bi".
    assert any(r.text == "bi" for r in subs)


def test_varias_memorias_agregan_salto_de_pagina(tmp_path):
    ruta = tmp_path / "multi.docx"
    word.exportar([("A", _segmentos_demo()), ("B", _segmentos_demo())],
                  str(ruta))
    doc = docx.Document(str(ruta))
    xml = "".join(p._p.xml for p in doc.paragraphs)
    assert "w:br" in xml and "page" in xml       # hay un salto de pagina
