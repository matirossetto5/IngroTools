"""Smoke test de la interfaz PySide6 de Ingrowind (pestaña Edificio — SPRFV), offscreen."""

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

from PySide6.QtWidgets import QApplication, QMessageBox

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from ui.main_window import MainWindow
from ui.pages import edificio_sprfv_page as pg


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()      # la ventana debe seguir viva mientras dure el test
    yield ventana.edificio
    ventana.close()


def test_ventana_arranca_y_dibuja(pagina):
    assert pagina._ultimo_resultado is not None
    assert pagina.valor("cumbrera") == "40"


def test_calcular_llena_el_reporte(pagina):
    pagina.calcular()
    texto = pagina.reporte.toPlainText()
    assert "MEMORIA DE CÁLCULO" in texto.upper() or len(texto) > 500
    assert pagina.tabs.currentIndex() == 2


def test_dato_invalido_no_rompe_las_vistas(pagina):
    pagina.poner("altura", "abc")
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is None
    with pytest.raises(ErrorEntrada):
        pagina.armar_args()


def test_clasificacion_parcial_exige_abertura(pagina):
    pagina.poner("clasificacion", "parcialmente_cerrado")
    assert pagina._campos["altura_abertura"].isEnabled()
    with pytest.raises(ErrorEntrada):
        pagina.armar_args()
    pagina.poner("altura_abertura", "4")
    assert pagina.armar_args().altura_abertura == 4.0
    pagina.poner("clasificacion", "cerrado")
    assert not pagina._campos["altura_abertura"].isEnabled()
    assert pagina.valor("altura_abertura") == ""


def test_ciudad_completa_velocidad(pagina):
    ciudad = pg.ciudades_disponibles()[0]
    pagina.poner("ciudad", ciudad)
    esperado = pg.v_por_ciudad(ciudad, pg.CategoriaRiesgo.II)
    assert float(pagina.valor("v")) == pytest.approx(esperado, abs=0.05)


def test_exportar_pdf(pagina, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    destino = str(tmp_path / "m.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    pagina.exportar_pdf()
    assert os.path.getsize(destino) > 1000


def test_restablecer(pagina):
    pagina.poner("v", "99")
    pagina.restablecer()
    assert pagina.valor("v") == "45"


def test_sin_pdf_del_reglamento_avisa(pagina, monkeypatch):
    from ui import reglamento
    mensajes = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: mensajes.append(a[1])))
    monkeypatch.setattr(reglamento, "RUTA_REGLAMENTO", Path("/no/existe.pdf"))
    monkeypatch.setattr(reglamento, "renderizar_pagina",
                        lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("falta")))
    pagina.ver_mapa_viento()
    assert mensajes
