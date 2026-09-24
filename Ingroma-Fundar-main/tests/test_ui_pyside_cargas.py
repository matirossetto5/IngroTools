"""Smoke test de la pestaña "Cargas" de la interfaz PySide6 nueva
(`fundar/ui_pyside/`, fase 1 de la migración desde Tkinter — ver
ESTADO_MIGRACION_PYSIDE6.md).

Corre sin display (offscreen) para poder ejecutarse en CI. Se salta
completo si PySide6 no está instalado, ya que es una dependencia opcional
(la interfaz Tkinter, `fundar/ui/`, no la necesita)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

# `ingro_brand` vive en shared/, en la raíz del monorepo (dos niveles arriba
# de este proyecto) -- mismo mecanismo que fundar/ui_pyside/app.py.
_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication

from fundar.ui_pyside.pages.cargas_page import CargasPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def test_precarga_hipotesis_por_defecto(qapp):
    page = CargasPage()
    assert page._tabla_hip.rowCount() == 3  # peso propio, sobrecarga, viento


def test_calcular_con_defaults_genera_combinaciones(qapp):
    page = CargasPage()
    page._calcular()
    assert page._tabla_combos.rowCount() > 0
    assert "verificación" in page._estado.text() or "VERIFICA" in page._estado.text()


def test_agregar_y_quitar_fila_hipotesis(qapp):
    page = CargasPage()
    n_inicial = page._tabla_hip.rowCount()
    page._agregar_fila_hip()
    assert page._tabla_hip.rowCount() == n_inicial + 1
    page._tabla_hip.selectRow(page._tabla_hip.rowCount() - 1)
    page._quitar_fila_hip()
    assert page._tabla_hip.rowCount() == n_inicial


def test_toggle_coeficientes_edicion(qapp):
    page = CargasPage()
    assert page._f1.isEnabled() is False
    page._toggle_coef()
    assert page._f1.isEnabled() is True
    page._restaurar_cirsoc()
    assert page._f1.currentText() == "0.5"
