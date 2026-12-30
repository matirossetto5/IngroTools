"""Motor común de memorias (ingro_brand.memoria): PDF, Word, HTML y texto desde el mismo modelo."""

from __future__ import annotations

import numpy as np
import pytest

from ingro_brand.memoria import DatosProyecto, Memoria, a_html, a_texto, exportar_docx, exportar_pdf
from ingro_brand.memoria import mathmarkup as mk
from ingro_brand.memoria.modelo import Bloque

pymupdf = pytest.importorskip("pymupdf")


def _memoria(pasos: int = 3) -> Memoria:
    m = Memoria("Canal de prueba", "Manning", "Herramienta X", proyecto=DatosProyecto(obra="Nave 2", comitente="ACME",
                calculista="Ing. Pérez", revision="B"), datos=[("Base b", "0.48 m")], resultados=[("Q", "12 l/s")],
                alcance=[("Alcance", ["Ayuda de cálculo."])])
    m.agregar("titulo", "CANAL DE PRUEBA")
    for n in range(1, pasos + 1):
        m.agregar("seccion", f"{n}. Paso {n}")
        m.agregar("texto", "Texto de relleno " * 30)
        m.agregar("formula", r"Q = \frac{1}{n}·A·R^{2/3}·S^{1/2}")
        m.agregar("calculo", r"Q = \frac{1}{0.016}·0.034·0.05^{2/3}")
        m.agregar("resultado", r"Q = 0.0123 m^{3}/s")
        m.agregar("dato", "  b ....: 0.48 m\n  y ....: 0.07 m")
        m.agregar("ok", "VERIFICA")
    m.agregar("figura", "Caso A", np.full((60, 90, 4), 200, np.uint8))
    return m


def test_tipo_de_bloque_desconocido_falla():
    with pytest.raises(ValueError):
        Bloque("inventado", "x")


def test_pdf_tiene_el_formato_comun(tmp_path):
    ruta = tmp_path / "m.pdf"
    exportar_pdf(_memoria(), str(ruta))
    doc = pymupdf.open(str(ruta))
    textos = [p.get_text() for p in doc]
    n = doc.page_count
    assert "MEMORIA DE CÁLCULO" in textos[0] and "Nave 2" in textos[0] and "12 l/s" in textos[0]
    assert "Índice" in textos[1]
    for i, t in enumerate(textos, start=1):
        assert f"Página {i} de {n}" in t and "Rev. B" in t and "Herramienta X" in t
    assert all("Memoria de cálculo — Canal de prueba" in t for t in textos[1:])
    toc = {titulo: pag for _, titulo, pag in doc.get_toc()}
    assert {"Carátula", "Índice", "CANAL DE PRUEBA", "2. Paso 2", "Alcance y limitaciones"} <= set(toc)
    assert "2. Paso 2" in textos[toc["2. Paso 2"] - 1]
    assert doc.metadata["author"] == "Ing. Pérez"


def test_pdf_respeta_los_margenes_y_pagina_memorias_largas(tmp_path):
    ruta = tmp_path / "m.pdf"
    exportar_pdf(_memoria(pasos=14), str(ruta))
    doc = pymupdf.open(str(ruta))
    assert doc.page_count > 5
    margen = 20 / 25.4 * 72
    for pagina in doc:
        for x0, _, x1, _, *_ in pagina.get_text("blocks"):
            assert x0 >= margen - 3 and x1 <= pagina.rect.width - margen + 3


def test_un_titulo_no_queda_solo_al_pie_de_la_hoja(tmp_path):
    """El título, el subtítulo y el renglón que lo presentan pasan de hoja junto con su figura."""
    for renglones in range(25, 50, 3):
        m = Memoria(titulo="T", bloques=[Bloque("titulo", "Capítulo")])
        for i in range(renglones):
            m.agregar("texto", f"Renglón {i}")
        m.agregar("sub", "Deformadas")
        m.agregar("texto", "Combinación tal")
        m.agregar("figura", "LEYENDA", imagen=np.ones((400, 900, 3)))
        ruta = str(tmp_path / f"m{renglones}.pdf")
        exportar_pdf(m, ruta)
        paginas = [p.get_text() for p in pymupdf.open(ruta)]
        assert [i for i, t in enumerate(paginas) if "Deformadas" in t] == [i for i, t in enumerate(paginas) if "LEYENDA" in t]


def test_ecuaciones_se_dibujan_sin_huecos_en_los_numeros(tmp_path):
    ruta = tmp_path / "m.pdf"
    exportar_pdf(_memoria(1), str(ruta))
    texto = "".join(p.get_text() for p in pymupdf.open(str(ruta)))
    assert "0.0123" in texto and "0. 0123" not in texto


