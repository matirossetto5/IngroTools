"""Interfaz PySide6 de Cubierta aislada. Offscreen; se salta si PySide6 no está."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

_SHARED = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from ui import modelo_cubierta_aislada as modelo
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.cubierta_aislada
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


def _col(tabla, c):
    return [tabla.item(r, c).text() for r in range(tabla.rowCount())]


def test_armar_args_por_defecto_y_errores():
    a = modelo.armar_args_cubierta_aislada(dict(modelo.VALORES_POR_DEFECTO))
    assert (a.L, a.B, a.h, a.theta, a.forma, a.bloqueo) == (12.0, 20.0, 5.0, 15.0, "dos_aguas", False)
    assert a.areas == [1.0, 5.0, 10.0, 50.0] and a.g is None
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo.armar_args_cubierta_aislada({**modelo.VALORES_POR_DEFECTO, "h": "x"})
    with pytest.raises(ErrorEntrada, match="Forma"):
        modelo.armar_args_cubierta_aislada({**modelo.VALORES_POR_DEFECTO, "forma": "x"})


def test_abre_y_calcula(pagina):
    assert pagina._resultado is not None and pagina.lbl_error.text() == ""
    assert pagina.tabla_sprfv.rowCount() == 10 and pagina.tabla_cr.rowCount() == 3 * 4
    assert "qh = " in pagina.lbl_resumen.text()
    assert "Ec. 5.5-1" in pagina.reporte.toPlainText()


def test_las_tablas_agrupan_por_direccion_y_zona(pagina):
    assert _col(pagina.tabla_sprfv, 0)[0] == "γ = 0° / 180°"
    assert _col(pagina.tabla_sprfv, 0)[1] == ""
    assert [z for z in _col(pagina.tabla_cr, 0) if z] == ["1", "2", "3"]


def test_cambiar_de_forma_agrega_direcciones(pagina):
    assert pagina.combo_direccion.count() == 2
    pagina._forma.setCurrentIndex(pagina._forma.findData("vertiente_unica"))
    assert pagina.calcular()
    assert [pagina.combo_direccion.itemText(i) for i in range(pagina.combo_direccion.count())] == [
        "γ = 0°", "γ = 180°", "γ = 90° / 270° (paralelo)"]


def test_bloqueo_cambia_el_resultado(pagina):
    sin = _col(pagina.tabla_sprfv, 4)
    pagina.check_bloqueo.setChecked(True)
    assert pagina.calcular() and _col(pagina.tabla_sprfv, 4) != sin


def test_el_esquema_sigue_a_los_selectores(pagina):
    pagina.combo_direccion.setCurrentIndex(1)
    pagina.combo_caso.setCurrentText("B")
    assert "paralelo" in pagina.figura.axes[0].get_title() and "Caso B" in pagina.figura.axes[0].get_title()


def test_fuera_de_alcance_muestra_el_error_en_el_panel_sin_dialogo(pagina, dialogos):
    pagina._edits["h"].setText("1")                       # h/L = 0,08
    assert pagina.calcular() is False
    assert "h/L" in pagina.lbl_error.text() and pagina.tabla_sprfv.rowCount() == 0
    assert pagina.combo_direccion.count() == 0
    pagina._edits["h"].setText("5")
    assert pagina.calcular() and dialogos == []


def test_aviso_de_theta_chico_se_muestra(pagina):
    pagina._edits["theta"].setText("3")
    pagina.calcular()
    assert "2.4.3.1" in pagina.lbl_avisos.text()


def test_ciudad_completa_v_y_no_hay_cerramiento(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"
    assert "clasificacion" not in pagina._combos


def test_restablecer(pagina):
    pagina._edits["v"].setText("30")
    pagina._forma.setCurrentIndex(pagina._forma.findData("vertiente_unica"))
    pagina.check_bloqueo.setChecked(True)
    pagina.restablecer()
    assert pagina.valores()["v"] == "45" and pagina.valores()["forma"] == "dos_aguas"
    assert not pagina.check_bloqueo.isChecked()


def test_exportar_pdf_y_con_datos_invalidos(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "ca.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)
    pagina._edits["areas"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a for a in dialogos)
