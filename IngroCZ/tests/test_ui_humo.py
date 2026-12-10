"""Humo de la interfaz PySide6 (`ingrocz/ui_qt`), sin pantalla (`QT_QPA_PLATFORM=offscreen`).

Ejercita: cálculo de los 4 tipos de correa, armados, apoyo, el nivel de viento guardado en el caso, la coma
decimal y que un campo inválido se nombre en el error.
"""

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib.backends.backend_qtagg")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mensajes(monkeypatch):
    vistos = []
    for nombre in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, nombre,
                            staticmethod(lambda *a, _n=nombre, **k: vistos.append((_n, a))))
    return vistos


def _editor(qapp, caso, tipo="cubierta"):
    from ingrocz.ui_qt.editor import EditorCorrea
    ed = EditorCorrea(caso, tipo_correa=tipo)
    ed.show()
    qapp.processEvents()
    return ed


@pytest.mark.parametrize("tipo", ["cubierta", "lateral", "frente_posterior", "entrepiso"])
def test_calcula_el_caso_por_defecto_de_cada_tipo(qapp, mensajes, tipo):
    from ingrocz.entrada import caso_por_defecto_para_tipo
    ed = _editor(qapp, caso_por_defecto_para_tipo(tipo), tipo)
    ed.calcular()
    assert not mensajes, mensajes
    assert "Calculado" in ed.status.text()
    ed.close()


@pytest.mark.parametrize("armado", ["espalda_espalda", "tubo"])
def test_calcula_secciones_armadas(qapp, mensajes, armado):
    from ingrocz.entrada import caso_por_defecto
    caso = caso_por_defecto()
    caso["perfil"]["armado_tipo"] = armado
    caso["perfil"]["armado_separacion_almas_mm"] = 10
    ed = _editor(qapp, caso)
    ed.calcular()
    assert not mensajes, mensajes
    ed.close()


def test_calcula_con_apoyo(qapp, mensajes):
    from ingrocz.entrada import caso_por_defecto
    caso = caso_por_defecto()
    caso["configuracion"]["apoyo_incluir"] = True
    ed = _editor(qapp, caso)
    ed.calcular()
    assert not mensajes, mensajes
    ed.close()


def test_coma_decimal_en_un_campo_numerico(qapp, mensajes):
    from ingrocz.entrada import caso_por_defecto
    ed = _editor(qapp, caso_por_defecto())
    ed.ent_sep_porticos.setText("6,5")
    assert ed.ent_sep_porticos.valor() == 6.5
    assert ed.obtener_caso()["geometria"]["separacion_porticos_m"] == 6.5
    ed.calcular()
    assert not mensajes, mensajes
    ed.close()


def test_campo_invalido_nombra_el_campo(qapp, mensajes):
    from ingrocz.entrada import caso_por_defecto
    ed = _editor(qapp, caso_por_defecto())
    ed.ent_sep_porticos.setText("abc")
    ed.calcular()
    assert mensajes and mensajes[0][0] == "critical"
    assert "Luz entre pórticos" in str(mensajes[0][1])
    ed.close()


def test_nivel_de_viento_se_guarda_y_se_recarga(qapp, mensajes):
    from ingrocz.entrada import caso_por_defecto
    ed = _editor(qapp, caso_por_defecto())
    assert ed.obtener_caso()["opciones"]["factor_viento"] == 1.6
    i = next(i for i in range(ed.combo_viento.count()) if ed.combo_viento.itemText(i).startswith("1,0"))
    ed.combo_viento.setCurrentIndex(i)
    guardado = ed.obtener_caso()
    assert guardado["opciones"]["factor_viento"] == 1.0
    ed.calcular()
    assert not mensajes, mensajes
    ed.close()
    ed2 = _editor(qapp, guardado)
    assert ed2.obtener_caso()["opciones"]["factor_viento"] == 1.0
    ed2.close()


def test_ventana_de_proyecto_abre_con_una_correa(qapp):
    from ingrocz.ui_qt.ventana import VentanaProyecto
    v = VentanaProyecto()
    v.show()
    qapp.processEvents()
    assert v.isVisible()
    v.close()
