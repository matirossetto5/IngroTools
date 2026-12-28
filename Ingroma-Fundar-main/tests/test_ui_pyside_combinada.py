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

from fundar import controlador as ctrl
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


def test_esquemas_y_vista3d_tras_calcular(qapp):
    p = CombinadaPage()
    assert p.esquemas.canvas is None            # sin calcular: aviso, no dibujo
    p._calcular()
    for clave in p.esquemas.vistas_disponibles():
        p.esquemas.set_vista(clave)
        assert p.esquemas.canvas is not None, clave
    assert "diagramas" in p.esquemas.vistas_disponibles()
    assert len(p.vista3d.ax.collections) > 0
    assert "columnas" in p.vista3d.ax.get_title()


def test_esquemas_troncos_combinada(qapp):
    p = CombinadaPage()
    datos = p.obtener_datos()
    campos = datos["campos"]
    for i in (1, 2):
        campos[f"tronco_n_esquina_{i}"] = "4"
        campos[f"tronco_de_esq_{i}"] = "0.016"
    p.cargar_datos(campos, datos["hipotesis"])
    p._calcular()
    assert {"tronco_seccion", "tronco_x", "tronco_y"} <= set(p.esquemas.vistas_disponibles())
    p.esquemas.set_vista("tronco_y")
    assert p.esquemas.canvas is not None
    # Cargar otros datos borra el resultado y los dibujos.
    p.cargar_datos(campos, datos["hipotesis"])
    assert p.esquemas.canvas is None


def test_los_resultados_siempre_corresponden_a_los_datos(qapp, tmp_path, monkeypatch):
    """Antes, editar un dato después de calcular dejaba en pantalla —y en la memoria exportada— el cálculo viejo."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    p = CombinadaPage()
    p.tabs.setCurrentIndex(2)                                   # entrar a «Resultado» calcula
    assert p._resultado is not None
    p.tabs.setCurrentIndex(0)
    p._widgets["h"].setText("0.8")
    p.tabs.setCurrentIndex(3)
    assert p._resultado.entrada["base"].h == 0.8

    p._widgets["h"].setText("0.9")                              # exportar sin volver a calcular
    ruta = tmp_path / "bc.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(ruta), "")))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    p._exportar("txt")
    assert "×0.9 m" in ruta.read_text(encoding="utf-8")

    p._widgets["h"].setText("")                                 # dato incompleto: no queda el resultado viejo
    p.tabs.setCurrentIndex(5)
    assert p._resultado is None and "h" in p._lbl_estado.text()


def test_computos_de_la_base_combinada(qapp):
    p = CombinadaPage()
    p.tabs.setCurrentIndex(5)
    rubros = [p.computos.arbol.topLevelItem(i).text(0) for i in range(p.computos.arbol.topLevelItemCount())]
    assert rubros == ["Movimiento de suelos", "Hormigón", "Encofrado", "Acero"]
