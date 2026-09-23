"""Tests del manejo de la dependencia opcional `python-docx` (sin display).

Cubren las funciones puras del controlador que usa el diálogo de auto-instalación
de la UI: el mensaje con la ruta del intérprete, el comando de instalación y la
rutina `instalar_docx` (con pip simulado, sin instalar nada de verdad).
"""

import subprocess
import sys

from fundar.ui import controlador as ctrl


def test_comando_instalar_usa_el_interprete_actual():
    cmd = ctrl.comando_instalar_docx()
    assert sys.executable in cmd
    assert "pip install python-docx" in cmd


def test_mensaje_falta_docx_muestra_ruta_del_interprete():
    msg = ctrl.mensaje_falta_docx()
    assert "python-docx" in msg
    # La ruta real evita el error típico de instalar en otro Python.
    assert sys.executable in msg


def test_docx_disponible_es_bool():
    assert isinstance(ctrl.docx_disponible(), bool)


def _proc(returncode, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def test_instalar_docx_exito(monkeypatch):
    llamado = {}

    def fake_run(cmd, **kwargs):
        llamado["cmd"] = cmd
        return _proc(0, stdout="Successfully installed python-docx-1.1.2")

    monkeypatch.setattr(ctrl.subprocess, "run", fake_run)
    # Que se ejecute contra el intérprete actual, con pip como módulo.
    monkeypatch.setattr(ctrl, "docx_disponible", lambda: True)

    ok, salida = ctrl.instalar_docx()

    assert ok is True
    assert "Successfully installed" in salida
    assert llamado["cmd"][:4] == [sys.executable, "-m", "pip", "install"]
    assert llamado["cmd"][-1] == "python-docx"


def test_instalar_docx_pip_falla(monkeypatch):
    monkeypatch.setattr(
        ctrl.subprocess, "run",
        lambda cmd, **kw: _proc(1, stderr="ERROR: No matching distribution"))

    ok, salida = ctrl.instalar_docx()

    assert ok is False
    assert "No matching distribution" in salida


def test_instalar_docx_pip_ausente(monkeypatch):
    def boom(cmd, **kwargs):
        raise FileNotFoundError("pip")

    monkeypatch.setattr(ctrl.subprocess, "run", boom)

    ok, salida = ctrl.instalar_docx()

    assert ok is False
    assert "No se pudo ejecutar pip" in salida


def test_instalar_docx_pip_ok_pero_modulo_no_importa(monkeypatch):
    # pip devuelve 0 pero el módulo sigue sin importarse: se reporta como fallo.
    monkeypatch.setattr(
        ctrl.subprocess, "run", lambda cmd, **kw: _proc(0, stdout="ok"))
    monkeypatch.setattr(ctrl, "docx_disponible", lambda: False)

    ok, salida = ctrl.instalar_docx()

    assert ok is False
    assert "sigue sin poder importarse" in salida
