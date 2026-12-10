"""Puente de Ingrowind al motor común de memorias (reportes/memoria_comun.py): Word y texto."""

from __future__ import annotations

import pytest

from reportes.memoria_comun import bloques_desde_texto, memoria_de_texto

REPORTE = "\n".join(["═" * 40, "MEMORIA DE CÁLCULO — PRUEBA", "═" * 40, "",
                     "1. Datos de entrada", "  B = 12 m", "  L = 20 m", "",
                     "2. Presiones", "  2.1 Zona A", "     p = 1,25 kN/m²", ""])


def test_los_pasos_y_subpasos_pasan_a_bloques_y_el_resto_se_conserva():
    bloques = bloques_desde_texto(REPORTE, "Prueba")
    assert [(b.tipo, b.texto) for b in bloques if b.tipo != "dato"] == [
        ("titulo", "Prueba"), ("seccion", "1. Datos de entrada"), ("seccion", "2. Presiones"),
        ("sub", "2.1 Zona A")]
    datos = [b.texto for b in bloques if b.tipo == "dato"]
    assert datos[0] == "  B = 12 m\n  L = 20 m" and "p = 1,25 kN/m²" in datos[1]
    assert not any("MEMORIA DE CÁLCULO" in b.texto or set(b.texto) <= {"═"} for b in bloques)


def test_word_y_pdf_desde_la_memoria_de_ingrowind(tmp_path):
    docx = pytest.importorskip("docx")
    pymupdf = pytest.importorskip("pymupdf")
    from ingro_brand.memoria import DatosProyecto, exportar_docx, exportar_pdf
    m = memoria_de_texto("Edificio", REPORTE, [("B", "12 m")], [("qh", "0,9 kN/m²")], DatosProyecto(obra="Galpón"))
    exportar_docx(m, str(tmp_path / "m.docx"))
    assert "2. Presiones" in "\n".join(p.text for p in docx.Document(str(tmp_path / "m.docx")).paragraphs)
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    doc = pymupdf.open(str(tmp_path / "m.pdf"))
    assert "Ingrowind" in doc[0].get_text() + doc[1].get_text() and "Galpón" in doc[0].get_text()


def _img(valor: int):
    import numpy as np
    return np.full((20, 30, 4), valor, dtype=np.uint8)


def test_las_vistas_3d_van_al_final_del_paso_que_les_corresponde():
    m = memoria_de_texto("Edificio", REPORTE, imagenes=[("Vista A", _img(10)), ("Vista B", _img(20)),
                                                         ("Sin paso", _img(30))],
                         destinos=["presiones", "datos de entrada", "no existe"], pie_imagenes="Pie")
    orden = [(b.tipo, b.texto) for b in m.bloques if b.tipo in ("titulo", "seccion", "figura", "nota")]
    assert orden == [("titulo", "Edificio"), ("figura", "Sin paso"), ("seccion", "1. Datos de entrada"),
                     ("figura", "Vista B"), ("seccion", "2. Presiones"), ("figura", "Vista A"), ("nota", "Pie")]


def test_word_y_pdf_llevan_las_vistas_3d(tmp_path):
    docx = pytest.importorskip("docx")
    pytest.importorskip("pymupdf")
    from ingro_brand.memoria import exportar_docx, exportar_pdf
    m = memoria_de_texto("Edificio", REPORTE, imagenes=[("Vista A", _img(200))], destinos=["presiones"])
    exportar_docx(m, str(tmp_path / "m.docx"))
    assert len(docx.Document(str(tmp_path / "m.docx")).inline_shapes) == 1
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    assert (tmp_path / "m.pdf").stat().st_size > 0
