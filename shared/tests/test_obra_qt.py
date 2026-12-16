import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog

from ingro_brand import obra_qt, obras, ventana


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def obra(tmp_path, monkeypatch):
    monkeypatch.setenv(obras.VAR_RAIZ, str(tmp_path / "obras"))
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "config"))
    o = obras.crear({"Obra": "Nave Pérez", "Comitente": "Pérez SA", "Profesional": "Ing. X"})
    for clave, valor in obras.entorno_para(o, "Ingrowind").items():
        monkeypatch.setenv(clave, valor)
    return o


def test_sin_obra_no_toca_nada(qapp, monkeypatch):
    monkeypatch.delenv(obras.VAR_OBRA, raising=False)
    antes = QFileDialog.getSaveFileName
    assert obra_qt.instalar(qapp) is None
    assert QFileDialog.getSaveFileName is antes


def test_dialogos_proponen_la_carpeta_de_la_obra(qapp, obra, monkeypatch):
    vistos = []
    for nombre in obra_qt._METODOS:
        monkeypatch.setattr(QFileDialog, nombre, staticmethod(
            lambda *a, _n=nombre, **k: vistos.append((_n, a, k)) or ("", "")))
    assert obra_qt.instalar(qapp) == obra
    assert qapp.applicationDisplayName() == "Obra: Nave Pérez"
    carpeta = obra.carpeta / "Ingrowind"
    QFileDialog.getSaveFileName(None, "Guardar", "memoria.pdf", "PDF (*.pdf)")
    QFileDialog.getOpenFileName(None, "Abrir")
    QFileDialog.getExistingDirectory(None, "Carpeta", dir="")
    QFileDialog.getOpenFileNames(None, "Abrir", "/otra/carpeta/x.json")
    assert vistos[0][1][2] == str(carpeta / "memoria.pdf")
    assert vistos[1][1][2] == str(carpeta)
    assert vistos[2][2]["dir"] == str(carpeta)
    assert vistos[3][1][2] == "/otra/carpeta/x.json"   # la herramienta ya eligió dónde
    obra_qt.instalar(qapp)  # instalar dos veces no envuelve dos veces
    assert QFileDialog.getSaveFileName.__wrapped__.__name__ == "<lambda>"
    qapp.setApplicationDisplayName("")


def test_identificacion_trae_y_guarda_los_datos_de_la_obra(qapp, obra):
    barra = ventana.IdentificacionBar()
    assert barra.datos()["Comitente"] == "Pérez SA" and barra.datos()["Revisión"] == "0"
    barra._edits["Ubicación"].setText("Rafaela")
    barra._guardar()
    assert obras.leer(obra.carpeta).datos["Ubicación"] == "Rafaela"
