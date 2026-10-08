"""Interfaz PySide6 de Paneles solares. Offscreen; se salta si PySide6 no está."""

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
from ui import modelo_paneles as modelo
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.paneles
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


def _modo(p, clave):
    p._modo.setCurrentIndex(p._modo.findData(clave))
    assert p.calcular()


# ------------------------------------------------------------ modelo (sin Qt)
def test_armar_args_ignora_los_campos_de_otra_modalidad():
    v = {**modelo.VALORES_POR_DEFECTO, "modo": "techo_paralelo", "Lc": "basura", "WL": "x"}
    a = modelo.armar_args_paneles(v)
    assert a.modo == "techo_paralelo" and a.h == 10.0 and a.areas == [1.0, 5.0, 10.0, 50.0]


def test_armar_args_errores():
    with pytest.raises(ErrorEntrada, match="Modalidad"):
        modelo.armar_args_paneles({**modelo.VALORES_POR_DEFECTO, "modo": "x"})
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo.armar_args_paneles({**modelo.VALORES_POR_DEFECTO, "Lp": "x"})
    with pytest.raises(ErrorEntrada, match="entero"):
        modelo.armar_args_paneles({**modelo.VALORES_POR_DEFECTO, "modo": "terreno", "filas": "3.5"})
    a = modelo.armar_args_paneles({**modelo.VALORES_POR_DEFECTO, "d1": "", "d2": "2.5"})
    assert a.d1 is None and a.d2 == 2.5


# ------------------------------------------------------------------------ página
def test_abre_con_techo_inclinado(pagina):
    assert pagina.modo() == "techo_inclinado" and pagina._resultado is not None
    assert pagina.tabla.rowCount() == 3 * 4
    assert [pagina.tabla.horizontalHeaderItem(c).text() for c in range(3)] == [
        "Zona / elemento", "A [m²]", "An"]
    assert "Ec. 4.5-5" in pagina.reporte.toPlainText()


def test_cada_modalidad_muestra_solo_sus_campos(pagina):
    # isHidden(): la pestaña puede no ser la visible, pero las filas ocultas lo están explícitamente.
    assert not pagina._edits["Lp"].isHidden() and pagina._edits["Lc"].isHidden()
    assert not pagina.check_lp.isHidden() and pagina.check_voladizo.isHidden()
    _modo(pagina, "techo_paralelo")
    assert not pagina._forma.isHidden() and not pagina.check_voladizo.isHidden()
    assert pagina._edits["Lp"].isHidden() and pagina.check_lp.isHidden()
    _modo(pagina, "terreno")
    assert not pagina._edits["Lc"].isHidden() and pagina._edits["d0"].isHidden()
    assert pagina._forma.isHidden()


def test_al_cambiar_de_modalidad_se_ajustan_los_defectos(pagina):
    _modo(pagina, "terreno")
    assert pagina._edits["h"].text() == "1.8" and pagina._edits["omega"].text() == "10"
    _modo(pagina, "techo_paralelo")
    assert pagina._edits["h"].text() == "10" and pagina._edits["omega"].text() == "1"
    assert pagina._edits["h2"].text() == "0.2"


def test_terreno_tiene_las_columnas_de_fuerza_y_momento_y_el_aviso(pagina):
    _modo(pagina, "terreno")
    cols = [pagina.tabla.horizontalHeaderItem(c).text() for c in range(pagina.tabla.columnCount())]
    assert "±Fn [kN]" in cols and "±Mc [kN·m]" in cols
    assert "ESTÁTICO" in pagina.lbl_avisos.text() and "4.5.5.1" in pagina.lbl_condiciones.text()
    assert pagina.tabla.rowCount() == 2 * 4


def test_techo_paralelo_cambia_con_la_forma(pagina):
    _modo(pagina, "techo_paralelo")
    antes = pagina.tabla.rowCount()
    pagina._forma.setCurrentIndex(pagina._forma.findData("vertiente_unica"))
    pagina._edits["theta_techo"].setText("8")
    assert pagina.calcular() and pagina.tabla.rowCount() != antes      # zonas 1,2,2',3,3'


def test_exposicion_cambia_el_resultado_en_techo_inclinado(pagina):
    expuesto = [pagina.tabla.item(r, 5).text() for r in range(pagina.tabla.rowCount())]
    pagina.check_lp.setChecked(False)
    assert pagina.calcular()
    assert [pagina.tabla.item(r, 5).text() for r in range(pagina.tabla.rowCount())] != expuesto


def test_dato_invalido_se_muestra_en_el_panel_sin_dialogo(pagina, dialogos):
    pagina._edits["omega"].setText("50")
    assert pagina.calcular() is False
    assert "35°" in pagina.lbl_error.text() and pagina.tabla.rowCount() == 0 and dialogos == []
    pagina._edits["omega"].setText("10")
    assert pagina.calcular() and pagina.lbl_error.text() == ""


def test_terreno_fuera_del_articulo_dice_que_condicion_falla(pagina):
    _modo(pagina, "terreno")
    pagina._edits["filas"].setText("2")
    assert pagina.calcular() is False and "Al menos 3 filas" in pagina.lbl_error.text()


def test_no_hay_cerramiento_y_la_ciudad_completa_v(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    assert "clasificacion" not in pagina._combos
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"


def test_restablecer_vuelve_a_techo_inclinado(pagina):
    _modo(pagina, "terreno")
    pagina._edits["v"].setText("30")
    pagina.restablecer()
    assert pagina.modo() == "techo_inclinado" and pagina.valores()["v"] == "45"
    assert pagina._edits["h"].text() == "10"


def test_exportar_pdf_y_con_datos_invalidos(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "paneles.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)
    pagina._edits["areas"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a for a in dialogos)
