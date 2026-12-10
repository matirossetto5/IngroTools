"""Vista guiada de la memoria (ui/widgets/memoria_html.py): estructura, ecuaciones, citas y fidelidad al texto."""

from __future__ import annotations

import html
import os
import re
from collections import Counter

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ui.widgets.memoria_html import a_html  # noqa: E402

MUESTRA = """\
══════════════════════════════════════════════════════════════
MEMORIA DE CÁLCULO — SPRFV DE EDIFICIO
══════════════════════════════════════════════════════════════
CIRSOC 102-25

1. DATOS DE ENTRADA
──────────────────────────────────────────────────────────────

  Planta                     : 40.00 m (cumbrera)
  Velocidad básica V         : 45.0 m/s

2. COEFICIENTES GENERALES (Cap. 1)
──────────────────────────────────────────────────────────────

  2.1 qh — Presión dinámica
      Fuente: Art. 1.13.2, Ec. 1.13-1.
      qh = 0,613 · Kh · Kzt · Kd · Ke · V²
      qh = 0,613 · 0.9541 · 1.000 · 0.850 · 1.0000 · 45.0² = 1006.6 N/m²

3. PRESIONES
──────────────────────────────────────────────────────────────

  Zona                                  Cp    p [kN/m²]
  --------------------------------------------------------
  Pared a barlovento (GCpi+)          0.80        0.503
  Pared a sotavento (GCpi+)          -0.50       -0.609

4. Observaciones
  · Valores sin verificación técnica externa.
"""


