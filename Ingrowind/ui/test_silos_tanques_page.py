"""Interfaz PySide6 de Silos y tanques. Offscreen; se salta si PySide6 no está."""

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
from ui import modelo_silos as modelo
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.silos
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


def _col0(p):
    return [p.tabla.item(r, 0).text() if p.tabla.item(r, 0) else "" for r in range(p.tabla.rowCount())]


def _secciones(p):
    return [t.split("   [")[0] for t in _col0(p) if t.startswith(("SPRFV —", "C&R —", "Fuerza total"))]


def test_armar_args_por_defecto_y_errores():
    a = modelo.armar_args_silo(dict(modelo.VALORES_POR_DEFECTO))
    assert (a.D, a.H, a.h, a.C, a.theta, a.s, a.abierto) == (10.0, 15.0, 16.0, 0.0, 5.0, None, False)
    assert modelo.armar_args_silo(dict(modelo.VALORES_POR_DEFECTO), abierto=True).theta == 0.0
    assert modelo.armar_args_silo({**modelo.VALORES_POR_DEFECTO, "s": "13"}).s == 13.0
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo.armar_args_silo({**modelo.VALORES_POR_DEFECTO, "D": "x"})


def test_abre_y_calcula_aislado(pagina):
    assert pagina._resultado is not None and pagina.lbl_error.text() == ""
    assert _secciones(pagina) == [
        "SPRFV — fuerza de arrastre en la pared", "SPRFV — techo", "C&R — paredes (aislado)",
        "C&R — cubierta (aislado)", "Fuerza total de empuje en la pared"]
    assert "aislado" in pagina.lbl_resumen.text()
    assert "Ec. 5.10-7" in pagina.reporte.toPlainText()


def test_espaciamiento_agrupado_cambia_las_secciones(pagina):
    pagina._edits["s"].setText("11")
    assert pagina.calcular()
    sec = _secciones(pagina)
    assert "C&R — paredes (agrupado)" in sec and "C&R — paredes (aislado)" not in sec


def test_espaciamiento_intermedio_muestra_ambos_casos_y_el_aviso(pagina):
    pagina._edits["s"].setText("15")
    assert pagina.calcular()
    sec = _secciones(pagina)
    assert "C&R — paredes (aislado)" in sec and "C&R — paredes (agrupado)" in sec
    assert any("Intermedio (interpolado en s)" in t for t in _col0(pagina))
    assert "intermedio" in pagina.lbl_avisos.text()


def test_caso_de_pared_agrupada_cambia_las_zonas(pagina):
    pagina._edits["s"].setText("11")
    pagina._caso.setCurrentIndex(pagina._caso.findData("B"))
    assert pagina.calcular()
    zonas = {t for t in _col0(pagina) if t.startswith("Zona 5")}
    assert zonas == {"Zona 5a", "Zona 5b"}


def test_silo_elevado_agrega_fondo(pagina):
    pagina._edits["C"].setText("3")
    pagina._edits["h"].setText("19")
    assert pagina.calcular()
    assert "SPRFV — fondo (silo elevado)" in _secciones(pagina)
    assert "C&R — fondo (silo elevado)" in _secciones(pagina)


def test_abierto_arriba_oculta_theta_y_quita_techo_y_cubierta(pagina):
    assert not pagina._edits["theta"].isHidden()
    pagina.check_abierto.setChecked(True)
    assert pagina._edits["theta"].isHidden() and pagina.calcular()
    sec = _secciones(pagina)
    assert not any("techo" in t or "cubierta" in t for t in sec)
    assert "Abierto arriba" in pagina.lbl_avisos.text()


def test_aviso_de_la_discrepancia_tabla_formula_visible(pagina):
    assert "NO coinciden" in pagina.lbl_avisos.text()


def test_dato_fuera_de_alcance_muestra_el_error_sin_dialogo(pagina, dialogos):
    pagina._edits["H"].setText("2")                        # H/D = 0,2
    assert pagina.calcular() is False
    assert "H/D" in pagina.lbl_error.text() and pagina.tabla.rowCount() == 0 and dialogos == []
    pagina._edits["H"].setText("15")
    assert pagina.calcular() and pagina.lbl_error.text() == ""


def test_ciudad_completa_v_y_no_hay_cerramiento(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"
    assert "clasificacion" not in pagina._combos


def test_restablecer(pagina):
    pagina._edits["s"].setText("11")
    pagina.check_abierto.setChecked(True)
    pagina.restablecer()
    assert pagina.valores()["s"] == "" and not pagina.check_abierto.isChecked()
    assert not pagina._edits["theta"].isHidden()


def test_exportar_pdf_y_con_datos_invalidos(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "silo.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)
    pagina._edits["areas"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a for a in dialogos)
