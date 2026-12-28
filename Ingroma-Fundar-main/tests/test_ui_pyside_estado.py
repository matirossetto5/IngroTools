"""Estado compartido y pestaña «Geometría y datos» (PySide6). Offscreen; se salta
si PySide6 no está instalado."""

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

from PySide6.QtWidgets import QApplication

from fundar import controlador as ctrl
from fundar.ui_pyside.estado import FALLA, OK, PENDIENTE, EstadoFundacion
from fundar.ui_pyside.zapata_widget import ZapataWidget
from fundar.ui_pyside.pages.cargas_page import CargasPage
from fundar.ui_pyside.pages.datos_page import DatosPage, etiqueta_html, m_a_mm, mm_a_m


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


def test_conversion_de_diametros_mm_a_m():
    assert mm_a_m("16") == "0.016" and mm_a_m("") == "" and mm_a_m("x") == ""
    assert m_a_mm("0.016") == "16" and m_a_mm("", "16") == "16"


def test_etiquetas_con_subindice():
    assert etiqueta_html("f_y") == "f<sub>y</sub>"
    assert etiqueta_html("D_f (profundidad)") == "D<sub>f</sub> (profundidad)"
    assert etiqueta_html("L (largo, x)") == "L (largo, x)"


def test_estado_calcula_con_los_datos_por_defecto(qapp):
    e = EstadoFundacion()
    assert e.recalcular() is True
    assert e.resultado is not None and e.combos
    assert e.nivel_estado in (OK, FALLA)


def test_estado_dato_incompleto_no_levanta_excepcion(qapp):
    e = EstadoFundacion()
    e.set_campo("L", "")
    assert e.recalcular() is False
    assert e.resultado is None and e.nivel_estado == PENDIENTE and "L base" in e.mensaje


def test_estado_emite_senales_y_agrupa_cambios(qapp):
    e = EstadoFundacion(retardo_ms=10_000)       # que el timer no corra solo
    cambios, resultados = [], []
    e.datos_cambiaron.connect(lambda: cambios.append(1))
    e.resultado_cambiado.connect(lambda: resultados.append(1))
    e.set_campo("h", "0.60")
    e.set_campo("h", "0.60")                      # mismo valor: no es un cambio
    e.set_campos(L="3.0", B="3.0")
    assert len(cambios) == 2 and not resultados   # recalculo diferido (debounce)
    e.recalcular()
    assert len(resultados) == 1


def test_cambiar_la_geometria_cambia_el_resultado_de_cargas(qapp):
    """Lo que no se podía hacer antes: Cargas usa los datos reales de Geometría."""
    ventana = ZapataWidget()
    datos = ventana.tabs.widget(1)
    ventana.estado.recalcular()
    n_antes = len(ventana.estado.resultado.verificaciones)
    q_antes = ventana.estado.resultado.entrada.get("suelo")
    datos._edits["L"].setText("1.0")
    datos._edits["L"].textEdited.emit("1.0")
    datos._edits["B"].setText("1.0")
    datos._edits["B"].textEdited.emit("1.0")
    ventana.estado.recalcular()
    assert ventana.estado.campos["L"] == "1.0"
    assert ventana.estado.nivel_estado == FALLA         # una base de 1x1 m con esas cargas no verifica
    assert "NO VERIFICA" in ventana.tabs.widget(0)._estado.text()
    assert len(ventana.estado.resultado.verificaciones) >= 1 and n_antes >= 1 and q_antes is not None


def test_datos_page_refleja_el_estado_y_viceversa(qapp):
    e = EstadoFundacion()
    page = DatosPage(e)
    assert page._edits["L"].text() == e.campos["L"]
    assert page._combos["db"].currentText() == "16"
    page._combos["db"].setCurrentText("20")
    assert e.campos["db"] == "0.02"
    page._checks["incluir_sup"].setChecked(False)
    assert e.campos["incluir_sup"] is False and not page._combos["db_top"].isEnabled()
    page._combos["ecc_lado"].setCurrentText("+x")
    assert page._edits["ecc_dist"].isEnabled()
    page._edits["ecc_dist"].setText("0.5")
    page._edits["ecc_dist"].textEdited.emit("0.5")
    assert e.campos["ecc_dist"] == "0.5"
    page._combos["ecc_lado"].setCurrentText("centrada")
    assert e.campos["ecc_dist"] == "" and not page._edits["ecc_dist"].isEnabled()


def test_combos_de_diametro_del_tronco_muestran_y_guardan_su_defecto(qapp):
    e = EstadoFundacion()
    DatosPage(e)
    assert e.campos["tronco_de_esq"] == "12" and e.campos["tronco_de"] == "6"


def test_reemplazar_datos_repuebla_todas_las_pestanas(qapp):
    e = EstadoFundacion()
    datos = DatosPage(e)
    cargas = CargasPage(e)
    campos = ctrl.campos_por_defecto()
    campos.update(L="4.2", f1="1.0")
    hipotesis = ctrl.hipotesis_por_defecto()[:2]
    e.reemplazar(campos, hipotesis)
    assert datos._edits["L"].text() == "4.2"
    assert cargas._f1.currentText() == "1.0"
    assert cargas._tabla_hip.rowCount() == 2


def test_editar_hipotesis_actualiza_el_estado(qapp):
    e = EstadoFundacion()
    cargas = CargasPage(e)
    n = len(e.hipotesis)
    cargas._agregar_fila_hip({"tipo": "S", "nombre": "Nieve", "Rx": "0", "Ry": "0", "Rz": "-3",
                              "Mx": "0", "My": "0", "Mz": "0"})
    assert len(e.hipotesis) == n + 1 and e.hipotesis[-1]["tipo"] == "S"
    cargas._tabla_hip.selectRow(cargas._tabla_hip.rowCount() - 1)
    cargas._quitar_fila_hip()
    assert len(e.hipotesis) == n


def test_calcular_con_datos_incompletos_avisa(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda parent, titulo, texto: avisos.append(texto)))
    e = EstadoFundacion()
    e.set_campo("h", "")
    CargasPage(e)._calcular()
    assert avisos and "h base" in avisos[0]
