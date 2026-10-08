"""Smoke test del panel «Base combinada» de la interfaz PySide6 (offscreen)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication

from fundar.ui import controlador as ctrl
from fundar.ui_pyside.pages.combinada_page import CombinadaPage


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def test_precarga_hipotesis_por_defecto(qapp):
    p = CombinadaPage()
    assert len(p._hipotesis) >= 1
    assert p._tabla.rowCount() == len(p._hipotesis)
    assert p._tabla.columnCount() == 2 + 5 * 2


def test_calculo_muestra_resultado(qapp):
    p = CombinadaPage()
    p._calcular()
    assert p._resultado is not None
    assert "VERIFICA" in p._lbl_estado.text()
    texto = p._texto.toPlainText()
    assert "Bloque A" in texto and "Bloque B" in texto


def test_roundtrip_conserva_campos_sin_widget(qapp):
    p = CombinadaPage()
    datos = p.obtener_datos()
    assert datos["campos"]["superficie_junta"] == "no_rugoso"
    p.cargar_datos(datos["campos"], datos["hipotesis"], nombre_fundacion="BC-99")
    assert p._nombre_fundacion == "BC-99"
    assert p.obtener_datos()["campos"] == datos["campos"]


def test_edicion_de_celda_actualiza_hipotesis(qapp):
    p = CombinadaPage()
    p._tabla.item(0, 4).setText("-123")
    assert p._hipotesis[0]["Rz_1"] == "-123"


def test_cambiar_n_columnas_y_no_resucitar_datos(qapp):
    p = CombinadaPage()
    p._spin_n.setValue(3)
    p._aplicar_n_columnas()
    assert p._tabla.columnCount() == 2 + 5 * 3
    assert p._widgets["bx_3"].text() == "0.4"
    p._widgets["bx_3"].setText("9")
    p._spin_n.setValue(2)
    p._aplicar_n_columnas()
    assert "bx_3" not in p._widgets and "bx_3" not in p.obtener_datos()["campos"]
    p._spin_n.setValue(3)
    p._aplicar_n_columnas()
    assert p._widgets["bx_3"].text() == "0.4"


def test_cargar_otro_n_columnas(qapp):
    p = CombinadaPage()
    p.cargar_datos(ctrl.campos_por_defecto_combinada(4), ctrl.hipotesis_por_defecto_combinada(4))
    assert p._n_columnas == 4 and p._spin_n.value() == 4
    assert p._tabla.columnCount() == 2 + 5 * 4
    p.cargar_datos(ctrl.campos_por_defecto_combinada(2), [])
    assert p._n_columnas == 2


def test_calculo_con_cuatro_columnas(qapp):
    p = CombinadaPage()
    p.cargar_datos(ctrl.campos_por_defecto_combinada(4), ctrl.hipotesis_por_defecto_combinada(4))
    p._calcular()
    assert p._resultado is not None
    assert "4 columnas" in p._lbl_estado.text()
