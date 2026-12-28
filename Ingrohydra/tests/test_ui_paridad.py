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


def test_la_identificacion_llega_a_las_memorias_de_cada_pestana(qapp):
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

    from ingro_brand.memoria import a_texto
    for pagina in (canales, bajantes, conductales):
        texto = a_texto(pagina.memoria_actual())
        assert "Nave 2" in texto and "ACME" in texto and "Ing. Pérez" in texto


def test_conductales_con_datos_invalidos_avisa_en_vez_de_fallar_en_silencio(qapp, monkeypatch):
    from ui.pages.conductales_page import ConductalesPage

    avisos = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda parent, titulo, texto: avisos.append(texto)))
    page = ConductalesPage()
    page.tabla.setItem(0, 9, QTableWidgetItem(""))    # el primer tramo sin cota inicial
    page._calcular()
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


def _accion(ventana, texto):
    menu = ventana.menuBar().actions()[0].menu()
    next(a for a in menu.actions() if texto in a.text()).trigger()


def test_exportar_memoria_completa_txt_y_word(qapp, tmp_path, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a)))
    ventana = _ventana_con_las_tres_memorias()

    ruta_txt = tmp_path / "memoria.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(ruta_txt), "")))
    _accion(ventana, "(Texto)")
    texto = ruta_txt.read_text(encoding="utf-8")
    assert "MEMORIA DE CÁLCULO" in texto and texto.count("INGROHYDRA") >= 3

    pytest.importorskip("docx")
    ruta_docx = tmp_path / "memoria.docx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(ruta_docx), "")))
    _accion(ventana, "(Word)")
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
    assert page.tabla.rowCount() == 12 and "CUMPLE" in page.resumen.text()

    page.diametro.setCurrentText("110")           # diámetro fijo, demasiado chico
    page._calcular()
    assert page._ultimo_resultado.diametro == pytest.approx(0.110)
    assert "NO CUMPLE" in page.resumen.text()
    assert page.memoria_actual() is not None and page.panel_exportar.botones["pdf"].isEnabled()
    assert "CONDUCCIÓN A PRESIÓN" in page.memoria_browser.toPlainText().upper()


def test_presion_calcula_el_caudal_para_una_carga(qapp):
    from ui.pages.presion_page import MODO_CAUDAL, PresionPage

    page = PresionPage()
    assert page.carga.isHidden() and not page.caudal.isHidden()
    page.modo.setCurrentText(MODO_CAUDAL)
    assert page.caudal.isHidden() and not page.carga.isHidden()
    page.carga.setValue(8.0)
    page.diametro.setCurrentText("63")
    page._calcular()
    assert page._ultimo_resultado.perdida_total == pytest.approx(8.0, abs=1e-6)
    assert "Carga disponible" in page.memoria_browser.toPlainText()


def test_bajantes_trae_las_bajadas_de_canales(qapp):
    ventana = MainWindow()
    canales, bajantes = ventana.tabs.widget(0), ventana.tabs.widget(1)
    canales.combo_modo_area.setCurrentIndex(1)
    canales.n_tramos.setValue(3)
    bajantes._traer_de_canales()
    cantidad, ls = canales.caudal_por_bajada()
    assert cantidad == bajantes.tabla.rowCount() == 3
    assert float(bajantes.tabla.item(2, 1).text()) == pytest.approx(ls, abs=0.005)


def test_conductales_con_precios_arma_el_presupuesto_y_acepta_coma(qapp):
    from ui.pages.conductales_page import ConductalesPage

    page = ConductalesPage()
    page._calcular()                                  # los datos iniciales calculan sin tocar nada
    assert "Metros de caño" in page.resumen_costos.text() and "Costo" not in page.resumen_costos.text()
    page.tabla.setItem(0, 1, QTableWidgetItem("12,5"))
    for fila in range(page.precios.rowCount()):
        page.precios.setItem(fila, 1, QTableWidgetItem("1.000,5".replace(".", "")))
    page._calcular()
    assert "12.5 m" in page.resumen_costos.text() and "Costo total: $ 12.506" in page.resumen_costos.text()


def test_ventana_tiene_la_pestana_presion(qapp):
    ventana = MainWindow()
    assert [ventana.tabs.tabText(i) for i in range(ventana.tabs.count())] == [
        "Canales", "Bajantes", "Conductales", "Presión"]


def test_buscar_localidad_sin_tildes_y_abrir_archivos_con_los_nombres_viejos(qapp):
    from ingro_brand.estado_widgets import aplicar_estado, capturar_estado
    from ui.pages.canales_page import CanalesPage

    page = CanalesPage()
    page.localidad.lineEdit().textEdited.emit("cordob")
    opciones = page.localidad.completer().completionModel()
    assert [opciones.index(i, 0).data() for i in range(opciones.rowCount())] == [
        "Córdoba (Córdoba)", "Río Cuarto (Córdoba)"]

    page.localidad.setCurrentText("Córdoba (Córdoba)")
    estado = capturar_estado(page)
    clave = next(k for k, v in estado.items() if v == "Córdoba (Córdoba)")
    otra = CanalesPage()
    assert aplicar_estado(otra, {**estado, clave: "Cordoba (Cordoba)"}) == []
    assert otra.localidad.currentText() == "Córdoba (Córdoba)"
    assert otra.intensidad.value() == pytest.approx(125.0)
