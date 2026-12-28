"""Volver al tablero y aviso de cambios sin guardar (ingro_brand.cierre y GestorDatos)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDoubleSpinBox,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QWidget,
)

from ingro_brand import cierre, ventana  # noqa: E402
from ingro_brand.archivo_datos import GestorDatos  # noqa: E402
from ingro_brand.cierre import Respuesta  # noqa: E402

SHARED = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def desde_tablero(monkeypatch):
    for clave, valor in cierre.entorno_tablero([sys.executable, "-c", "pass"]).items():
        monkeypatch.setenv(clave, valor)


# ------------------------------------------------------------------ tablero
def _botones(barra) -> list[str]:
    return [b.text() for b in barra.findChildren(QPushButton)]


def test_el_boton_de_volver_aparece_solo_si_se_abrio_desde_el_tablero(qapp, monkeypatch):
    monkeypatch.delenv(cierre.VAR_TABLERO, raising=False)
    assert _botones(ventana.barra_marca("X")) == []
    monkeypatch.setenv(cierre.VAR_TABLERO, "basura")
    assert _botones(ventana.barra_marca("X")) == []


def test_boton_de_volver_desde_el_tablero(qapp, desde_tablero):
    assert _botones(ventana.barra_marca("X")) == ["←  Tablero"]
    propio = cierre.boton_volver("Proyectos", lambda: None, "ayuda")
    assert _botones(ventana.barra_marca("X", volver=propio)) == ["←  Tablero", "←  Proyectos"]


_HERRAMIENTA = """
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMainWindow
from ingro_brand.cierre import volver_al_tablero
cancelar = sys.argv[1] == "cancelar"
class V(QMainWindow):
    def closeEvent(self, ev):
        ev.setAccepted(not cancelar)
app = QApplication([])
v = V(); v.show()
def volver():
    print("cerro", volver_al_tablero(v), app.quitOnLastWindowClosed(), flush=True)
    if cancelar:
        app.exit(5)
