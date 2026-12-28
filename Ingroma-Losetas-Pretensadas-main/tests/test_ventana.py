"""La ventana de escritorio con la página de verdad: abrir, guardar, cambios sin guardar y datos recordados."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
pytest.importorskip("PySide6.QtWebEngineWidgets")
RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ.parent / "shared")]

import run_local  # noqa: E402
import ventana as modulo  # noqa: E402
from ingro_brand import cierre  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

CASO = {"app": "INGROMA Entrepisos", "version": 1, "system": "steeldeck", "project": {"obra": "Nave 7"},
        "losetas": {"geometry": {"span": 6.25}}}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def servidor():
    s = run_local._servir()
    yield f"http://127.0.0.1:{s.server_address[1]}/index.html"
    s.shutdown()
    s.server_close()


@pytest.fixture
def abrir(app, servidor, tmp_path, monkeypatch):
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "ajustes"))
    abiertas = []

    def nueva() -> modulo.VentanaEntrepisos:
        v = modulo.VentanaEntrepisos(servidor)
        v._ajustes = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "INGROMA", "Entrepisos")
        abiertas.append(v)
        v.show()
        assert v.gestor._esperar_pagina()
        return v
    yield nueva
    monkeypatch.setattr(modulo.GestorPagina, "hay_cambios", lambda self: False)
    for v in abiertas:
        v.gestor.js("window.localStorage.clear()")  # mismo servidor en todas las pruebas: que no se pasen datos
        v.close()
        v.view.deleteLater()
        v.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _hasta(condicion, segundos: float = 8.0) -> bool:
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        QApplication.processEvents()
        if condicion():
            return True
        time.sleep(0.02)
    return False


def _escribir(v, etiqueta: str, valor: str) -> None:
    """Carga un dato de la obra como si se tipeara."""
    v.gestor.js(
        "(() => { const c = [...document.querySelectorAll('label')].find((l) => l.textContent.startsWith("
        f"{json.dumps(etiqueta)})).querySelector('input');"
        "Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(c, "
        f"{json.dumps(valor)}); c.dispatchEvent(new Event('input', {{ bubbles: true }})); return true; }})()")


def test_abre_guarda_y_avisa_si_hay_cambios(abrir, tmp_path, monkeypatch):
    v = abrir()
    assert not v.gestor.hay_cambios()
    ruta = tmp_path / "caso.entrepiso.json"
    ruta.write_text(json.dumps(CASO), encoding="utf-8")
    v.gestor._abrir(v, str(ruta))
    assert json.loads(v.gestor.js("window.__ingro.texto()"))["losetas"]["geometry"]["span"] == 6.25
    assert _hasta(lambda: "caso.entrepiso.json" in v.windowTitle()) and not v.gestor.hay_cambios()

    _escribir(v, "Comitente", "ACME")
    assert _hasta(v.gestor.hay_cambios)
    preguntas = []

    def preguntar(*args, **_kw):
        preguntas.append(args)
        return cierre.Respuesta.CANCELAR if len(preguntas) == 1 else cierre.Respuesta.GUARDAR
    monkeypatch.setattr(cierre, "preguntar_guardar", preguntar)
    assert not v.close() and v.isVisible()              # Cancelar: sigue abierta
    assert v.close()                                    # Guardar: escribe en el mismo archivo y cierra
    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    assert guardado["project"]["comitente"] == "ACME" and guardado["project"]["obra"] == "Nave 7"
    assert guardado["system"] == "steeldeck"
    assert [p.name for p in tmp_path.glob(".tmp_*")] == []


def test_guardar_como_propone_el_nombre_de_la_obra(abrir, tmp_path, monkeypatch):
    v = abrir()
    _escribir(v, "Obra", "Edificio Mitre")
    assert _hasta(v.gestor.hay_cambios)
    propuestos = []
    destino = tmp_path / "x.entrepiso.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda _p, _t, nombre, _f: (propuestos.append(nombre) or str(destino), ""))
    assert v.gestor.guardar(v)
    assert propuestos == ["Edificio_Mitre.entrepiso.json"] and destino.is_file()
    assert _hasta(lambda: not v.gestor.hay_cambios())


def test_un_archivo_que_no_sirve_no_toca_los_datos(abrir, tmp_path):
    v = abrir()
    antes = v.gestor.js("window.__ingro.texto()")
    malo = tmp_path / "otro.json"
    malo.write_text('{"app": "ingrohydra"}', encoding="utf-8")
    with pytest.raises(modulo.ArchivoDatosInvalido, match="Ingrohydra"):
        v.gestor.abrir_desde(str(malo))
    assert v.gestor.js("window.__ingro.texto()") == antes and v.gestor.ruta is None


def test_los_precios_y_la_obra_se_recuerdan_en_la_proxima_sesion(abrir, tmp_path):
    con_precios = {**CASO, "takeoff": {"prices": {"shap-60": 45000}, "currency": "US$"}}
    ruta = tmp_path / "p.entrepiso.json"
    ruta.write_text(json.dumps(con_precios), encoding="utf-8")
    v = abrir()
    v.gestor.abrir_desde(str(ruta))
    _escribir(v, "Ubicación", "Córdoba")
    assert _hasta(v.gestor.hay_cambios)
    v.gestor.guardar_en(str(ruta))
    assert _hasta(lambda: not v.gestor.hay_cambios()) and v.close()
    v._ajustes.sync()

    otra = abrir()
    caso = json.loads(otra.gestor.js("window.__ingro.texto()"))
    assert caso["takeoff"]["prices"] == {"shap-60": 45000} and caso["takeoff"]["currency"] == "US$"
    assert caso["project"]["obra"] == "Nave 7" and caso["project"]["ubicacion"] == "Córdoba"
    assert not otra.gestor.hay_cambios()


def test_la_memoria_sale_de_la_pagina(abrir):
    m = abrir()._memoria()
    assert m is not None and "SHAP" in m.titulo and len(m.bloques) > 20
