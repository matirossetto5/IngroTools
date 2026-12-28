from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMessageBox

from ingro_shell import main_window as mw
from ingro_shell.modules import ModuleInfo


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _modulo(id, codigo):
    return ModuleInfo(id=id, name=id, description="d", cwd=Path.cwd(),
                      command=["python", "-c", codigo], ready=True)


@pytest.fixture
def cajas(monkeypatch):
    mensajes = []
    for nombre in ("information", "critical", "warning"):
        monkeypatch.setattr(QMessageBox, nombre, staticmethod(
            lambda parent, titulo, texto, _n=nombre: mensajes.append((_n, titulo, texto))))
    return mensajes


def test_no_abre_dos_veces_el_mismo_modulo_y_marca_en_ejecucion(qapp, cajas, monkeypatch):
    largo = _modulo("prueba_largo", "import time; time.sleep(30)")
    monkeypatch.setattr(mw, "MODULES", [largo])
    ventana = mw.MainWindow()
    try:
        ventana._open_module(largo)
        primero = ventana._processes["prueba_largo"]
        assert ventana._cards["prueba_largo"]._running_label.isHidden() is False

        ventana._open_module(largo)
        assert ventana._processes["prueba_largo"] is primero
        assert cajas and cajas[-1][0] == "information"
    finally:
        for p in ventana._processes.values():
            p.kill()
            p.wait()


def test_al_cerrarse_el_modulo_la_tarjeta_deja_de_decir_en_ejecucion(qapp, cajas, monkeypatch):
    corto = _modulo("prueba_corto", "pass")
    monkeypatch.setattr(mw, "MODULES", [corto])
    ventana = mw.MainWindow()
    ventana._open_module(corto)
    ventana._processes["prueba_corto"].wait(timeout=20)
    ventana._refresh_running()
    assert "prueba_corto" not in ventana._processes
    assert ventana._cards["prueba_corto"]._running_label.isHidden() is True


def test_modulo_que_muere_al_iniciar_avisa_con_el_error(qapp, cajas, monkeypatch):
    roto = _modulo("prueba_roto", "import modulo_que_no_existe")
    monkeypatch.setattr(mw, "MODULES", [roto])
    ventana = mw.MainWindow()
    ventana._open_module(roto)
    proceso = ventana._processes["prueba_roto"]
    proceso.wait(timeout=20)
    ventana._check_started(roto, proceso)
    assert cajas[-1][0] == "critical"
    assert "modulo_que_no_existe" in cajas[-1][2]


def test_volver_desde_una_herramienta_muestra_el_tablero_y_no_es_un_error(qapp, cajas, monkeypatch):
    codigo = "import json, os, sys; sys.exit(76 if json.loads(os.environ['INGRO_TABLERO'])['pid'] else 1)"
    modulo = _modulo("prueba_volver", codigo)
    monkeypatch.setattr(mw, "MODULES", [modulo])
    ventana = mw.MainWindow()
    ventana._poll_timer.stop()
    ventana.showMinimized()
    ventana._open_module(modulo)
    proceso = ventana._processes["prueba_volver"]
    assert proceso.wait(timeout=20) == mw.COD_VOLVER
    ventana._refresh_running()
    assert not ventana.isMinimized() and ventana.isVisible()
    ventana._check_started(modulo, proceso)
    assert cajas == []
    ventana.close()