def _visible(pagina: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", pagina))


def test_estructura_pasos_ecuaciones_y_glosario():
    pagina, _ = a_html(MUESTRA)
    texto = _visible(pagina)
    assert "Memoria de cálculo" in texto and "Cómo leer esta memoria" in texto
    assert "Datos de entrada" in texto and "Coeficientes generales" in texto  # títulos legibles, no en mayúsculas
    for etiqueta in ("ECUACIÓN", "CÁLCULO", "DONDE"):
        assert etiqueta in texto
    assert "presión dinámica a la altura media de cubierta" in texto  # glosario de qh
    assert "1006.6 N/m²" in texto
    assert 'name="paso1"' in pagina and 'href="#paso2"' in pagina  # índice navegable


def test_las_citas_son_enlaces_y_se_pueden_apagar():
    pagina, citas = a_html(MUESTRA)
    assert any(c.clave == "art:1.13.2" for c in citas)
    assert 'href="cita:0"' in pagina
    sin, citas_sin = a_html(MUESTRA, citas_activas=False)
    assert "cita:" not in sin and not citas_sin


def test_tabla_real_con_columnas_alineadas():
    pagina, _ = a_html(MUESTRA)
    assert pagina.count("<th") == 3
    assert pagina.count("<tr") >= 3


def test_el_glosario_explica_cada_simbolo_una_sola_vez():
    pagina, _ = a_html(MUESTRA + "\n  2.2 qh otra vez\n      qh = 1.0 N/m²\n".replace("\n  2.2", "\n  2.2"))
    assert _visible(pagina).count("presión dinámica a la altura media de cubierta") == 1


def test_texto_irreconocible_no_rompe():
    pagina, _ = a_html("cualquier cosa\nque no tiene estructura =\n")
    assert "cualquier cosa" in _visible(pagina)
    pagina, _ = a_html("")
    assert pagina


def _numeros(texto: str) -> Counter:
    return Counter(re.findall(r"\d+(?:[.,]\d+)?", texto))


@pytest.mark.parametrize("modulo,clase", [
    ("edificio_cr_page", "EdificioCrPage"), ("cartel_page", "CartelPage"), ("cubierta_aislada_page", "CubiertaAisladaPage"),
    ("cubiertas_curvas_page", "CubiertasCurvasPage"), ("silos_page", "SilosPage"),
    ("otras_estructuras_page", "OtrasEstructurasPage"), ("paneles_solares_page", "PanelesSolaresPage"),
])
def test_la_vista_guiada_conserva_todos_los_numeros(modulo, clase):
    """Ninguna cifra de la memoria original se pierde ni se inventa al darle formato."""
    import importlib

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    pagina = getattr(importlib.import_module(f"ui.pages.{modulo}"), clase)()
    original = pagina.reporte.toPlainText()
    assert original.strip()
    guiada, _ = a_html(original)
    faltan = _numeros(original) - _numeros(_visible(guiada))
    assert not faltan, f"cifras que se perdieron al formatear: {dict(faltan)}"


def test_widget_alterna_vistas_y_conserva_el_texto_original():
    from PySide6.QtWidgets import QApplication

    from ui.widgets.reporte import MemoriaGuiada

    QApplication.instance() or QApplication([])
    w = MemoriaGuiada()
    w.setPlainText(MUESTRA)
    assert w.toPlainText() == MUESTRA  # lo que se exporta es el texto original
    assert w.pila.currentWidget() is w.navegador
    w.mostrar_guiada(False)
    assert w.pila.currentWidget() is w.texto and w.texto.toPlainText() == MUESTRA
    w.poner_citas_activas(False)
    assert w.document().property("sin_citas") is True


COMPARACION = """\
════════════════════════════════════════════════
COMPARACIÓN CUBIERTA AISLADA — CIRSOC 102-2005 vs CIRSOC 102-25
════════════════════════════════════════════════
  Las dos ediciones organizan los coeficientes de distinta forma (2005: global + zonas A-D por Cpn; 2025: CNW/CNL y
  zonas 1-3 por banda de área): se comparan las envolventes de presión sobre la cubierta.

                                  2005        2025      Var.
  qh [N/m²]                        913         915    +0.2 %
  SPRFV p máx [N/m²]               388        1296  +233.9 %
  C&R p mín [N/m²]                -1630       -1840   +12.9 %

  Variación sobre la magnitud: «+» = más carga en la 2025.
"""


def test_la_comparacion_2005_2025_es_una_tabla_con_variacion_coloreada():
    pagina, _ = a_html(COMPARACION)
    assert "Cómo leer esta comparación" in pagina
    assert pagina.count("<table") >= 3 and "<pre" not in pagina
    assert "2005" in pagina and "Var." in pagina
    assert "#9a3412" in pagina  # variación positiva (más carga en la 2025)
    faltan = _numeros(COMPARACION) - _numeros(_visible(pagina))
    assert not faltan, dict(faltan)


def test_memoria_incrusta_las_figuras():
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication

    from ui.widgets.reporte import MemoriaGuiada

    app = QApplication.instance() or QApplication([])
    pagina, _ = a_html(MUESTRA, True, [("Caso A", "fig:0")])
    assert 'src="fig:0"' in pagina and "Figuras del modelo" in pagina and "Figura 1." in pagina
    assert "<img" not in a_html(MUESTRA)[0]

    def fabrica(caso: str) -> QImage:
        img = QImage(300, 200, QImage.Format_ARGB32)
        img.fill(QColor("#c0392b"))
        return img

    m = MemoriaGuiada()
    m.resize(700, 500)
    m.setPlainText(MUESTRA)
    m.poner_figuras(["Caso A", "Caso B"], fabrica)
    assert "<img" not in m.navegador.toHtml()  # oculta: todavía no se dibujaron
    m.show()
    app.processEvents()
    assert m.navegador.toHtml().count("<img") == 2
    m.poner_figuras([], None)
    assert "<img" not in m.navegador.toHtml()


def test_figuras_van_en_su_paso_y_las_sueltas_al_principio():
    figuras = [("Caso A", "fig:0", 400, "Coeficientes"), ("Caso B", "fig:1", 400, "Presiones"),
               ("Caso C", "fig:2", 400, "no existe")]
    pagina, _ = a_html(MUESTRA, True, figuras)
    pos = {k: pagina.index(f'src="fig:{k}"') for k in range(3)}
    paso2, paso3 = (pagina.index(t) for t in ('name="paso2"', 'name="paso3"'))
    assert pagina.index('name="figuras"') < pos[2] < paso2 < pos[0] < paso3 < pos[1]  # C suelta; A en el 2; B en el 3
    assert pagina.count("Figuras del modelo") >= 2  # índice + bloque de las sueltas
    sin_sueltas, _ = a_html(MUESTRA, True, figuras[:2])
    assert 'name="figuras"' not in sin_sueltas
