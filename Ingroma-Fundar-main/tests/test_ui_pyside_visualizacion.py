"""Vista 3D, esquemas y Cómputos (PySide6) sobre el estado compartido. Offscreen; se
salta si PySide6 no está instalado."""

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

from PySide6.QtWidgets import QApplication

from fundar.calculo.computos import computar_materiales
from fundar.ui_pyside.esquemas import EsquemasWidget
from fundar.ui_pyside.estado import EstadoFundacion
from fundar.ui_pyside.zapata_widget import ZapataWidget
from fundar.ui_pyside.modelo import excentricidad, valor
from fundar.ui_pyside.pages.computos_page import ComputosPage
from fundar.ui_pyside.pages.vista3d_page import VISTAS_3D, Vista3DPage


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def estado(qapp):
    e = EstadoFundacion()
    e.recalcular()
    return e


# ---- modelo.py -------------------------------------------------------------
def test_valor_tolerante_a_datos_a_medio_escribir():
    assert valor({"L": "2,5"}, "L", 9.0) == 2.5
    assert valor({"L": ""}, "L", 9.0) == 9.0
    assert valor({"L": "2."}, "L", 9.0) == 2.0
    assert valor({}, "L", 9.0) == 9.0 and valor({"L": "x"}, "L", 9.0) == 9.0


def test_excentricidad_centrada_y_en_un_lado():
    assert excentricidad({"ecc_lado": "centrada"}, 2.6, 2.6, 0.4, 0.4) == (0.0, 0.0)
    pos_x, pos_y = excentricidad({"ecc_lado": "+x", "ecc_dist": "0.1", "h": "0.5", "Df": "1"},
                                 2.6, 2.6, 0.4, 0.4)
    assert pos_x == pytest.approx(2.6 / 2 - 0.1 - 0.4 / 2) and pos_y == 0.0
    assert excentricidad({"ecc_lado": "+x", "ecc_dist": "abc"}, 2.6, 2.6, 0.4, 0.4) == (0.0, 0.0)


# ---- Vista 3D --------------------------------------------------------------
def test_vista3d_dibuja_el_modelo(estado):
    page = Vista3DPage(estado)
    assert len(page.ax.collections) > 0
    assert "L$=2.6" in page.ax.get_title()


def test_vista3d_botones_de_vista_y_zoom(estado):
    page = Vista3DPage(estado)
    for _, azim, elev in VISTAS_3D:
        page.fijar_vista(azim, elev)
        assert (page.ax.azim, page.ax.elev) == pytest.approx((azim, elev))
    lo, hi = page.ax.get_xlim3d()

    class Rueda:
        button = "up"
    page._zoom(Rueda())
    lo2, hi2 = page.ax.get_xlim3d()
    assert (hi2 - lo2) == pytest.approx((hi - lo) * 0.9)


def test_vista3d_conserva_la_camara_y_sigue_los_datos(estado):
    page = Vista3DPage(estado)
    page.fijar_vista(-90, 0)
    estado.set_campos(L="3.4", B="3.0")
    estado.recalcular()
    assert (page.ax.azim, page.ax.elev) == pytest.approx((-90, 0))
    assert "L$=3.4" in page.ax.get_title()


def test_vista3d_con_datos_invalidos_no_rompe(estado):
    page = Vista3DPage(estado)
    estado.set_campo("L", "0")
    estado.recalcular()
    assert len(page.ax.collections) == 0      # no hay nada que dibujar, pero no falla


def test_la_rotacion_con_el_mouse_esta_conectada_a_este_canvas(estado):
    page = Vista3DPage(estado)
    assert page.ax.figure.canvas is page.canvas
    assert page.ax._rotate_btn      # `mouse_init` del eje 3D (rotar con el botón izquierdo)


# ---- Esquemas ---------------------------------------------------------------
def test_esquemas_planta_y_cortes(estado):
    w = EsquemasWidget(estado)
    assert w.canvas is not None
    for clave in ("planta", "corte_x", "corte_y"):
        w.set_vista(clave)
        assert w.canvas is not None and len(w.canvas.figure.axes) >= 1
        assert w._botones[clave].isChecked()


def test_esquemas_sin_resultado_explican_por_que(qapp):
    e = EstadoFundacion()
    e.set_campo("L", "")
    e.recalcular()
    w = EsquemasWidget(e)
    assert w.canvas is None
    from PySide6.QtWidgets import QLabel
    textos = [lab.text() for lab in w.findChildren(QLabel)]
    assert any("L base" in t for t in textos)


def test_esquemas_se_actualizan_al_cambiar_los_datos(estado):
    w = EsquemasWidget(estado)
    antes = w.canvas
    estado.set_campo("L", "3.2")
    estado.recalcular()
    assert w.canvas is not antes and w.canvas is not None


# ---- Cómputos ---------------------------------------------------------------
def test_computos_muestra_todos_los_items_agrupados_por_rubro(estado):
    page = ComputosPage(estado)
    esperados = computar_materiales(estado.resultado)
    rubros = {i.rubro or "Otros" for i in esperados}
    assert page.arbol.topLevelItemCount() == len(rubros)
    hijos = sum(page.arbol.topLevelItem(i).childCount() for i in range(page.arbol.topLevelItemCount()))
    assert hijos == len(esperados)
    primero = page.arbol.topLevelItem(0).child(0)
    assert primero.text(3)              # tiene unidad


def test_computos_sin_resultado_muestra_el_motivo(qapp):
    e = EstadoFundacion()
    e.set_campo("h", "")
    e.recalcular()
    page = ComputosPage(e)
    assert page.arbol.topLevelItemCount() == 1 and "h base" in page.arbol.topLevelItem(0).text(0)


def test_computos_se_actualiza_con_el_estado(estado):
    page = ComputosPage(estado)
    cantidad = lambda: page.arbol.topLevelItem(0).child(0).text(2)
    antes = cantidad()
    estado.set_campos(L="4.0", B="4.0", h="0.80")
    estado.recalcular()
    assert cantidad() != antes


def test_ventana_tiene_las_pestanas_migradas(qapp):
    w = ZapataWidget()
    assert isinstance(w.tabs.widget(2), Vista3DPage) and isinstance(w.tabs.widget(3), ComputosPage)


# ---- Esquemas del tronco ---------------------------------------------------
def test_esquemas_tronco_solo_si_esta_armado(qapp):
    from fundar import controlador as ctrl
    campos = ctrl.campos_por_defecto()
    campos.update(tronco_n_esquina="", tronco_n_cara_x="", tronco_n_cara_y="")
    sin = EstadoFundacion(campos)
    sin.recalcular()
    w = EsquemasWidget(sin)
    assert w.vistas_disponibles() == ["planta", "corte_x", "corte_y"]

    campos = ctrl.campos_por_defecto()
    campos.update(tronco_n_esquina="4", tronco_de_esq="16")
    con = EstadoFundacion(campos)
    con.recalcular()
    w = EsquemasWidget(con)
    assert {"tronco_seccion", "tronco_x", "tronco_y"} <= set(w.vistas_disponibles())
    for clave in ("tronco_seccion", "tronco_x", "tronco_y"):
        w.set_vista(clave)
        assert w.canvas is not None

    # Si el tronco deja de estar armado, la vista elegida vuelve a la planta.
    con.set_campos(tronco_n_esquina="", tronco_n_cara_x="", tronco_n_cara_y="")
    con.recalcular()
    assert w.vista == "planta" and "tronco_x" not in w.vistas_disponibles()
