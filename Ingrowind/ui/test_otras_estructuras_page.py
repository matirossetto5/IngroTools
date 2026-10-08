"""Interfaz PySide6 de Otras estructuras. Offscreen; se salta si PySide6 no está."""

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
from ui import modelo_otras as modelo
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()
    yield ventana.otras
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
    assert p.calcular(), p.lbl_error.text()


def _col0(p):
    return [p.tabla.item(r, 0).text() if p.tabla.item(r, 0) else "" for r in range(p.tabla.rowCount())]


def test_armar_args_ignora_los_campos_de_otras_modalidades():
    v = {**modelo.VALORES_POR_DEFECTO, "modo": "aleros", "B": "basura", "hp": "x", "Af": ""}
    a = modelo.armar_args_otras(v, {"interpolar": True})
    assert a.modo == "aleros" and a.hc_he == 0.6 and a.interpolar is True and a.areas == [1.0, 5.0, 10.0]


def test_armar_args_errores():
    with pytest.raises(ErrorEntrada, match="Modalidad"):
        modelo.armar_args_otras({**modelo.VALORES_POR_DEFECTO, "modo": "x"})
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo.armar_args_otras({**modelo.VALORES_POR_DEFECTO, "Af": "x"})
    assert modelo.armar_args_otras({**modelo.VALORES_POR_DEFECTO, "A_pared": ""}).A_pared is None


def test_abre_con_equipos_sobre_techo(pagina):
    assert pagina.modo() == "equipos" and pagina._resultado is not None
    assert any(t.startswith("SPRFV — fuerzas sobre el equipo") for t in _col0(pagina))
    assert any(t.startswith("C&R — presión sobre el equipo") for t in _col0(pagina))
    assert "Ecs. 4.5-2" in pagina.reporte.toPlainText()


def test_cada_modalidad_muestra_solo_sus_campos(pagina):
    # isHidden(): la pestaña puede no ser la visible, pero las filas ocultas lo están explícitamente.
    assert not pagina._edits["Af"].isHidden() and pagina._edits["hp"].isHidden()
    _modo(pagina, "parapetos")
    assert not pagina._edits["hp"].isHidden() and not pagina._clasif.isHidden()
    assert pagina._edits["Af"].isHidden() and pagina._edits["hc_he"].isHidden()
    _modo(pagina, "voladizos")
    assert not pagina._zona.isHidden() and not pagina._checks["volumen_interno"].isHidden()
    assert pagina._checks["interpolar"].isHidden() and pagina._edits["hp"].isHidden()
    _modo(pagina, "aleros")
    assert not pagina._edits["hc_he"].isHidden() and not pagina._checks["interpolar"].isHidden()
    assert pagina._forma.isHidden() and pagina._clasif.isHidden()


def test_al_cambiar_a_voladizos_el_cerramiento_pasa_a_cerrado(pagina):
    _modo(pagina, "parapetos")
    assert pagina._clasif.currentText() == "abierto"
    _modo(pagina, "voladizos")
    assert pagina._clasif.currentText() == "cerrado"


def test_parapetos_tiene_sprfv_y_cr(pagina):
    _modo(pagina, "parapetos")
    titulos = [t for t in _col0(pagina) if t.startswith(("SPRFV —", "C&R —"))]
    assert [t.split("   [")[0] for t in titulos] == ["SPRFV — parapeto", "C&R — parapeto"]
    assert any(t.startswith("Caso A — sotavento") for t in _col0(pagina))
    assert any(t.startswith("Caso B — sotavento") for t in _col0(pagina))


def test_parapeto_con_h_mayor_20_solo_muestra_sprfv(pagina):
    _modo(pagina, "parapetos")
    pagina._edits["h"].setText("30")
    assert pagina.calcular()
    assert not any(t.startswith("C&R —") for t in _col0(pagina)) and "Parte 2" in pagina.lbl_avisos.text()


def test_voladizo_sprfv_aparece_solo_con_cp_superior(pagina):
    _modo(pagina, "voladizos")
    assert not any(t.startswith("SPRFV —") for t in _col0(pagina))
    pagina._edits["cp_superior_sprfv"].setText("-0.9")
    assert pagina.calcular()
    assert any(t.startswith("SPRFV — voladizo") for t in _col0(pagina)) and "2.4.4" in pagina.lbl_avisos.text()


def test_alero_cambia_con_h_y_la_interpolacion(pagina):
    _modo(pagina, "aleros")
    assert any("Figs. 5.9-1A" in t for t in _col0(pagina))
    pagina._edits["h"].setText("25")
    assert pagina.calcular() and any("Figs. 5.9-2A" in t for t in _col0(pagina))
    pagina._checks["interpolar"].setChecked(True)
    assert pagina.calcular() and any("interpolado en h" in t for t in _col0(pagina))


def test_dato_invalido_se_muestra_en_el_panel_sin_dialogo(pagina, dialogos):
    _modo(pagina, "aleros")
    pagina._checks["interpolar"].setChecked(True)             # h = 10: no aplica
    assert pagina.calcular() is False
    assert "20 m < h < 30 m" in pagina.lbl_error.text() and pagina.tabla.rowCount() == 0
    pagina._checks["interpolar"].setChecked(False)
    assert pagina.calcular() and dialogos == []


def test_ciudad_completa_v(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    ciudad = ciudades_disponibles()[0]
    pagina._combos["ciudad"].setCurrentText(ciudad)
    assert pagina._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"


def test_restablecer_vuelve_a_equipos(pagina):
    _modo(pagina, "voladizos")
    pagina._edits["v"].setText("30")
    pagina._checks["con_voladizo"].setChecked(False)
    pagina.restablecer()
    assert pagina.modo() == "equipos" and pagina.valores()["v"] == "45"
    assert pagina._checks["con_voladizo"].isChecked()


def test_exportar_pdf_y_con_datos_invalidos(pagina, tmp_path, monkeypatch, dialogos):
    pdf = tmp_path / "otras.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    pagina.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)
    pagina._edits["Af"].setText("")
    pagina.calcular()
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("no debería pedir archivo"))
    pagina.exportar_pdf()
    assert any("critical" in a for a in dialogos)