QTimer.singleShot(0, volver)
sys.exit(app.exec())
"""


@pytest.mark.parametrize("modo,codigo,salida", [
    ("cerrar", cierre.COD_VOLVER, "cerro True False"), ("cancelar", 5, "cerro False True")])
def test_volver_termina_con_su_codigo_y_respeta_el_cancelar(modo, codigo, salida):
    entorno = {**os.environ, "PYTHONPATH": str(SHARED), "QT_QPA_PLATFORM": "offscreen",
               **cierre.entorno_tablero([sys.executable, "-c", "pass"])}
    r = subprocess.run([sys.executable, "-c", _HERRAMIENTA, modo], env=entorno, capture_output=True, text=True, timeout=60)
    assert (r.returncode, r.stdout.strip()) == (codigo, salida), r.stderr


def test_si_cerraron_el_tablero_se_vuelve_a_abrir(monkeypatch):
    muerto = subprocess.Popen([sys.executable, "-c", "pass"])
    muerto.wait()
    assert cierre._proceso_vivo(os.getpid()) and not cierre._proceso_vivo(muerto.pid)
    lanzados = []
    monkeypatch.setattr(cierre.subprocess, "Popen", lambda cmd, env: lanzados.append((cmd, env)))
    monkeypatch.setenv(cierre.VAR_TABLERO, "{}")
    cierre._reabrir(["python", "main.py"])
    assert lanzados[0][0] == ["python", "main.py"] and cierre.VAR_TABLERO not in lanzados[0][1]
    cierre._reabrir(None)
    assert len(lanzados) == 1


def test_archivo_inicial_se_entrega_una_sola_vez(tmp_path, monkeypatch):
    archivo = tmp_path / "caso.json"
    monkeypatch.setenv(cierre.VAR_ABRIR, str(archivo))
    assert cierre.archivo_inicial() is None                      # no existe
    archivo.write_text("{}")
    monkeypatch.setenv(cierre.VAR_ABRIR, str(archivo))
    assert cierre.archivo_inicial() == str(archivo)
    assert cierre.archivo_inicial() is None


# ------------------------------------------------------------------ pregunta
def test_la_pregunta_devuelve_el_boton_elegido(qapp, monkeypatch):
    for texto, esperado in (("Guardar", Respuesta.GUARDAR), ("No guardar", Respuesta.NO_GUARDAR),
                            ("Cancelar", Respuesta.CANCELAR)):
        monkeypatch.setattr(QMessageBox, "exec", lambda self, t=texto: next(
            b for b in self.buttons() if b.text() == t).click())
        assert cierre.preguntar_guardar(None, "Hay cambios") is esperado


@pytest.mark.parametrize("respuesta,guardado,esperado", [
    (Respuesta.GUARDAR, True, True), (Respuesta.GUARDAR, False, False),
    (Respuesta.NO_GUARDAR, True, True), (Respuesta.CANCELAR, True, False)])
def test_puede_cerrarse(monkeypatch, respuesta, guardado, esperado):
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: respuesta)
    assert cierre.puede_cerrarse(None, True, lambda: guardado, "x") is esperado


def test_sin_cambios_no_pregunta(monkeypatch):
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: pytest.fail("no tenía que preguntar"))
    assert cierre.puede_cerrarse(None, False, lambda: False, "x") is True


# ------------------------------------------------------------------ GestorDatos
class _Pagina(QWidget):
    def __init__(self):
        super().__init__()
        self.base = QDoubleSpinBox()


class _Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Herramienta")
        self.pagina = _Pagina()
        self.identificacion = ventana.IdentificacionBar(recordar=False)
        self.gestor = GestorDatos("Herramienta", lambda: {"Uno": self.pagina}, self.identificacion)
        self.gestor.instalar(self, self.menuBar().addMenu("Archivo"))

    def closeEvent(self, ev):
        ev.setAccepted(self.gestor.confirmar_cierre(self))


def _responder(monkeypatch, *respuestas):
    cola = list(respuestas)
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: cola.pop(0))
    return cola


def test_hay_cambios_compara_con_lo_ultimo_guardado(qapp, tmp_path):
    v = _Ventana()
    assert not v.gestor.hay_cambios() and v.windowTitle() == "Herramienta[*]"
    v.pagina.base.setValue(3)
    assert v.gestor.hay_cambios()
    v.pagina.base.setValue(0)
    assert not v.gestor.hay_cambios()                             # volver a dejarlo como estaba no es un cambio
    v.identificacion.establecer({"Obra": "Nave"})
    assert not v.gestor.hay_cambios()                             # se recuerda sola: sin archivo no se pierde
    v.pagina.base.setValue(3)
    v.gestor.guardar_en(str(tmp_path / "caso.json"))
    assert not v.gestor.hay_cambios() and "caso.json" in v.windowTitle() and not v.isWindowModified()
    v.identificacion.establecer({"Obra": "Otra"})
    v.gestor._actualizar_titulo()
    assert v.gestor.hay_cambios() and v.isWindowModified()        # con archivo, quedaría con los datos viejos


def test_cerrar_con_cambios_pregunta_y_guarda(qapp, tmp_path, monkeypatch):
    destino = tmp_path / "caso"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(destino), "")))
    v = _Ventana()
    v.pagina.base.setValue(7)
    pendientes = _responder(monkeypatch, Respuesta.CANCELAR, Respuesta.GUARDAR)
    assert v.close() is False and not (tmp_path / "caso.json").exists()
    assert v.close() is True and pendientes == []
    assert json.loads((tmp_path / "caso.json").read_text(encoding="utf-8"))["paginas"]["Uno"]["base"] == 7
    assert v.close() is True                                      # ya guardado: no vuelve a preguntar


def test_cancelar_el_dialogo_de_archivo_no_cierra(qapp, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    v = _Ventana()
    v.pagina.base.setValue(7)
    _responder(monkeypatch, Respuesta.GUARDAR, Respuesta.NO_GUARDAR)
    assert v.close() is False
    assert v.close() is True


def test_guardar_escribe_en_el_mismo_archivo_sin_volver_a_preguntar(qapp, tmp_path, monkeypatch):
    v = _Ventana()
    ruta = str(tmp_path / "caso.json")
    v.gestor.guardar_en(ruta)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: pytest.fail("no pregunta")))
    v.pagina.base.setValue(5)
    assert v.gestor.guardar(v) is True
    assert json.loads(Path(ruta).read_text(encoding="utf-8"))["paginas"]["Uno"]["base"] == 5


def test_si_no_se_puede_escribir_avisa_y_no_da_por_guardado(qapp, tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a: avisos.append(a)))
    v = _Ventana()
    v.gestor.ruta = str(tmp_path / "no_existe" / "caso.json")
    v.pagina.base.setValue(5)
    assert v.gestor.guardar(v) is False and avisos and v.gestor.hay_cambios()


def test_abre_al_arrancar_el_archivo_pedido_por_el_tablero(qapp, tmp_path, monkeypatch):
    a = _Ventana()
    a.pagina.base.setValue(9)
    ruta = str(tmp_path / "caso.json")
    a.gestor.guardar_en(ruta)
    monkeypatch.setenv(cierre.VAR_ABRIR, ruta)
    b = _Ventana()
    qapp.processEvents()
    assert b.pagina.base.value() == 9 and b.gestor.ruta == ruta and not b.gestor.hay_cambios()


def test_qt_habla_en_espanol(qapp):
    from ingro_brand.theme import install_spanish
    install_spanish(qapp)
    caja = QMessageBox()
    si, cancelar = caja.addButton(QMessageBox.Yes), caja.addButton(QMessageBox.Cancel)
    assert si.text().replace("&", "") == "Sí" and cancelar.text().replace("&", "") == "Cancelar"
