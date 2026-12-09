"""Tests de los enlaces al reglamento: detección de citas, índice de páginas del PDF y clic en los reportes.

El PDF real del reglamento no está en el repositorio: el índice se prueba sobre un PDF sintético generado con PyMuPDF."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

from ui import reglamento as rg
from ui.citas import Cita, cita_en, encontrar_citas


def _lista(texto):
    return [(c.etiqueta, texto[c.inicio:c.fin]) for c in encontrar_citas(texto)]


# ------------------------------------------------------------------ detección
@pytest.mark.parametrize("texto,esperado", [
    ("[Art. 4.5.1]", [("Art. 4.5.1", "4.5.1")]),
    ("Ec. 4.5-2, Art. 4.5.1", [("Art. 4.5.1", "4.5.1")]),
    ("Arts. 2.4.3 y 5.5", [("Art. 2.4.3", "2.4.3"), ("Art. 5.5", "5.5")]),
    ("Tabla 1.11-1", [("Tabla 1.11-1", "1.11-1")]),
    ("Tabla C 5.3-1", [("Tabla C5.3-1", "C 5.3-1")]),
    ("Fig. 2.4-4/5/6", [("Fig. 2.4-4", "2.4-4"), ("Fig. 2.4-5", "5"), ("Fig. 2.4-6", "6")]),
    ("Figs. 5.9-1A/B (h ≤ 20 m)", [("Fig. 5.9-1A", "5.9-1A"), ("Fig. 5.9-1B", "B")]),
    ("Figs. 5.3-2B a 5.3-2G", [("Fig. 5.3-2B", "5.3-2B"), ("Fig. 5.3-2G", "5.3-2G")]),
    ("Figs. 4.5-4/4.5-5", [("Fig. 4.5-4", "4.5-4"), ("Fig. 4.5-5", "4.5-5")]),
    ("Fig. 5.3-2B (7°<θ≤20°)", [("Fig. 5.3-2B", "5.3-2B")]),
])
def test_encontrar_citas(texto, esperado):
    assert _lista(texto) == esperado


@pytest.mark.parametrize("texto", ["[Ec. 5.10-7]", "Ec. 5.3-1", "Cap. 4", "sin citas", "Art. sin numero", "Art. 2.4.1, 5 m de alto".replace("Art. 2.4.1, ", "alto ")])
def test_no_hay_citas_donde_no_corresponde(texto):
    assert encontrar_citas(texto) == []


def test_una_lista_no_se_come_numeros_sueltos():
    assert _lista("Art. 2.4.1, 5 m de alto") == [("Art. 2.4.1", "2.4.1")]


def test_cita_en_una_posicion():
    t = "pared (Fig. 5.3-1, Art. 5.3.2) listo"
    assert cita_en(t, t.index("5.3-1")).etiqueta == "Fig. 5.3-1"
    assert cita_en(t, t.index("5.3.2")).etiqueta == "Art. 5.3.2"
    assert cita_en(t, 0) is None and cita_en(t, t.index("listo")) is None


def test_clave_de_la_cita():
    assert Cita("fig", "5.3-2A", 0, 1).clave == "fig:5.3-2A"


def test_todos_los_reportes_tienen_citas_detectables():
    import argparse
    from gui.ejecutar_edificio_cr import generar_reporte_cr
    from gui.ejecutar_edificio_sprfv import generar_reporte
    cr = argparse.Namespace(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, forma="dos_aguas", area=2.0,
                            voladizo=False, zona_1_prima=False, v=45, exposicion="C", clasificacion="cerrado",
                            kzt=1.0, altitud=0)
    claves = {c.clave for c in encontrar_citas(generar_reporte_cr(cr))}
    assert {"fig:5.3-1", "fig:5.3-2B", "art:5.2.2"} <= claves
    sp = argparse.Namespace(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, v=45, exposicion="C",
                            clasificacion="cerrado", kzt=1.0, altitud=0, altura_abertura=None, g=None)
    assert len(encontrar_citas(generar_reporte(sp))) > 5


# ------------------------------------------------------------------ índice del PDF
def _pdf_sintetico(ruta: Path, paginas: list[str]) -> None:
    from ui.reglamento import _pymupdf
    fitz = _pymupdf()
    doc = fitz.open()
    for texto in paginas:
        pagina = doc.new_page()
        pagina.insert_text((50, 60), texto, fontsize=10)
    doc.save(str(ruta))
    doc.close()


PAGINAS = [
    "Índice\nFigura 5.3-1 ........ 3\n5.3 Presiones ....... 2",
    "5.3 Presiones de viento de diseño\n5.3.2 Presión en C&R\nver Figura 5.3-1 en la pagina siguiente",
    "Figura 5.3-1 Coeficientes de presión externa\nTabla C 5.3-1 Paredes\nTabla 1.11-1 GCpi",
    "Figura 5.3-1 repetida en otra pagina\n0.85 Cerrados",
]


def test_indexar_paginas_ignora_el_indice_y_las_menciones():
    idx = rg.indexar_paginas(PAGINAS)
    assert idx["art:5.3"] == 2 and idx["art:5.3.2"] == 2          # no la línea del índice general (pág. 1)
    assert idx["fig:5.3-1"] == 3                                  # el epígrafe, no «ver Figura 5.3-1» ni el índice
    assert idx["tabla:C5.3-1"] == 3 and idx["tabla:1.11-1"] == 3
    assert not any(k.startswith("art:0") for k in idx)           # «0.85 Cerrados» no es un artículo


def test_indexar_paginas_prefiere_el_epigrafe_a_una_mencion_anterior():
    # Casos reales del PDF (verificados renderizando las páginas): la mención en un comentario, en la lista de
    # símbolos o en una tabla de ejemplo aparece ANTES que la figura/tabla.
    paginas = [
        "Kd factor de direccionalidad del viento en\nTabla 1.6-1",                         # lista de símbolos
        "Tabla 1.6-1. Factor de direccionalidad de viento,\nTipo de estructura",           # epígrafe de la tabla
        "Figuras 2.4-4 a 2.4-7.\nFiguras 5.5-1, 5.5-2 y 5.5-3 cubiertas",                  # comentario
        "Figura 4.5-5: techos que tienen un ángulo de inclinación\nFigura 2.4-1(cont.)",  # comentario y celda
        "Sistema principal resistente\nFigura 2.4-1\nCoeficientes de presión externa",     # recuadro de la figura
        "Sistema principal resistente\nFigura 2.4-4  \nCoeficientes de presión neta",
        "Componentes y revestimientos\nFigura 5.5-1\nCoeficientes de presión neta",
    ]
    idx = rg.indexar_paginas(paginas)
    assert idx["tabla:1.6-1"] == 2
    assert idx["fig:2.4-1"] == 5 and idx["fig:2.4-4"] == 6 and idx["fig:5.5-1"] == 7
    assert idx["fig:4.5-5"] == 4                     # sin epígrafe en el texto: queda la mención como respaldo


def test_indexar_paginas_cita_a_una_familia_de_figuras_va_a_la_primera_variante():
    paginas = [
        "Figuras 5.3-2 A-G, al coeficiente de presión positivo",
        "Componentes y revestimientos\nFigura 5.3-2A  \nCoeficientes",
        "Componentes y revestimientos\nFigura 5.3-2B\nCoeficientes",
        "Figura 5.3-2B",                              # repetida más adelante: no la desplaza
    ]
    idx = rg.indexar_paginas(paginas)
    assert idx["fig:5.3-2"] == 2 and idx["fig:5.3-2A"] == 2 and idx["fig:5.3-2B"] == 3


def test_indexar_paginas_titulos_de_articulo_con_punto_final():
    paginas = [
        "1.12.\nFACTOR DE ALTITUD\n5.11.\nPANELES SOLARES SOBRE CUBIERTAS",   # índice general: título abajo
        "importante ingreso de agua\n1.12. FACTOR DE ALTITUD\nC 1.12. FACTOR DE ALTITUD",
        "4.5.3\ny\n5.11.  PANELES SOLARES SOBRE CUBIERTAS",                     # «4.5.3 y …» es una referencia
        "4.5.3.  Paneles solares en techos de edificios",
    ]
    idx = rg.indexar_paginas(paginas)
    assert idx["art:1.12"] == 2 and idx["art:5.11"] == 3 and idx["art:4.5.3"] == 4


def test_construir_indice_lee_el_pdf_y_usa_cache(tmp_path):
    pdf, cache = tmp_path / "r.pdf", tmp_path / "cache.json"
    _pdf_sintetico(pdf, PAGINAS)
    assert rg.construir_indice(pdf, cache)["fig:5.3-1"] == 3
    assert json.loads(cache.read_text())["indice"]["art:5.3.2"] == 2
    # con el PDF sin cambios se usa la caché: se prueba corrompiendo el contenido de la caché
    datos = json.loads(cache.read_text())
    datos["indice"]["fig:5.3-1"] = 99
    cache.write_text(json.dumps(datos))
    assert rg.construir_indice(pdf, cache)["fig:5.3-1"] == 99
    # si el PDF cambia, se rehace
    _pdf_sintetico(pdf, PAGINAS + ["Figura 9.9-9 nueva"])
    assert rg.construir_indice(pdf, cache)["fig:9.9-9"] == 5


def test_construir_indice_sin_pdf(tmp_path):
    with pytest.raises(FileNotFoundError):
        rg.construir_indice(tmp_path / "no_esta.pdf", None)


def test_pagina_de_cita_prioriza_las_semillas_y_cae_en_el_indice(tmp_path, monkeypatch):
    pdf = tmp_path / "r.pdf"
    _pdf_sintetico(pdf, PAGINAS)
    monkeypatch.setattr(rg, "RUTA_REGLAMENTO", pdf)
    monkeypatch.setattr(rg, "ARCHIVO_INDICE", tmp_path / "c.json")
    monkeypatch.setattr(rg, "construir_indice", lambda ruta=pdf, cache=None: rg.indexar_paginas(PAGINAS))
    rg.olvidar_indice()
    assert rg.pagina_de_cita(Cita("fig", "5.3-1", 0, 1)) == 184       # semilla verificada, gana al índice (pág. 3)
    assert rg.pagina_de_cita(Cita("art", "5.3.2", 0, 1)) == 2         # índice
    assert rg.pagina_de_cita(Cita("fig", "7.7-7", 0, 1)) is None      # no ubicable
    rg.olvidar_indice()


def test_pagina_de_cita_usa_un_indice_por_pdf(tmp_path, monkeypatch):
    """El índice en memoria dependía solo del primer PDF leído: con otra ruta devolvía las páginas del primero."""
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    _pdf_sintetico(a, ["portada", "Figura 7.7-7 en a"])
    _pdf_sintetico(b, ["portada", "relleno", "relleno", "Figura 7.7-7 en b"])
    monkeypatch.setattr(rg, "ARCHIVO_INDICE", tmp_path / "c.json")
    monkeypatch.setattr(rg, "construir_indice",
                        lambda ruta, cache=None: {"fig:7.7-7": 2 if Path(ruta) == a else 4})
    rg.olvidar_indice()
    cita = Cita("fig", "7.7-7", 0, 1)
    assert rg.pagina_de_cita(cita, ruta=a) == 2
    assert rg.pagina_de_cita(cita, ruta=b) == 4
    assert rg.pagina_de_cita(cita, ruta=a) == 2
    rg.olvidar_indice()


def test_semillas_con_archivo_roto_o_ausente(tmp_path):
    assert rg.semillas(tmp_path / "no.json") == {}
    mal = tmp_path / "mal.json"
    mal.write_text("{no es json")
    assert rg.semillas(mal) == {}
    assert rg.semillas()["fig:1.5-1A"] == 38                          # las semillas reales del repo se leen bien


def test_las_semillas_incluyen_las_paginas_de_los_mapas_de_viento():
    s = rg.semillas()
    assert {s[f"fig:1.5-1{x}"] for x in "ABCD"} == {38, 39, 40, 41}
    assert rg.PAGINA_MAPA_POR_RIESGO["II"] == s["fig:1.5-1A"]


# ------------------------------------------------------------------ Qt
pytest.importorskip("PySide6")
_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from ui.widgets import reporte as rep
from ui.widgets import visor_pagina as vis


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def _centro_de(widget, texto_buscado: str) -> QPoint:
    cursor = QTextCursor(widget.document())
    cursor.setPosition(widget.toPlainText().index(texto_buscado) + 1)
    return widget.cursorRect(cursor).center()


def test_clic_en_una_cita_la_abre_y_fuera_de_una_cita_no(qapp, monkeypatch):
    abiertas = []
    monkeypatch.setattr(rep, "abrir_cita", lambda parent, cita: abiertas.append(cita.clave))
    w = rep.ReporteTexto()
    w.setPlainText("Pared  Fig. 5.3-1  fin\nsegunda línea sin citas")
    w.resize(600, 200)
    w.show()
    qapp.processEvents()
    QTest.mouseClick(w.viewport(), Qt.LeftButton, Qt.NoModifier, _centro_de(w, "5.3-1"))
    assert abiertas == ["fig:5.3-1"]
    QTest.mouseClick(w.viewport(), Qt.LeftButton, Qt.NoModifier, _centro_de(w, "segunda"))
    assert abiertas == ["fig:5.3-1"]
    w.close()


def test_arrastrar_para_seleccionar_no_abre_la_cita(qapp, monkeypatch):
    abiertas = []
    monkeypatch.setattr(rep, "abrir_cita", lambda parent, cita: abiertas.append(cita))
    w = rep.ReporteTexto()
    w.setPlainText("Art. 5.2.2 y más texto")
    w.resize(600, 100)
    w.show()
    qapp.processEvents()
    inicio, fin = _centro_de(w, "Art"), _centro_de(w, "texto")
    QTest.mousePress(w.viewport(), Qt.LeftButton, Qt.NoModifier, inicio)
    QTest.mouseMove(w.viewport(), fin)
    QTest.mouseRelease(w.viewport(), Qt.LeftButton, Qt.NoModifier, fin)       # termina sobre texto, con selección
    assert w.textCursor().hasSelection() and abiertas == []
    w.close()


def test_el_cursor_cambia_sobre_una_cita(qapp):
    w = rep.ReporteTexto()
    w.setPlainText("Fig. 5.3-1 y nada")
    w.show()
    qapp.processEvents()
    assert w.cita_bajo(_centro_de(w, "5.3-1")).clave == "fig:5.3-1"
    assert w.cita_bajo(_centro_de(w, "nada")) is None
    w.close()


def test_abrir_cita_sin_pdf_avisa(qapp, monkeypatch):
    mensajes = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: mensajes.append(a[1])))
    monkeypatch.setattr(vis.reglamento, "pagina_de_cita",
                        lambda c, *a, **k: (_ for _ in ()).throw(FileNotFoundError("falta el PDF")))
    vis.abrir_cita(None, Cita("art", "5.3.2", 0, 1))
    assert mensajes == ["No se encontró el PDF"]


def test_abrir_cita_no_ubicada_explica_como_cargarla(qapp, monkeypatch):
    mensajes = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: mensajes.append(a[2])))
    monkeypatch.setattr(vis.reglamento, "pagina_de_cita", lambda c, *a, **k: None)
    vis.abrir_cita(None, Cita("fig", "5.3-6", 0, 1))
    assert "paginas_reglamento.json" in mensajes[0] and "fig:5.3-6" in mensajes[0]


def test_abrir_cita_ubicada_abre_el_visor_en_esa_pagina(qapp, monkeypatch):
    abiertos = []
    monkeypatch.setattr(vis.reglamento, "pagina_de_cita", lambda c, *a, **k: 184)
    monkeypatch.setattr(vis.reglamento, "total_paginas", lambda *a, **k: 292)
    monkeypatch.setattr(vis, "VisorPagina", lambda titulo, pagina, parent, total=None: type(
        "V", (), {"exec": lambda self: abiertos.append((titulo, pagina, total))})())
    vis.abrir_cita(None, Cita("fig", "5.3-1", 0, 1))
    assert abiertos == [("CIRSOC 102-25 — Fig. 5.3-1 (página 184)", 184, 292)]


def test_visor_navega_entre_paginas_y_respeta_los_limites(qapp):
    from ui.reglamento import _pymupdf
    fitz = _pymupdf()
    llamadas = []

    def renderizar(n):
        llamadas.append(n)
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 30), False)
        pix.clear_with(200)
        return pix.tobytes("png")

    v = vis.VisorPagina("t", 2, None, renderizar=renderizar, total=3)
    assert v.pagina == 2
    v.ir_a(3)
    v.ir_a(4)                                              # fuera de rango: se ignora
    v.ir_a(0)
    assert v.pagina == 3 and llamadas == [2, 3]
    assert "Página 3 de 3" in v._etiqueta.text()
    v.close()


def test_doble_clic_en_una_celda_con_cita_abre_el_reglamento(qapp, monkeypatch):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem
    abiertas = []
    monkeypatch.setattr(rep, "abrir_cita", lambda parent, cita: abiertas.append(cita.clave))
    t = QTableWidget(2, 2)
    t.setItem(0, 1, QTableWidgetItem("Ec. 5.3-1, Fig. 5.3-2B"))
    t.setItem(1, 1, QTableWidgetItem("sin cita"))
    rep.conectar_citas_en_tabla(t)
    t.cellDoubleClicked.emit(0, 1)
    t.cellDoubleClicked.emit(1, 1)
    t.cellDoubleClicked.emit(0, 0)                         # celda vacía: no hace nada
    assert abiertas == ["fig:5.3-2B"]


def test_las_tablas_de_fuente_de_las_pestanas_tienen_el_doble_clic(qapp, monkeypatch):
    from ui.main_window import MainWindow
    abiertas = []
    monkeypatch.setattr(rep, "abrir_cita", lambda parent, cita: abiertas.append(cita.clave))
    w = MainWindow()
    w.edificio_cr.tabla.cellDoubleClicked.emit(0, 7)       # columna «Fuente» de la primera fila: pared, Fig. 5.3-1
    assert abiertas == ["fig:5.3-1"]
    w.silos.tablas["C&R paredes"].cellDoubleClicked.emit(0, 3)
    assert abiertas[-1] == "fig:5.10-1"
    w.otras.tabla.cellDoubleClicked.emit(0, 3)             # «Ec. 4.5-2, Art. 4.5.1»
    assert abiertas[-1] == "art:4.5.1"
    w.close()


def test_verificar_citas_junta_las_citas_de_todos_los_reportes(qapp):
    from ui.verificar_citas import citas_de_los_reportes
    claves = set(citas_de_los_reportes())
    # una de cada tipología: edificio SPRFV, C&R, cartel, cubierta aislada, silos, paneles, otras estructuras
    assert {"fig:5.3-1", "fig:4.4-1", "fig:5.5-1", "fig:5.10-1", "art:4.5.1", "tabla:1.11-1"} <= claves
    assert len(claves) > 25


def test_todas_las_citas_de_los_reportes_tienen_pagina_verificada(qapp):
    """Cada cita de los reportes tiene su página FÍSICA verificada a mano (renderizando el PDF) en
    `paginas_reglamento.json`; así el enlace funciona aunque cambie la heurística del índice. Si se agrega una
    cita nueva a un reporte, ubicarla con `python -m ui.verificar_citas`, confirmarla viendo la página y cargarla."""
    from ui.verificar_citas import citas_de_los_reportes
    faltan = set(citas_de_los_reportes()) - set(rg.semillas())
    assert not faltan, f"Sin página verificada en paginas_reglamento.json: {sorted(faltan)}"


def test_verificar_citas_sin_pdf_avisa(monkeypatch, capsys, tmp_path):
    from ui import verificar_citas
    monkeypatch.setattr(verificar_citas.reglamento, "RUTA_REGLAMENTO", tmp_path / "no.pdf")
    assert verificar_citas.main() == 1
    assert "No está el PDF" in capsys.readouterr().err


def test_verificar_citas_con_pdf_sintetico(monkeypatch, capsys, tmp_path):
    from ui import verificar_citas
    pdf = tmp_path / "r.pdf"
    _pdf_sintetico(pdf, ["Figura 5.3-1 Paredes\n4.5.1 Estructuras sobre techos"])
    monkeypatch.setattr(verificar_citas.reglamento, "RUTA_REGLAMENTO", pdf)
    monkeypatch.setattr(rg, "RUTA_REGLAMENTO", pdf)
    monkeypatch.setattr(rg, "ARCHIVO_INDICE", tmp_path / "c.json")
    monkeypatch.setattr(rg, "semillas", lambda: {})          # el repo ya tiene todas las citas verificadas
    monkeypatch.setattr(rg, "construir_indice", lambda ruta=pdf, cache=None: rg.indexar_paginas(["Figura 5.3-1 Paredes\n4.5.1 Estructuras"]))
    rg.olvidar_indice()
    assert verificar_citas.main() == 2                       # la mayoría de las citas no está en el PDF sintético
    salida = capsys.readouterr().out
    assert "SIN UBICAR" in salida and "Art. 4.5.1" in salida and "citas ubicadas" in salida
    rg.olvidar_indice()