def test_ecuacion_invalida_cae_a_texto_sin_romper(tmp_path):
    m = _memoria(1)
    m.agregar("formula", r"x = \frac{1}{")      # marcado roto
    exportar_pdf(m, str(tmp_path / "m.pdf"))


def test_docx_html_y_texto(tmp_path):
    docx = pytest.importorskip("docx")
    m = _memoria()
    ruta = tmp_path / "m.docx"
    exportar_docx(m, str(ruta))
    texto = "\n".join(p.text for p in docx.Document(str(ruta)).paragraphs)
    assert "CANAL DE PRUEBA" in texto and "2. Paso 2" in texto and "VERIFICA" in texto
    html = a_html(m)
    assert "<sup>" in html and "Paso 3" in html and "data:image/png" in html
    plano = a_texto(m)
    assert "HERRAMIENTA X — MEMORIA DE CÁLCULO — CANAL DE PRUEBA" in plano and "[Figura: Caso A]" in plano
    assert "1/n" in plano and "\\frac" not in plano


def test_mathtext_une_los_numeros_y_escapa_los_especiales():
    expr = mk.to_mathtext(r"p = 50% · 1,5 #")
    assert r"\%" in expr and r"\#" in expr and expr.count(r"\mathrm") == 1


def test_solo_las_columnas_de_numeros_van_a_la_derecha():
    from ingro_brand.memoria.modelo import columnas_numericas
    filas = (("Mes", "Consumo", "Flujo", "Nota", "%"), ("Ene", "1.255,5", "$ -10.469", "12 A y más", "20 %"),
             ("Rubro", "", "", "", ""), ("Feb", "—", "$ 225", "3", "6 mm²"))
    assert columnas_numericas(Bloque("tabla", filas=filas, estilos=("", "", "rubro", ""))) == [
        False, True, True, False, True]
    assert columnas_numericas(Bloque("tabla", filas=(("Concepto", "Valor"), ("Paneles", "8")))) == [False, False]


def test_las_tablas_del_pdf_no_pisan_ni_cortan_palabras():
    from ingro_brand.memoria.pdf import _AIRE_CELDA_MM, _anchos_columnas, _ancho_texto, _partir
    filas = (("Circuito", "Cant.", "Sección", "Manda"),
             ("Conductor de protección (PE) y equipotencialización de los marcos de los paneles", "1", "6 mm²",
              "IEC 60364-5-54 / IEC 62548 y lo que pida la distribuidora para el punto de conexión, con un texto largo"),
             ("Vmp(Tmáx) = Vmp_STC + β_Vmp·(Tmáx − 25 °C)", "10.469.000", "WWWWWWWWWW", "—"))
    b = Bloque("tabla", filas=filas)
    anchos = _anchos_columnas(b, 170.0)
    assert sum(anchos) == pytest.approx(170.0)
    for i, fila in enumerate(filas):
        for celda, ancho in zip(fila, anchos, strict=True):
            renglones = _partir(celda, ancho - _AIRE_CELDA_MM, i == 0)
            assert " ".join(renglones) == celda, "ninguna palabra se corta si hay lugar"
            assert all(_ancho_texto(r, i == 0) <= ancho - _AIRE_CELDA_MM + 1e-6 for r in renglones)
    larga = _partir("X" * 80, 30.0, False)
    assert "".join(larga) == "X" * 80 and len(larga) > 1
    assert _partir("", 30.0, False) == [""]


def test_el_encabezado_de_la_tabla_se_repite_al_pasar_de_hoja(tmp_path):
    m = Memoria("Larga")
    filas = (("Tramo", "Caudal", "Signos"), *((f"T{n}", f"{n},50", "⌈ x ⌋ 漢") for n in range(1, 120)))
    m.bloques.append(Bloque("titulo", "LARGA"))
    m.bloques.append(Bloque("tabla", "Resultados", filas=filas))
    ruta = tmp_path / "larga.pdf"
    exportar_pdf(m, str(ruta))
    with pymupdf.open(ruta) as d:
        hojas = [p.get_text() for p in d if "Caudal" in p.get_text() or ",50" in p.get_text()]
    assert len(hojas) >= 3 and all(h.count("Caudal") == 1 for h in hojas)
    assert all(f"T{n}\n" in "".join(hojas) for n in range(1, 120))


def test_las_vinetas_van_cada_una_en_su_renglon():
    from ingro_brand.memoria.modelo import parrafos
    assert parrafos("Un párrafo\n   escrito en dos renglones") == ["Un párrafo escrito en dos renglones"]
    assert parrafos("• Uno\n• Dos,\n  que sigue") == ["• Uno", "• Dos, que sigue"]
    assert parrafos("") == [""]


