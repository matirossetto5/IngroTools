"""Informe (HTML + exportación PDF/Word) y esquema de cargas en PySide6. Offscreen; se
salta si PySide6 o matplotlib no están instalados."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtCore import QUrl
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from fundar.reporte.informe import construir_informe, segmentos, texto_de_runs
from fundar import controlador as ctrl
from fundar.ui_pyside import dialogos
from fundar.ui_pyside.esquema_cargas import EsquemaCargasWidget
from fundar.ui_pyside.estado import EstadoFundacion
from fundar.ui_pyside.informe_html import _span, construir_html
from fundar.ui_pyside.zapata_widget import ZapataWidget
from fundar.ui_pyside.pages.informe_page import InformePage

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture(scope="module")
def rz():
    resultado, _ = ctrl.calcular_desde_hipotesis(ctrl.campos_por_defecto(), ctrl.hipotesis_por_defecto())
    return resultado


@pytest.fixture
def estado(qapp):
    e = EstadoFundacion()
    e.recalcular()
    return e


# ---- informe_html (sin Qt) ---------------------------------------------------
def test_html_incluye_cada_verificacion_y_las_secciones(rz):
    html = construir_html(rz).html
    for estilo, runs in segmentos(construir_informe(rz)):
        if estilo in ("seccion", "titulo"):
            assert texto_de_runs(runs).split("\n")[0] in html
    # Los símbolos con subíndice (σ_max) se parten en fragmentos: se compara el prefijo.
    for v in rz.verificaciones:
        assert v.nombre.split(" (")[0] in html


def test_html_trae_formulas_y_esquema_de_cargas_como_imagenes(rz):
    informe = construir_html(rz)
    assert "cargas" in informe.recursos and informe.recursos["cargas"].startswith(PNG)
    formulas = [n for n in informe.recursos if n.startswith("formula")]
    assert formulas and all(informe.recursos[n].startswith(PNG) for n in formulas)
    for nombre in informe.recursos:
        assert f'src="{nombre}"' in informe.html


def test_el_esquema_de_cargas_va_justo_despues_de_las_combinaciones_criticas(rz):
    html = construir_html(rz).html
    secciones = [texto_de_runs(r) for e, r in segmentos(construir_informe(rz)) if e == "seccion"]
    siguiente = secciones[secciones.index("Combinaciones críticas") + 1]
    i_criticas = html.index("Combinaciones críticas")
    i_cargas = html.index('src="cargas"')
    assert i_criticas < i_cargas < html.index(siguiente, i_criticas + 1)


def test_el_texto_se_escapa(rz):
    assert "&lt;" in _span("a<b", "normal") and "<b" not in _span("a<b", "normal")
    assert _span("x", "sub") == "<sub>x</sub>" and _span("2", "sup") == "<sup>2</sup>"
    assert "color" in _span("ok", "ok") and "font-weight" in _span("no", "fail")


# ---- InformePage ---------------------------------------------------------------
def test_el_informe_se_arma_al_mostrarse_y_no_antes(estado):
    page = InformePage(estado)
    assert page._sucio and page.browser.toPlainText().strip() == ""    # sin render previo
    page.show()
    assert not page._sucio
    texto = page.browser.toPlainText()
    assert "Datos" in texto and "Combinaciones críticas" in texto
    page.hide()


def test_el_informe_registra_las_imagenes_en_el_documento(estado):
    page = InformePage(estado)
    page.refrescar()
    doc = page.browser.document()
    imagen = doc.resource(QTextDocument.ImageResource, QUrl("cargas"))
    assert not imagen.isNull()


def test_cambio_de_resultado_con_la_pestana_oculta_solo_marca_sucio(estado):
    page = InformePage(estado)
    page.refrescar()
    estado.set_campos(L="3.1", B="3.1")
    estado.recalcular()
    assert page._sucio
    page.refrescar()
    assert not page._sucio


def test_sin_resultado_explica_el_motivo_y_bloquea_la_exportacion(qapp):
    e = EstadoFundacion()
    e.set_campo("L", "")
    e.recalcular()
    page = InformePage(e)
    page.refrescar()
    assert "L base" in page.browser.toPlainText()
    assert not page.boton_pdf.isEnabled() and not page.boton_word.isEnabled() and not page.boton_txt.isEnabled()


def test_exportar_pdf_genera_el_archivo(estado, tmp_path, monkeypatch):
    ruta = tmp_path / "memoria.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(ruta), "")))
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a)))
    estado.nombre_fundacion = "Zapata Z1"
    InformePage(estado)._exportar_pdf()
    assert ruta.read_bytes().startswith(b"%PDF") and avisos


def test_exportar_word_genera_el_archivo(estado, tmp_path, monkeypatch):
    pytest.importorskip("docx")
    ruta = tmp_path / "memoria.docx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(ruta), "")))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    InformePage(estado)._exportar_word()
    assert ruta.read_bytes().startswith(b"PK")           # .docx = zip


def test_exportar_cancelando_el_dialogo_no_hace_nada(estado, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    InformePage(estado)._exportar_pdf()                   # no debe fallar ni crear nada


def test_nombre_de_archivo_usa_la_fundacion(estado, monkeypatch):
    nombres = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda parent, titulo, nombre, filtro: nombres.append(nombre) or ("", "")))
    estado.nombre_fundacion = "Zapata Z1"
    InformePage(estado)._exportar_pdf()
    assert nombres == ["memoria_Zapata_Z1.pdf"]


# ---- diálogo de python-docx ----------------------------------------------------
def _falta_docx():
    raise ModuleNotFoundError("docx")


def test_docx_ok_llama_exito(qapp):
    llamados = []
    assert dialogos.exportar_docx_con_autoinstall(None, lambda: None, exito=lambda: llamados.append(1))
    assert llamados == [1]


def test_docx_otro_error_se_muestra(qapp, monkeypatch):
    errores = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda p, t, m: errores.append(m)))

    def falla():
        raise RuntimeError("disco lleno")
    assert not dialogos.exportar_docx_con_autoinstall(None, falla, exito=lambda: None)
    assert errores and "disco lleno" in errores[0]


def test_docx_faltante_y_el_usuario_no_quiere_instalar(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    instalado = []
    monkeypatch.setattr(ctrl, "instalar_docx", lambda: instalado.append(1) or (True, ""))
    assert not dialogos.exportar_docx_con_autoinstall(None, _falta_docx, exito=lambda: None)
    assert not instalado


def test_docx_faltante_se_instala_y_reintenta(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(ctrl, "instalar_docx", lambda: (True, ""))
    intentos, exitos = [], []

    def generar():
        intentos.append(1)
        if len(intentos) == 1:
            raise ModuleNotFoundError("docx")
    assert dialogos.exportar_docx_con_autoinstall(None, generar, exito=lambda: exitos.append(1))
    assert len(intentos) == 2 and exitos == [1]


def test_docx_faltante_y_la_instalacion_falla(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(ctrl, "instalar_docx", lambda: (False, "sin internet"))
    errores = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda p, t, m: errores.append(m)))
    assert not dialogos.exportar_docx_con_autoinstall(None, _falta_docx, exito=lambda: None)
    assert "sin internet" in errores[0] and "pip install" in errores[0]


# ---- esquema de cargas ---------------------------------------------------------
def test_esquema_de_cargas_con_y_sin_resultado(qapp):
    e = EstadoFundacion()
    e.set_campo("L", "")
    e.recalcular()
    w = EsquemaCargasWidget(e)
    assert not w.mostrando_esquema
    e.set_campo("L", "2.6")
    e.recalcular()
    assert w.mostrando_esquema and not w.visor.pixmap_mostrado.isNull()


def test_esquema_de_cargas_se_escala_al_ancho(estado):
    w = EsquemaCargasWidget(estado)
    w.resize(420, 500)
    w.show()
    qapp = QApplication.instance()
    qapp.processEvents()
    ancho_chico = w.visor.pixmap_mostrado.width()
    w.resize(900, 500)
    qapp.processEvents()
    assert w.visor.pixmap_mostrado.width() > ancho_chico
    w.hide()


def test_la_ventana_ya_no_tiene_pestanas_provisorias(qapp):
    w = ZapataWidget()
    assert [type(w.tabs.widget(i)).__name__ for i in range(w.tabs.count())] == [
        "CargasPage", "DatosPage", "Vista3DPage", "ComputosPage", "InformePage"]
    assert isinstance(w.tabs.widget(4), InformePage)


def test_exportar_texto_usa_el_motor_comun(estado, tmp_path, monkeypatch):
    """PDF, Word y texto: los tres formatos de todas las herramientas, con el mismo contenido."""
    ruta = tmp_path / "memoria.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(ruta), "")))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    estado.nombre_fundacion = "Zapata Z1"
    InformePage(estado)._exportar_txt()
    texto = ruta.read_text(encoding="utf-8")
    assert "MEMORIA DE CÁLCULO" in texto and len(texto) > 500
