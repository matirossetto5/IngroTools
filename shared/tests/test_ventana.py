"""Piezas de ventana comunes (ingro_brand.ventana): barra de marca, identificación, exportar y visor."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from ingro_brand import ventana  # noqa: E402
from ingro_brand.memoria import Memoria  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _memoria() -> Memoria:
    m = Memoria("Prueba", producto="Herramienta X")
    m.agregar("titulo", "PRUEBA")
    m.agregar("seccion", "1. Paso")
    m.agregar("resultado", r"Q = \frac{1}{2}")
    return m


def test_identificacion_devuelve_los_datos_de_la_obra(qapp):
    barra = ventana.IdentificacionBar(recordar=False)
    barra.establecer({"Obra": "Nave 2", "Comitente": "ACME", "Profesional": "Ing. Pérez", "Revisión": "C"})
    p = barra.proyecto()
    assert (p.obra, p.comitente, p.calculista, p.revision) == ("Nave 2", "ACME", "Ing. Pérez", "C")
    assert barra.proyecto().ubicacion == ""
    assert ventana.proyecto_activo().obra == "Nave 2"
    barra.establecer({})
    assert barra.proyecto().revision == "0"       # sin revisión: «0»


def test_panel_exportar_avisa_si_no_hay_calculo(qapp, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a[2])))
    panel = ventana.PanelExportar(lambda: None, "memoria_x")
    assert set(panel.botones) == {"pdf", "docx", "txt"}
    assert panel.exportar("pdf") is None and "Primero" in avisos[0]


@pytest.mark.parametrize("formato,extension", [("pdf", ".pdf"), ("docx", ".docx"), ("txt", ".txt")])
def test_panel_exportar_escribe_cada_formato(qapp, tmp_path, monkeypatch, formato, extension):
    pytest.importorskip("pymupdf" if formato == "pdf" else "docx" if formato == "docx" else "os")
    barra = ventana.IdentificacionBar(recordar=False)
    barra.establecer({"Obra": "Nave 2"})
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    destino = tmp_path / ("m" + extension)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(destino), "")))
    panel = ventana.PanelExportar(_memoria, "memoria_x")
    assert panel.exportar(formato) == str(destino)
    assert destino.stat().st_size > 0


def test_visor_muestra_la_memoria(qapp):
    visor = ventana.VisorMemoria()
    visor.mostrar(_memoria())
    assert "Paso" in visor.toPlainText()
    visor.mostrar(None)
    assert visor.toPlainText() == ""
