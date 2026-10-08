"""Interfaz PySide6 de C&R de Edificio. Offscreen; se salta si PySide6 no está."""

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
from ui import modelo_cr
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.cr_edificio
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


def _celdas(p, columna):
    return [p.tabla.item(r, columna).text() for r in range(p.tabla.rowCount())]


# --------------------------------------------------------------- modelo (sin Qt)
def test_armar_args_cr_por_defecto():
    a = modelo_cr.armar_args_cr(dict(modelo_cr.VALORES_POR_DEFECTO))
    assert (a.cumbrera, a.altura, a.theta, a.v) == (40.0, 8.0, 15.0, 45.0)
    assert a.areas == [1.0, 5.0, 10.0, 50.0] and a.con_voladizo is False


def test_armar_args_cr_errores():
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo_cr.armar_args_cr({**modelo_cr.VALORES_POR_DEFECTO, "altura": "x"})
    with pytest.raises(ErrorEntrada, match="Forma de cubierta"):
        modelo_cr.armar_args_cr({**modelo_cr.VALORES_POR_DEFECTO, "forma_cubierta": "x"})
    with pytest.raises(ErrorEntrada, match="área"):
        modelo_cr.armar_args_cr({**modelo_cr.VALORES_POR_DEFECTO, "areas": ""})


# ------------------------------------------------------------------------ página
def test_la_ventana_tiene_la_pestana_y_calcula_al_abrir(pagina):
    assert pagina._resultado is not None and pagina.lbl_error.text() == ""
    # 2 zonas de pared + 3 de cubierta (θ = 15°, Fig. 5.3-2B) × 4 áreas
    assert pagina.tabla.rowCount() == (2 + 3) * 4
    assert "qh = " in pagina.lbl_resumen.text()
    assert "Pared — zona 4" in pagina.reporte.toPlainText()


def test_tabla_agrupa_por_elemento(pagina):
    elementos = _celdas(pagina, 0)
    assert elementos[0] == "Pared — zona 4" and elementos[1] == ""          # solo el primero de cada grupo
    assert [e for e in elementos if e] == [
        "Pared — zona 4", "Pared — zona 5", "Cubierta — zona 1", "Cubierta — zona 2",
        "Cubierta — zona 3"]
    assert _celdas(pagina, 2)[:4] == ["1", "5", "10", "50"]


def test_cambiar_forma_y_pendiente_actualiza_las_zonas(pagina):
    pagina._edits["theta"].setText("5")
    assert pagina.calcular()
    assert "Fig. 5.3-2A" in _celdas(pagina, 1)[8]
    assert "Cubierta — zona 1'" in _celdas(pagina, 0)
    pagina._forma.setCurrentIndex(pagina._forma.findData("vertiente_unica"))
    pagina._edits["theta"].setText("8")
    pagina.calcular()
    assert "Cubierta — zona 3'" in _celdas(pagina, 0)


def test_voladizo_cambia_el_resultado(pagina):
    pagina._edits["theta"].setText("5")
    pagina.calcular()
    sin = pagina._resultado.filas
    pagina.check_voladizo.setChecked(True)
    pagina.calcular()
    assert pagina._resultado.filas != sin


def test_dato_invalido_muestra_el_error_en_el_panel_sin_dialogo(pagina, dialogos):
    pagina._edits["altura"].setText("25")
    assert pagina.calcular() is False
    assert "Parte 2" in pagina.lbl_error.text() and pagina.tabla.rowCount() == 0
    pagina._edits["altura"].setText("8")
    assert pagina.calcular() is True and pagina.lbl_error.text() == "" and dialogos == []


def test_restablecer(pagina):
    pagina._edits["v"].setText("30")
    pagina._forma.setCurrentIndex(pagina._forma.findData("cuatro_aguas"))
    pagina.check_voladizo.setChecked(True)
    pagina.restablecer()
    v = pagina.valores()
    assert v["v"] == "45" and v["forma_cubierta"] == "dos_aguas"
    assert not pagina.check_voladizo.isChecked()


def test_ciudad_completa_v(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"


def test_exportar_pdf(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "cr.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)


def test_exportar_con_datos_invalidos_avisa(pagina, tmp_path, monkeypatch, dialogos):
    pagina._edits["areas"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a and "área" in a for a in dialogos)
