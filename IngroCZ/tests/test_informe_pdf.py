"""Tests de `ingrocz/informe_pdf.py` — exportación del informe de proyecto a PDF."""

from __future__ import annotations

import copy

from ingrocz.entrada import calcular_caso, caso_por_defecto as _caso_por_defecto
from ingrocz.proyecto import Proyecto, CorreaProyecto
from ingrocz.informe_pdf import generar_informe_proyecto


def _proyecto_de_prueba() -> Proyecto:
    return Proyecto(nombre_proyecto="Proyecto de prueba", correas=[
        CorreaProyecto(id=1, tipo_correa="cubierta", nombre="Correa 1", caso=_caso_por_defecto()),
        CorreaProyecto(id=2, tipo_correa="lateral", nombre="Correa 2", caso=copy.deepcopy(_caso_por_defecto())),
    ])


def test_genera_pdf_con_todas_las_correas(tmp_path):
    ruta = tmp_path / "informe.pdf"
    saltadas = generar_informe_proyecto(_proyecto_de_prueba(), str(ruta))

    assert saltadas == []
    assert ruta.exists()
    assert ruta.stat().st_size > 0


def test_pdf_incluye_paginas_de_analisis_de_cargas(tmp_path):
    """El informe debe traer el desarrollo completo del análisis de cargas
    (PASO 1 por hipótesis + PASO 2 por CADA combinación), no solo el
    resumen de verificaciones — ver `informe_pdf._analisis_cargas`."""
    from pypdf import PdfReader

    proyecto = Proyecto(nombre_proyecto="Proyecto de prueba", correas=[
        CorreaProyecto(id=1, tipo_correa="cubierta", nombre="Correa 1", caso=_caso_por_defecto()),
    ])
    ruta = tmp_path / "informe.pdf"
    saltadas = generar_informe_proyecto(proyecto, str(ruta))
    assert saltadas == []

    r = calcular_caso(_caso_por_defecto())["extremo"]
    n_hipotesis, n_combinaciones = len(r.hipotesis), len(r.combinaciones)

    lector = PdfReader(str(ruta))
    textos = [pg.extract_text() for pg in lector.pages]
    todo = "\n".join(textos)
    # carátula + índice + resumen + (hipótesis y combinaciones en secciones) + una sección por verificación
    assert len(lector.pages) >= 8
    assert "Resumen del proyecto" in todo and "TOTAL" in todo
    assert "Deformadas" in todo and "plano débil" in todo
    assert "Análisis de cargas" in todo
    assert todo.count("PASO 1") >= n_hipotesis and todo.count("PASO 2") >= n_combinaciones
    assert "Página 1 de" in todo
    for v in r.verificaciones_normativas:
        assert v.nombre in todo


def test_el_mismo_informe_sale_en_word(tmp_path):
    import pytest
    pytest.importorskip("docx")
    ruta = tmp_path / "informe.docx"
    assert generar_informe_proyecto(_proyecto_de_prueba(), str(ruta), formato="docx") == []
    assert ruta.stat().st_size > 5000


def test_correa_invalida_se_salta_sin_abortar_el_informe(tmp_path):
    proyecto = _proyecto_de_prueba()
    proyecto.correas.append(
        CorreaProyecto(id=3, tipo_correa="entrepiso", nombre="Correa rota", caso={"perfil": {}})
    )
    ruta = tmp_path / "informe.pdf"

    saltadas = generar_informe_proyecto(proyecto, str(ruta))

    assert len(saltadas) == 1
    nombre, mensaje = saltadas[0]
    assert nombre == "Correa rota"
    assert mensaje
    assert ruta.exists()
    assert ruta.stat().st_size > 0


def test_un_error_de_programa_en_una_correa_no_tumba_el_informe(tmp_path, monkeypatch):
    from ingrocz.entrada import EntradaCorrea
    original = EntradaCorrea.calcular

    def falla_en_la_lateral(self):
        if self.geo.separacion_correas == 9.0:
            raise TypeError("algo inesperado")
        return original(self)

    monkeypatch.setattr(EntradaCorrea, "calcular", falla_en_la_lateral)
    proyecto = _proyecto_de_prueba()
    proyecto.correas[1].caso["geometria"]["separacion_correas_m"] = 9.0
    saltadas = generar_informe_proyecto(proyecto, str(tmp_path / "informe.pdf"))
    assert [n for n, _ in saltadas] == ["Correa 2"] and "Error interno (TypeError)" in saltadas[0][1]


def test_correa_z_armada_se_saltea_en_vez_de_calcularse_como_simple(tmp_path):
    """La interfaz no deja calcular una sección armada con empalme (Z siempre
    lo lleva): el PDF tiene que aplicar la misma regla, no calcular en
    silencio el perfil simple."""
    from ingrocz.catalogo import CATALOGO_Z
    caso = _caso_por_defecto()
    caso["perfil"]["nombre_catalogo"] = CATALOGO_Z[10].nombre
    caso["perfil"]["armado_tipo"] = "espalda_espalda"
    proyecto = Proyecto(nombre_proyecto="P", correas=[
        CorreaProyecto(id=1, tipo_correa="cubierta", nombre="Z armada", caso=caso),
    ])
    saltadas = generar_informe_proyecto(proyecto, str(tmp_path / "informe.pdf"))
    assert [n for n, _ in saltadas] == ["Z armada"]
    assert "armada" in saltadas[0][1]
