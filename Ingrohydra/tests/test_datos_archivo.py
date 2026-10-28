"""Guardar/abrir datos de entrada en las 4 pestañas (Archivo > Guardar datos / Abrir datos)."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
_SHARED = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from PySide6.QtWidgets import QApplication, QTableWidgetItem  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def test_guardar_y_abrir_restaura_las_cuatro_pestañas(qapp, tmp_path):
    a = MainWindow()
    canales, bajantes, conductales, presion = (a.tabs.widget(i) for i in range(4))
    canales.rect_base.setValue(0.62)
    canales.pendiente.setValue(0.0123)
    bajantes.factor_llenado.setValue(0.2)
    bajantes.tabla.setItem(0, 0, QTableWidgetItem("Bajada Norte"))
    bajantes.tabla.setItem(0, 1, QTableWidgetItem("7.5"))
    conductales.tabla.setItem(0, 1, QTableWidgetItem("33"))
    presion.longitud.setValue(321.0)
    a.identificacion._edits["Obra"].setText("Nave 9")
    ruta = str(tmp_path / "caso.json")
    a.gestor_datos.guardar_en(ruta)

    b = MainWindow()
    avisos = b.gestor_datos.abrir_desde(ruta)
    assert avisos == []
    canales2, bajantes2, conductales2, presion2 = (b.tabs.widget(i) for i in range(4))
    assert canales2.rect_base.value() == pytest.approx(0.62)
    assert canales2.pendiente.value() == pytest.approx(0.0123)
    assert bajantes2.factor_llenado.value() == pytest.approx(0.2)
    assert bajantes2.tabla.item(0, 0).text() == "Bajada Norte" and bajantes2.tabla.item(0, 1).text() == "7.5"
    assert conductales2.tabla.item(0, 1).text() == "33"
    assert presion2.longitud.value() == pytest.approx(321.0)
    assert b.identificacion.datos()["Obra"] == "Nave 9"
    # y lo abierto se puede calcular
    bajantes2._calcular()
    assert bajantes2.tabla_resultado.rowCount() == 1


def test_el_menu_archivo_tiene_guardar_y_abrir(qapp):
    a = MainWindow()
    textos = [acc.text() for acc in a.menuBar().actions()[0].menu().actions()]
    assert "Guardar datos…" in textos and "Abrir datos…" in textos


def test_aviso_de_llenado_por_encima_del_recomendado(qapp):
    a = MainWindow()
    baj = a.tabs.widget(1)
    baj.factor_llenado.setValue(0.33)
    assert baj.aviso_llenado.isHidden()
    baj.factor_llenado.setValue(1.0)
    assert not baj.aviso_llenado.isHidden() and "6." in baj.aviso_llenado.text()
    baj.factor_llenado.setValue(0.2)
    assert baj.aviso_llenado.isHidden()
