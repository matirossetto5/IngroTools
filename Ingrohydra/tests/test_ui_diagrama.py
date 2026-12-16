"""Smoke test de los esquemas en vivo migrados a PySide6 (`ui/widgets/diagrama.py`
y su uso en `ui/pages/canales_page.py` y `ui/pages/conductales_page.py`).

Corre sin display (offscreen). Se salta completo si PySide6 no está
instalado -- es la dependencia opcional del extra `ui`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

# `ingro_brand` vive en shared/, en la raíz del monorepo -- mismo mecanismo
# que ui/app.py.
_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication, QTableWidgetItem

from ui.pages.canales_page import CanalesPage
from ui.pages.conductales_page import ConductalesPage
from ui.widgets.diagrama import DiagramaCanal, DiagramaCaptacion, DiagramaConductales


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def test_diagrama_canal_rectangular_sin_excepcion(qapp):
    d = DiagramaCanal()
    d.resize(400, 300)
    d.mostrar("Canal rectangular",
             {"base": 0.48, "tirante": 0.07, "altura_izq": 0.14,
              "altura_der": 0.14, "pestana_izq": 0.02, "pestana_der": 0.0},
             verifica=True)
    d.grab()  # fuerza un paintEvent real


def test_diagrama_canal_trapezoidal_y_circular_sin_excepcion(qapp):
    d = DiagramaCanal()
    d.resize(400, 300)
    d.mostrar("Canal trapezoidal", {"base": 0.4, "tirante": 0.075, "talud": 0.67,
                                    "altura": 0.15}, verifica=False)
    d.grab()
    d.mostrar("Canal circular", {"diametro": 0.20, "grado": 0.7}, verifica=None)
    d.grab()
    d.limpiar()
    d.grab()


def test_diagrama_captacion_sin_excepcion(qapp):
    d = DiagramaCaptacion()
    d.resize(500, 220)
    d.mostrar(304.0, 200.0, 3, 28.15, 9.38, verifica=True, subtitulo="3 tramos")
    d.grab()
    d.limpiar()
    d.grab()


def test_diagrama_conductales_sin_excepcion(qapp):
    from ingrohydra.procedimientos import conductales as proc
    tramos = [
        proc.TramoConductal(nombre=f"{i + 1}d", longitud=7.5, ancho_influencia=15,
                            largo_influencia=12.948, diametro_mm=None, pendiente=0.01,
                            n=0.009, cantidad=1, cota_proyecto=0.0,
                            cota_inicial=-0.20 if i == 0 else None)
        for i in range(4)
    ]
    resultados = proc.calcular_red(tramos, 100.0)
    d = DiagramaConductales()
    d.resize(700, 280)
    d.mostrar(resultados, {"I": 100.0, "S": 0.01, "n": 0.009, "cantidad": 1})
    d.grab()


def test_canales_page_calcular_actualiza_diagramas(qapp):
    page = CanalesPage()
    page._calcular()
    assert page.diagrama_canal._estado is not None
    assert page.diagrama_captacion._estado is not None


def test_conductales_page_calcular_actualiza_diagrama(qapp):
    page = ConductalesPage()
    page.tabla.setItem(0, 9, QTableWidgetItem("-0.20"))  # cota inicial del primer tramo
    page._calcular()
    assert page.diagrama_perfil._res is not None


def test_diagrama_bajantes_sin_excepcion(qapp):
    from ingrohydra.procedimientos import bajantes as proc
    from ui.widgets.diagrama import DiagramaBajantes
    resultados = proc.dimensionar_tramos([("B1", 0.003), ("B2", 0.009), ("B3", 0.5)], 0.33)
    d = DiagramaBajantes()
    d.resize(700, 300)
    d.mostrar(resultados, 0.33)
    d.grab()
    d.mostrar(resultados * 4, 0.2)   # más bajadas que las que entran: se avisa
    d.grab()
    d.limpiar()
    d.grab()


def test_diagrama_presion_sin_excepcion(qapp):
    from ingrohydra.procedimientos import presion as proc
    from ui.widgets.diagrama import DiagramaPresion
    d = DiagramaPresion()
    d.resize(700, 280)
    d.mostrar(proc.calcular_tramo(50.0, 200.0, 100.0, "Hierro galvanizado", suma_k=3.0), cumple=True)
    d.grab()
    d.mostrar(proc.calcular_tramo(50.0, 100.0, 100.0, "Hierro galvanizado"), cumple=False)
    d.grab()


def test_paginas_bajantes_y_presion_dibujan_el_esquema(qapp):
    from ui.pages.bajantes_page import BajantesPage
    from ui.pages.presion_page import PresionPage
    b = BajantesPage()
    b._calcular()
    assert b.diagrama._res and b.tabs.tabText(0) == "Esquema"
    pr = PresionPage()
    pr._calcular()
    assert pr.diagrama._res is not None


def test_esquemas_se_limpian_si_el_calculo_falla(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from ui.pages.bajantes_page import BajantesPage
    from ui.pages.presion_page import PresionPage
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    b = BajantesPage()
    b._calcular()
    assert b.diagrama._res
    b.tabla.item(0, 1).setText("abc")
    b._calcular()
    assert b.diagrama._res is None
    pr = PresionPage()
    pr._calcular()
    assert pr.diagrama._res is not None
    pr.diametro.setCurrentText("xyz")
    pr._calcular()
    assert pr.diagrama._res is None


def test_esquemas_van_a_la_memoria_con_el_estado_del_calculo(qapp, monkeypatch):
    """Cada pestaña lleva sus esquemas a la memoria (PDF/Word) como figuras, con lo que se calculó aunque después
    cambie la pantalla."""
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail(f"aviso inesperado: {a[2:]}"))

    from ui.pages.bajantes_page import BajantesPage
    from ui.pages.conductales_page import ConductalesPage
    from ui.pages.presion_page import PresionPage
    conductales = ConductalesPage()
    conductales.tabla.setItem(0, 9, QTableWidgetItem("-0.20"))  # cota inicial del primer tramo
    for pagina, n in ((CanalesPage(), 2), (BajantesPage(), 1), (conductales, 1), (PresionPage(), 1)):
        assert pagina.memoria_actual() is None
        pagina._calcular()
        figuras = [b for b in pagina.memoria_actual().bloques if b.tipo == "figura"]
        assert len(figuras) == n
        assert all(b.imagen.ndim == 3 and b.imagen.shape[2] == 4 and b.imagen.std() > 0 for b in figuras)
        assert pagina.memoria_actual().bloques[0].tipo == "titulo"
        assert pagina.memoria_actual().bloques[1].tipo == "figura"  # el esquema, debajo del título
    pr = PresionPage()
    pr._calcular()
    pr.diagrama.limpiar()  # la pantalla cambia después de calcular: la memoria conserva el esquema calculado
    assert any(b.tipo == "figura" for b in pr.memoria_actual().bloques)


def test_memoria_completa_trae_los_esquemas_de_cada_pestana(qapp, monkeypatch):

    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail(f"aviso inesperado: {a[2:]}"))
    from ui.main_window import MainWindow
    v = MainWindow()
    v.tabs.widget(2).tabla.setItem(0, 9, QTableWidgetItem("-0.20"))
    for i in range(4):
        v.tabs.widget(i)._calcular()
    figuras = [b.texto for b in v.memoria_completa().bloques if b.tipo == "figura"]
    assert len(figuras) == 5 and "Perfil longitudinal de la red" in figuras