def test_ningun_renglon_ni_leyenda_se_sale_de_la_hoja(tmp_path):
    from ingro_brand.memoria.documento_pdf import MARGEN_LATERAL_MM
    largo = "Apuntalamiento temporal al centro de la luz con tabla de 300 mm y pisada mínima de 50 mm. " * 4
    m = Memoria("Prueba", "", "Prueba", bloques=[
        Bloque("texto", f"• {largo}\n• {largo}"), Bloque("texto", largo.upper()),
        Bloque("figura", largo, np.full((60, 200, 4), 200, dtype=np.uint8))])
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    margen = MARGEN_LATERAL_MM / 25.4 * 72
    with pymupdf.open(tmp_path / "m.pdf") as pdf:
        for hoja in pdf:
            for x0, _, x1, _, texto, *_ in hoja.get_text("words"):
                assert x0 >= margen - 1 and x1 <= hoja.rect.width - margen + 1, texto
        assert sum(p.get_text().count("•") for p in pdf) == 2


def test_la_caratula_y_las_ecuaciones_entran_en_la_hoja(tmp_path):
    m = Memoria("Verificación de una losa hueca pretensada con capa de compresión", "x", "X",
                proyecto=DatosProyecto(obra="Ampliación de la nave industrial del parque logístico de Villa María"),
                datos=[(f"Dato {i}", str(i)) for i in range(13)], resultados=[(f"Resultado {i}", str(i)) for i in range(5)])
    m.bloques.append(Bloque("ecuacion", "x", extra="$" + " + ".join(rf"\frac{{M_{{{i}}}}}{{S}}" for i in range(22)) + "$"))
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    doc = pymupdf.open(str(tmp_path / "m.pdf"))
    derecha = doc[0].rect.width - 20 / 25.4 * 72
    for pagina in doc:
        assert max(b[2] for b in pagina.get_text("words")) <= derecha + 1
    aviso = [r for r in doc[0].search_for("Este documento es una ayuda")]
    ultimo = doc[0].search_for("Resultado 4")[0]
    assert not aviso or ultimo.y1 < aviso[0].y0


def test_exportar_para_la_web_devuelve_el_archivo_o_el_motivo():
    import base64
    import json

    from ingro_brand.memoria import web
    for formato, firma in (("pdf", b"%PDF"), ("docx", b"PK")):
        r = json.loads(web.exportar(_memoria, formato))
        assert r["ok"] and base64.b64decode(r["base64"]).startswith(firma)

    def falla():
        raise ValueError("Falta la luz")
    assert json.loads(web.exportar(falla, "pdf")) == {"ok": False, "error": "Falta la luz"}
    p = web.proyecto({"Obra": " Nave ", "Profesional": "Ing. Pérez", "Revisión": ""})
    assert (p.obra, p.calculista, p.revision) == ("Nave", "Ing. Pérez", "0")


def test_la_memoria_en_html_y_texto_no_necesita_matplotlib():
    """La web arma la memoria en pantalla antes de bajar matplotlib (que carga recién al exportar)."""
    import subprocess
    import sys
    codigo = ("import sys; sys.modules['matplotlib'] = None\n"
              "from ingro_brand.memoria import Memoria, a_html, a_texto\n"
              "m = Memoria('T', 'S', 'P'); m.agregar('texto', 'hola'); assert 'hola' in a_html(m) and 'hola' in a_texto(m)")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env={**__import__("os").environ, "PYTHONPATH": ":".join(sys.path)})
    assert r.returncode == 0, r.stderr


def test_dos_signos_pesos_no_son_una_formula(tmp_path):
    m = _memoria(1)
    m.agregar("tabla", filas=[["Concepto", "Valor"], ["Inversión", "US$ 2.475 (≈ $ 3.588.750)"]])
    m.agregar("texto", "Cuesta US$ 10 al dólar de $ 1.450.")
    m.agregar("nota", "De $ 5 a $ 9.")
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    texto = " ".join(" ".join(p.get_text() for p in pymupdf.open(str(tmp_path / "m.pdf"))).split())
    for t in ("US$ 2.475 (≈ $ 3.588.750)", "US$ 10 al dólar de $ 1.450.", "De $ 5 a $ 9."):
        assert t in texto


def test_un_documento_que_no_es_memoria_lleva_su_nombre(tmp_path):
    m = Memoria("Sistema de 3 kWp", clase="Propuesta de energía solar", aviso="Estimación preliminar.")
    m.agregar("titulo", "Propuesta")
    exportar_pdf(m, str(tmp_path / "m.pdf"))
    textos = [p.get_text() for p in pymupdf.open(str(tmp_path / "m.pdf"))]
    assert "PROPUESTA DE ENERGÍA SOLAR" in textos[0] and "Estimación preliminar." in textos[0]
    assert not any("memoria de cálculo" in t.lower() or "ayuda de cálculo" in t for t in textos)
