"""Formato de las memorias PDF (reportes/documento_pdf.py): carátula, índice, membrete, márgenes y numeración."""

from __future__ import annotations

import numpy as np
import pytest

from reportes import memoria_pdf
from reportes.documento_pdf import MARGEN_LATERAL_MM, DatosProyecto, Documento, _ajustar

pymupdf = pytest.importorskip("pymupdf")

REPORTE = "\n".join(["═" * 40, "MEMORIA DE CÁLCULO — PRUEBA", "═" * 40, ""]
                    + [linea for n in range(1, 9) for linea in
                       (f"{n}. Sección {n}", *[f"  línea {n}.{k} " + "x" * 60 for k in range(18)], "")])


def _armar(ruta, **kw):
    proyecto = DatosProyecto(obra="Nave Parque Sur", comitente="Solana SRL", calculista="Ing. Prueba", revision="B")
    memoria_pdf.generar_memoria_generica(
        str(ruta), "Cartel de prueba", "CIRSOC 102-25", REPORTE, [("Ancho B [m]", "12")], [("F", "54.29 kN")],
        [("Caso A", np.full((60, 90, 4), 200, np.uint8)), ("Caso B", np.full((60, 90, 4), 120, np.uint8))],
        proyecto=proyecto, **kw)
    return pymupdf.open(str(ruta))


def test_caratula_indice_y_numeracion(tmp_path):
    doc = _armar(tmp_path / "m.pdf")
    n = doc.page_count
    textos = [p.get_text() for p in doc]
    assert "MEMORIA DE CÁLCULO" in textos[0] and "Nave Parque Sur" in textos[0] and "54.29 kN" in textos[0]
    assert "Índice" in textos[1]
    for i, texto in enumerate(textos, start=1):
        assert f"Página {i} de {n}" in texto
        assert "Rev. B" in texto
    # Membrete en todas menos la carátula.
    assert all("Memoria de cálculo — Cartel de prueba" in t for t in textos[1:])
    assert "Memoria de cálculo — Cartel de prueba" not in textos[0]
    # El texto del reporte arranca sin repetir su propio encabezado y sus secciones van al índice.
    assert "MEMORIA DE CÁLCULO — PRUEBA" not in "".join(textos)
    for k in range(1, 9):
        assert f"{k}. Sección {k}" in textos[1]
    assert doc.metadata["title"] == "Memoria de cálculo — Cartel de prueba"
    assert doc.metadata["author"] == "Ing. Prueba"


def test_indice_con_marcadores_y_enlaces_a_la_pagina_correcta(tmp_path):
    doc = _armar(tmp_path / "m.pdf")
    toc = {titulo: pagina for _, titulo, pagina in doc.get_toc()}
    assert toc["Carátula"] == 1 and toc["Índice"] == 2
    assert toc["Caso A"] == 3 and toc["Caso B"] == 4  # sin paso asignado: antes del texto
    for titulo in ("Memoria de cálculo", "3. Sección 3", "Alcance y limitaciones"):
        pagina = toc[titulo]
        assert titulo in doc[pagina - 1].get_text()
    enlaces = doc[1].get_links()
    assert len(enlaces) == len(toc) - 2
    assert {e["page"] + 1 for e in enlaces} <= set(toc.values())


def test_el_texto_respeta_los_margenes(tmp_path):
    doc = _armar(tmp_path / "m.pdf")
    margen_pt = MARGEN_LATERAL_MM / 25.4 * 72
    for pagina in doc:
        ancho = pagina.rect.width
        for bloque in pagina.get_text("blocks"):
            x0, _, x1, _ = bloque[:4]
            assert x0 >= margen_pt - 3 and x1 <= ancho - margen_pt + 3, (pagina.number, bloque[4][:40])


def test_lineas_largas_se_cortan_con_sangria():
    lineas = _ajustar(["  · " + "palabra " * 30], 60)
    assert len(lineas) > 1 and all(len(linea) <= 60 for linea in lineas)
    assert all(linea.startswith(" " * 6) for linea in lineas[1:])     # sangría original (2) + 4


def test_documento_sin_caratula_falla(tmp_path):
    doc = Documento("x")
    doc.nueva_pagina()
    with pytest.raises(ValueError):
        doc.guardar(str(tmp_path / "x.pdf"))


def test_las_figuras_van_a_continuacion_de_su_paso(tmp_path):
    doc = _armar(tmp_path / "m.pdf", destinos=["Sección 2", "Sección 5"])
    toc = {titulo: pagina for _, titulo, pagina in doc.get_toc()}
    textos = [p.get_text() for p in doc]

    def pagina_con(texto: str) -> int:
        return next(i for i, t in enumerate(textos, start=1) if i > 2 and texto in t)

    assert pagina_con("2. Sección 2") <= toc["Caso A"] - 1 < pagina_con("3. Sección 3")  # entre el paso 2 y el 3
    assert pagina_con("5. Sección 5") <= toc["Caso B"] - 1 < pagina_con("6. Sección 6")
    assert "Caso A" in textos[toc["Caso A"] - 1] and "Caso B" in textos[toc["Caso B"] - 1]
