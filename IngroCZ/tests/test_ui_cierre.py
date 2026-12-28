"""Cerrar IngroCZ con cambios sin guardar: la misma pregunta que el resto de las herramientas."""

import pytest

pytest.importorskip("PySide6")

import ingrocz  # noqa: E402, F401  -- agrega shared/ al sys.path
from ingro_brand import cierre  # noqa: E402
from ingrocz.ui_qt.ventana import VentanaProyecto  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_sin_cambios_no_pregunta_y_con_cambios_si(app, tmp_path, monkeypatch):
    destino = tmp_path / "proyecto.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(destino), "")))
    v = VentanaProyecto()
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: pytest.fail("no había cambios"))
    assert v.close() is True
    respuestas = [cierre.Respuesta.CANCELAR, cierre.Respuesta.GUARDAR]
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: respuestas.pop(0))
    v.marcar_modificado()
    assert v.close() is False and not destino.exists()
    assert v.close() is True and destino.exists() and respuestas == []
