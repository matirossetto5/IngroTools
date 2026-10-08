"""Interfaz PySide6 de Cartel. Offscreen; se salta si PySide6 no está."""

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
from ui import modelo_cartel
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.cartel
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


def _col(p, c):
    return [p.tabla.item(r, c).text() for r in range(p.tabla.rowCount())]


def test_armar_args_cartel_por_defecto_y_errores():
    a = modelo_cartel.armar_args_cartel(dict(modelo_cartel.VALORES_POR_DEFECTO))
    assert (a.ancho, a.altura_cartel, a.altura_superior, a.epsilon) == (10.0, 3.0, 8.0, 1.0)
    assert a.g is None and a.espesor is None and a.caras_cerradas is False
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo_cartel.armar_args_cartel({**modelo_cartel.VALORES_POR_DEFECTO, "ancho": "x"})


def test_abre_y_calcula_con_los_valores_por_defecto(pagina):
    assert pagina._resultado is not None and pagina.lbl_error.text() == ""
    assert _col(pagina, 0)[:2] == ["A", "B"] and "C" in _col(pagina, 0)
    assert "Caso C obligatorio" in pagina.lbl_resumen.text()
    assert "Ec. 4.4-1" in pagina.reporte.toPlainText()
    assert len(pagina.figura.axes) == 1


def test_franja_sin_valor_se_ve_en_rojo_con_su_explicacion(pagina):
    filas = [(r, t) for r, t in enumerate(_col(pagina, 5)) if "sin valor" in t]
    assert filas and pagina.tabla.item(filas[0][0], 4).text() == "—"


def test_ancho_chico_no_tiene_caso_c(pagina):
    pagina._edits["ancho"].setText("5")
    assert pagina.calcular() and _col(pagina, 0) == ["A", "B"]
    assert "obligatorio" not in pagina.lbl_resumen.text()


def test_espesor_solo_con_dos_caras_cerradas(pagina):
    assert not pagina._edits["espesor"].isEnabled()
    pagina.check_caras.setChecked(True)
    assert pagina._edits["espesor"].isEnabled()
    pagina.calcular()
    assert "espesor" in pagina.lbl_error.text()          # falta t
    pagina._edits["espesor"].setText("0.5")
    assert pagina.calcular() and pagina._resultado.factor_caras_cerradas < 1.0
    pagina.check_caras.setChecked(False)
    assert pagina._edits["espesor"].text() == "" and pagina.calcular()


def test_dato_invalido_se_muestra_en_el_panel_sin_dialogo(pagina, dialogos):
    pagina._edits["altura_cartel"].setText("20")
    assert pagina.calcular() is False
    assert "no puede superar" in pagina.lbl_error.text() and pagina.tabla.rowCount() == 0
    assert len(pagina.figura.axes) == 1                  # el esquema muestra el aviso
    pagina._edits["altura_cartel"].setText("3")
    assert pagina.calcular() and dialogos == []


def test_no_hay_selector_de_cerramiento(pagina):
    assert "clasificacion" not in pagina._combos and "ciudad" in pagina._combos


def test_ciudad_completa_v(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"


def test_restablecer(pagina):
    pagina._edits["v"].setText("30")
    pagina.check_caras.setChecked(True)
    pagina.restablecer()
    assert pagina.valores()["v"] == "45" and not pagina.check_caras.isChecked()


def test_exportar_pdf_y_con_datos_invalidos(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "cartel.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)
    pagina._edits["ancho"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a for a in dialogos)
