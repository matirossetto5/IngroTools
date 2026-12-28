"""Guardar/Abrir datos de Ingrowind: los datos de entrada de las 8 pestañas hacen ida y vuelta."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

pytest.importorskip("PySide6")

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLineEdit

from ingro_brand.estado_widgets import ArchivoDatosInvalido, capturar_estado
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def ventana(qapp):
    v = MainWindow()
    yield v
    v.close()


def _estados(ventana):
    return {ventana.tabs.tabText(i): capturar_estado(ventana.tabs.widget(i))
            for i in range(ventana.tabs.count())}


def test_cada_pestana_aporta_campos(ventana):
    estados = _estados(ventana)
    assert len(estados) == 8
    vacias = [nombre for nombre, e in estados.items() if not e]
    assert not vacias, f"pestañas sin campos guardables: {vacias}"
    # los campos de FormularioBase (registrados en `_campos`) deben estar incluidos
    assert any(k.startswith("_campos.") for k in estados["Cartel"])


def _modificar(w):
    """Cambia un valor en cada campo de la pestaña; devuelve cuántos tocó."""
    n = 0
    for clave, campo in w._campos.items():
        if isinstance(campo, QLineEdit):
            campo.setText("12.5")
            n += 1
        elif isinstance(campo, QCheckBox):
            campo.setChecked(not campo.isChecked())
            n += 1
        elif isinstance(campo, QComboBox) and campo.count() > 1 and campo.isEnabled():
            campo.setCurrentIndex(campo.count() - 1)
            n += 1
    return n


def test_ida_y_vuelta_de_las_siete_pestanas(ventana, tmp_path):
    for i in range(ventana.tabs.count()):
        pg = ventana.tabs.widget(i)
        if hasattr(pg, "_campos"):
            assert _modificar(pg) > 0
    antes = _estados(ventana)
    ruta = str(tmp_path / "datos.json")
    ventana.gestor_datos.guardar_en(ruta)

    otra = MainWindow()
    try:
        assert _estados(otra) != antes            # parte de los valores por defecto
        avisos = otra.gestor_datos.abrir_desde(ruta)
        assert avisos == []
        assert _estados(otra) == antes
    finally:
        otra.close()


def test_la_velocidad_escrita_a_mano_gana_sobre_la_de_la_ciudad(ventana, tmp_path):
    """Al restaurar, la ciudad (combo) carga su V pero el valor tipeado se aplica después."""
    cartel = ventana.cartel
    cartel.poner("ciudad", "Salta")
    cartel.poner("v", "47.3")
    ruta = str(tmp_path / "datos.json")
    ventana.gestor_datos.guardar_en(ruta)

    otra = MainWindow()
    try:
        otra.gestor_datos.abrir_desde(ruta)
        assert otra.cartel.valor("ciudad") == "Salta"
        assert otra.cartel.valor("v") == "47.3"
    finally:
        otra.close()


def test_archivo_de_otra_herramienta_se_rechaza(ventana, tmp_path):
    from ingro_brand.estado_widgets import guardar_archivo

    ruta = str(tmp_path / "ajeno.json")
    guardar_archivo(ruta, "Ingrohydra", {"Canal": {}})
    with pytest.raises(ArchivoDatosInvalido):
        ventana.gestor_datos.abrir_desde(ruta)


def test_pestana_inexistente_y_campo_que_ya_no_existe_se_avisan(ventana, tmp_path):
    from ingro_brand.estado_widgets import guardar_archivo

    ruta = str(tmp_path / "viejo.json")
    guardar_archivo(ruta, "Ingrowind", {
        "Pestaña que se eliminó": {"x": 1},
        "Cartel": {"_campos.campo_viejo": "1"},
    })
    avisos = ventana.gestor_datos.abrir_desde(ruta)
    assert any("Pestaña que se eliminó" in a for a in avisos)
    assert any("campo_viejo" in a for a in avisos)


def test_cerrar_pregunta_solo_si_hay_cambios(qapp, tmp_path, monkeypatch):
    from ingro_brand import cierre
    from PySide6.QtWidgets import QFileDialog
    v = MainWindow()
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: pytest.fail("no había cambios"))
    for i in range(v.tabs.count()):                               # recorrer las pestañas no es un cambio
        v.tabs.setCurrentIndex(i)
        qapp.processEvents()
    assert not v.gestor_datos.hay_cambios()
    campo = next(w for w in v.edificio._campos.values() if isinstance(w, QLineEdit))
    campo.setText("17")
    respuestas = [cierre.Respuesta.CANCELAR, cierre.Respuesta.GUARDAR]
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: respuestas.pop(0))
    destino = tmp_path / "caso.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(destino), "")))
    assert v.close() is False and not destino.exists()
    assert v.close() is True and destino.exists() and respuestas == []
