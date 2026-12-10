"""Paridad de la interfaz PySide6 (`ui/`) con la Tkinter original (`gui/`):
cálculo en vivo, línea de derivados e identificación compartida. Corre sin
display (offscreen); se salta si PySide6 no está instalado."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QTableWidgetItem

from ui.main_window import MainWindow
from ui.pages.canales_page import CanalesPage


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def _texto(segmentos) -> str:
    return "\n".join(t for _, t in segmentos)


def test_canales_se_actualiza_en_vivo_sin_apretar_calcular(qapp):
    page = CanalesPage()
    antes = page.resumen.text()
    assert "Q canal" in antes                      # ya calcula al abrir
    page.pendiente.setValue(0.02)                  # sin llamar a _calcular
    assert page.resumen.text() != antes
    assert page.diagrama_canal._estado is not None


def test_canales_muestra_tirante_y_revancha_del_rectangular(qapp):
    page = CanalesPage()
    page.rect_altura.setValue(0.20)
    page.rect_factor_capacidad.setValue(50)
    assert "y = 0.100 m" in page.info_derivados.text()
    assert "revancha 0.100 m" in page.info_derivados.text()


def test_canales_trapezoidal_muestra_talud_y_avisa_si_es_invalido(qapp):
    page = CanalesPage()
    page.combo_tipo.setCurrentText("Trapezoidal")
    page.trap_base.setValue(0.40)
    page.trap_ancho_superior.setValue(0.60)
    page.trap_altura.setValue(0.20)
    assert "Talud Z = 0.500" in page.info_derivados.text()
    page.trap_ancho_superior.setValue(0.30)        # T < b: talud negativo
    assert "debe ser" in page.info_derivados.text()


def test_memoria_desactualizada_se_avisa(qapp):
    page = CanalesPage()
    assert page.aviso_memoria.isHidden()
    page._calcular()
    assert page.aviso_memoria.isHidden()
    page.pendiente.setValue(0.01)
    assert not page.aviso_memoria.isHidden()
    page._calcular()
    assert page.aviso_memoria.isHidden()


def test_identificacion_compartida_llega_a_las_tres_memorias(qapp):
    ventana = MainWindow()
    ident = ventana.identificacion
    ident._edits["Obra"].setText("Nave 2")
    ident._edits["Comitente"].setText("ACME")
    ident._edits["Profesional"].setText("Ing. Pérez")
    canales, bajantes, conductales = (ventana.tabs.widget(i) for i in range(3))

    conductales.tabla.setItem(0, 9, QTableWidgetItem("-0.20"))  # cota inicial del primer tramo
    canales._calcular()
    bajantes._agregar_fila("Bajada A", 3.0)
    bajantes._calcular()
    conductales._calcular()

    for segmentos in (canales._ultimo_segmentos, bajantes._ultimos_segmentos,
                      conductales._ultimos_segmentos):
        texto = _texto(segmentos)
        assert "Nave 2" in texto and "ACME" in texto and "Ing. Pérez" in texto


def test_conductales_con_datos_invalidos_avisa_en_vez_de_fallar_en_silencio(qapp, monkeypatch):
    from ui.pages.conductales_page import ConductalesPage

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda parent, titulo, texto: avisos.append(texto)))
    page = ConductalesPage()
    page._calcular()                      # el primer tramo no trae cota inicial
    assert avisos and "cota inicial" in avisos[0]
    assert page._ultimos_segmentos is None


def _ventana_con_las_tres_memorias():
    ventana = MainWindow()
    canales, bajantes, conductales = (ventana.tabs.widget(i) for i in range(3))
    conductales.tabla.setItem(0, 9, QTableWidgetItem("-0.20"))
    canales._calcular()
    bajantes._agregar_fila("Bajada A", 3.0)
    bajantes._calcular()
    conductales._calcular()
    return ventana


def test_memoria_completa_junta_las_tres_pestanas(qapp):
    ventana = MainWindow()
    assert ventana._memorias_calculadas() == []    # sin cálculo no hay nada
    ventana = _ventana_con_las_tres_memorias()
    assert [n for n, _ in ventana._memorias_calculadas()] == ["Canal", "Bajantes", "Conductales"]


def test_exportar_memoria_completa_txt_y_word(qapp, tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a)))
    ventana = _ventana_con_las_tres_memorias()

    ruta_txt = tmp_path / "memoria.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(ruta_txt), "")))
    ventana._exportar_txt()
    texto = ruta_txt.read_text(encoding="utf-8")
    assert "MEMORIA DE CÁLCULO" in texto and texto.count("INGROHYDRA") >= 3

    pytest.importorskip("docx")
    ruta_docx = tmp_path / "memoria.docx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(ruta_docx), "")))
    ventana._exportar_word()
    assert ruta_docx.stat().st_size > 0


def test_aviso_de_lluvia_estimada_en_canales_y_conductales(qapp):
    from ingrohydra.datos import intensidad_lluvia as il
    from ui.pages.conductales_page import ConductalesPage

    estimada = next(l for l in il.localidades() if il.es_estimada(l))
    verificada = next(l for l in il.localidades() if not il.es_estimada(l))
    for page in (CanalesPage(), ConductalesPage()):
        page.localidad.setCurrentText(estimada)
        assert not page.aviso_localidad.isHidden()
        page.localidad.setCurrentText(verificada)
        assert page.aviso_localidad.isHidden()
        page.localidad.setCurrentText("Personalizado")
        assert page.aviso_localidad.isHidden()


def test_pestana_presion_calcula_y_selecciona_diametro(qapp, monkeypatch):
    from ui.pages.presion_page import AUTOMATICO, PresionPage

    page = PresionPage()
    page.caudal.setValue(50.0)
    page.longitud.setValue(100.0)
    page.material.setCurrentText("PVC")

    page.diametro.setCurrentText(AUTOMATICO)
    page._calcular()
    assert page._ultimo_resultado.velocidad <= page.velocidad_max.value()
    assert page.tabla.rowCount() == 11 and "CUMPLE" in page.resumen.text()

    page.diametro.setCurrentText("110")           # diámetro fijo, demasiado chico
    page._calcular()
    assert page._ultimo_resultado.diametro == pytest.approx(0.110)
    assert "NO CUMPLE" in page.resumen.text()
    assert page.memoria_actual() is not None and page.panel_exportar.botones["pdf"].isEnabled()
    assert "CONDUCCION A PRESION" in page.memoria_browser.toPlainText().upper()


def test_ventana_tiene_la_pestana_presion(qapp):
    ventana = MainWindow()
    assert [ventana.tabs.tabText(i) for i in range(ventana.tabs.count())] == [
        "Canales", "Bajantes", "Conductales", "Presión"]
