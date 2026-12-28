"""Cerrar Ingrohydra con datos sin guardar: pregunta, guarda y no pierde nada."""

import json

import pytest

pytest.importorskip("PySide6")

from ingro_brand import cierre  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication([])


def test_recien_abierta_o_solo_calculada_se_cierra_sin_preguntar(qapp, monkeypatch):
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: pytest.fail("no había cambios"))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a: None))   # Conductales arranca sin tramos
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: None))
    v = MainWindow()
    for i in range(v.tabs.count()):
        v.tabs.widget(i)._calcular()
    assert not v.gestor_datos.hay_cambios()
    assert v.close() is True


def test_con_cambios_pregunta_y_guarda(qapp, tmp_path, monkeypatch):
    respuestas = [cierre.Respuesta.CANCELAR, cierre.Respuesta.GUARDAR]
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: respuestas.pop(0))
    destino = tmp_path / "caso.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(destino), "")))
    v = MainWindow()
    v.tabs.widget(0).rect_base.setValue(0.77)
    assert v.close() is False
    assert v.close() is True and respuestas == []
    assert json.loads(destino.read_text(encoding="utf-8"))["paginas"]["Canales"]["rect_base"] == 0.77
