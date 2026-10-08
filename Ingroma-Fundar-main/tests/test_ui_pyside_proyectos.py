"""Base combinada, plano de fundaciones y gestión de proyectos (PySide6). Offscreen; se
salta si PySide6 no está instalado."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication, QMessageBox

from fundar.core import proyecto as core_proyecto
from fundar.core.proyecto import Fundacion, Grilla, Proyecto, TipoFundacion, cargar
from fundar.ui import controlador as ctrl
from fundar.ui_pyside import proyectos as ui
from fundar.ui_pyside.pages.combinada_page import PanelCombinada, cols_hip
from fundar.ui_pyside.pages.grilla_page import (
    PanelGrilla,
    fmt_separaciones,
    parsear_separaciones,
)
from fundar.ui_pyside.panel_zapata import PanelZapata


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture(autouse=True)
def sin_dialogos(monkeypatch):
    """Los QMessageBox bloquearían el test: se registran y se responde «Sí»/«Aceptar»."""
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    return avisos


# ------------------------------------------------------------------ base combinada
def test_combinada_calcula_con_los_datos_por_defecto(qapp):
    p = PanelCombinada()
    assert p.calcular(avisar=False) is True
    assert "columnas" in p._lbl_estado.text()
    assert "Armaduras adoptadas" in p.texto.toPlainText()
    assert "Transversal columna 2" in p.texto.toPlainText()


def test_combinada_ida_y_vuelta_de_datos(qapp):
    p = PanelCombinada()
    campos = ctrl.campos_por_defecto_combinada(2)
    campos["L"] = "5.5"
    campos["tipo_columna_2"] = "borde"
    campos["tronco_gancho_1"] = True
    campos["tronco_verificar"] = False
    p.cargar_datos(campos, ctrl.hipotesis_por_defecto_combinada(2))
    leidos = p.obtener_datos()["campos"]
    for clave in ("L", "tipo_columna_2", "tronco_gancho_1", "tronco_verificar", "bx_1", "pos_x_2"):
        assert leidos[clave] == campos[clave], clave
    assert leidos["n_columnas"] == "2"


def test_combinada_cambiar_n_conserva_datos_y_completa_las_nuevas(qapp):
    p = PanelCombinada()
    datos = ctrl.campos_por_defecto_combinada(2)
    datos["bx_1"] = "0.55"
    p.cargar_datos(datos, ctrl.hipotesis_por_defecto_combinada(2))
    p._spin_n.setValue(3)
    p._aplicar_n_columnas()
    c = p.obtener_datos()["campos"]
    assert c["n_columnas"] == "3" and c["bx_1"] == "0.55"
    assert c["bx_3"] == "0.4" and c["pos_y_3"] == "0" and c["pos_x_3"] != ""
    assert len(cols_hip(3)) == p.tabla.columnCount() == 2 + 5 * 3
    assert all(f"Rz_3" in h for h in p.obtener_datos()["hipotesis"])


def test_combinada_achicar_y_agrandar_no_resucita_columnas_borradas(qapp):
    p = PanelCombinada()
    p.cargar_datos(ctrl.campos_por_defecto_combinada(3), ctrl.hipotesis_por_defecto_combinada(3))
    p._edits["bx_3"].setText("0.99")
    p._spin_n.setValue(2)
    p._aplicar_n_columnas()
    assert "bx_3" not in p.obtener_datos()["campos"]
    p._spin_n.setValue(3)
    p._aplicar_n_columnas()
    assert p.obtener_datos()["campos"]["bx_3"] == "0.4"      # default, no el 0.99 viejo


def test_combinada_hipotesis_agregar_editar_quitar(qapp):
    p = PanelCombinada()
    n = len(p.obtener_datos()["hipotesis"])
    p._agregar_hip()
    assert len(p.obtener_datos()["hipotesis"]) == n + 1
    p.tabla.item(n, 1).setText("Mi carga")                  # columna «nombre»
    col_rz1 = cols_hip(2).index("Rz_1")
    p.tabla.item(n, col_rz1).setText("-12.5")
    fila = p.obtener_datos()["hipotesis"][n]
    assert fila["nombre"] == "Mi carga" and fila["Rz_1"] == "-12.5"
    p.tabla.cellWidget(n, 0).setCurrentText("W")
    assert p.obtener_datos()["hipotesis"][n]["tipo"] == "W"
    p.tabla.setCurrentCell(n, 1)
    p._quitar_hip()
    assert len(p.obtener_datos()["hipotesis"]) == n


def test_combinada_dato_invalido_no_levanta_y_avisa(qapp, sin_dialogos):
    p = PanelCombinada()
    p._edits["L"].setText("")
    assert p.calcular() is False
    assert any(a.startswith("warning") for a in sin_dialogos)


def test_combinada_exporta_texto_y_pdf(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    p = PanelCombinada()
    p.calcular(avisar=False)
    txt, pdf = tmp_path / "m.txt", tmp_path / "m.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(txt), ""))
    p._exportar_texto()
    assert txt.read_text(encoding="utf-8").startswith("===")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    p._exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF"


# ------------------------------------------------------------------ plano (grilla)
def test_parseo_de_separaciones():
    assert parsear_separaciones("4, 5; 4  x -2 0") == [4.0, 5.0, 4.0]
    assert fmt_separaciones([4.0, 5.5]) == "4, 5.5"


def test_grilla_actualiza_ejes_asigna_y_cuenta(qapp):
    g = Grilla()
    nombres = ["Z1", "Z2"]
    panel = PanelGrilla(g, lambda: nombres)
    panel.edit_x.setText("4, 5")
    panel.edit_y.setText("3")
    panel._actualizar_ejes()
    assert g.sep_x == [4.0, 5.0] and g.sep_y == [3.0]
    menu = panel.construir_menu((0, 0))
    etiquetas = [a.text().strip() for a in menu.actions() if a.text()]
    assert etiquetas[0].startswith("Eje A-1") and "Z1" in etiquetas and "Quitar asignación" in etiquetas
    next(a for a in menu.actions() if a.text().strip() == "Z1").trigger()
    next(a for a in panel.construir_menu((2, 1)).actions() if a.text().strip() == "Z1").trigger()
    assert g.asignada(0, 0) == "Z1"
    assert "Z1 ×2" in panel.lbl_conteo.text() and "Total: 2" in panel.lbl_conteo.text()
    next(a for a in panel.construir_menu((0, 0)).actions()
         if a.text() == "Quitar asignación").trigger()
    assert g.asignada(0, 0) is None and "Total: 1" in panel.lbl_conteo.text()


def test_grilla_clic_sobre_nudo_y_arrastre_no_asigna(qapp, monkeypatch):
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    panel = PanelGrilla(g, lambda: ["Z1"])
    abiertos = []
    monkeypatch.setattr(panel, "construir_menu",
                        lambda nudo: abiertos.append(nudo) or SimpleNamespace(exec=lambda pos: None))
    ax = panel._ax

    def evento(x, y, px=100, py=100):
        return SimpleNamespace(inaxes=ax, xdata=x, ydata=y, x=px, y=py, button=1)

    panel._on_press(evento(g.posiciones_x()[1], g.posiciones_y()[0]))
    panel._on_release(evento(0, 0))
    assert abiertos == [(1, 0)]
    panel._on_press(evento(0.0, 0.0))                       # arrastre: no abre menú
    panel._on_motion(evento(0.0, 0.0, px=160, py=140))
    panel._on_release(evento(0, 0))
    assert abiertos == [(1, 0)] and panel._vista is not None
    panel._ajustar_vista()
    assert panel._vista is None
    panel._on_press(SimpleNamespace(inaxes=None, xdata=None, ydata=None, x=0, y=0, button=1))
    assert panel._pan is None


def test_grilla_zoom_con_rueda(qapp):
    panel = PanelGrilla(Grilla(sep_x=[4.0], sep_y=[3.0]), lambda: [])
    x0, x1 = panel._ax.get_xlim()
    panel._on_scroll(SimpleNamespace(inaxes=panel._ax, xdata=(x0 + x1) / 2, ydata=1.0, button="up"))
    nx0, nx1 = panel._vista[0], panel._vista[1]
    assert (nx1 - nx0) < (x1 - x0)


# ----------------------------------------------------------------------- proyectos
def _proyecto(tmp_path):
    proy = Proyecto(nombre="Obra X", cliente="C", obra="O", ingeniero="I", matricula="M")
    ruta = str(tmp_path / "obra_x.json")
    core_proyecto.guardar(proy, ruta)
    return proy, ruta


def test_ventana_crea_una_fundacion_por_defecto_y_muestra_el_panel(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    assert len(proy.fundaciones) == 1 and isinstance(v.panel, PanelZapata)
    assert v.panel.estado.nombre_fundacion == "Fundación 1"
    assert v.panel.estado.meta_proyecto["cliente"] == "C"
    assert v.lista.count() == 1


def test_agregar_combinada_duplicar_renombrar_y_eliminar(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._agregar(TipoFundacion.BASE_COMBINADA)
    assert isinstance(v.panel, PanelCombinada) and v._idx_actual == 1
    assert "[Base combinada]" in v.lista.item(1).text()

    v._duplicar()
    assert [f.nombre for f in proy.fundaciones][-2:] == ["Fundación 2", "Fundación 2 (copia)"]
    assert proy.fundaciones[2].tipo is TipoFundacion.BASE_COMBINADA

    proy.grilla.sep_x, proy.grilla.sep_y = [4.0], [3.0]
    proy.grilla.asignar(0, 0, "Fundación 2")
    v._renombrar("Combinada A")
    assert proy.fundaciones[2].nombre == "Combinada A"
    assert proy.grilla.asignada(0, 0) == "Fundación 2"      # el renombrado apunta a la copia
    v._seleccionar(1)
    v._renombrar("Combinada B")
    assert proy.grilla.asignada(0, 0) == "Combinada B"      # y acá sí arrastra la asignación

    v._eliminar()
    assert len(proy.fundaciones) == 2 and proy.grilla.asignada(0, 0) is None


def test_no_se_elimina_la_ultima_fundacion(qapp, tmp_path, sin_dialogos):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._eliminar()
    assert len(proy.fundaciones) == 1 and any("al menos una" in a for a in sin_dialogos)


def test_cambiar_de_fundacion_conserva_lo_editado(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v.panel.estado.set_campo("L", "3.3")
    v._agregar(TipoFundacion.ZAPATA_AISLADA)
    assert v.panel.estado.campos["L"] == ctrl.campos_por_defecto()["L"]    # la nueva trae defaults
    v._seleccionar(0)
    assert v.panel.estado.campos["L"] == "3.3"
    assert proy.fundaciones[0].campos["L"] == "3.3"


def test_guardar_y_reabrir_ida_y_vuelta(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._agregar(TipoFundacion.BASE_COMBINADA)
    v.panel._edits["L"].setText("6.1")
    proy.grilla.sep_x = [4.0, 5.0]
    assert v._guardar(avisar=False)
    recargado = cargar(ruta)
    assert [f.tipo for f in recargado.fundaciones] == [
        TipoFundacion.ZAPATA_AISLADA, TipoFundacion.BASE_COMBINADA]
    assert recargado.fundaciones[1].campos["L"] == "6.1" and recargado.grilla.sep_x == [4.0, 5.0]
    ui.VentanaProyecto(recargado, ruta)                      # se reabre sin errores


def test_plano_de_fundaciones_se_muestra_y_se_vuelve_a_una_fundacion(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._mostrar_grilla()
    assert v._mostrando_grilla and v.pila.currentWidget() is v._panel_grilla
    v._on_fila(0)
    assert not v._mostrando_grilla and v.pila.currentWidget() is v.panel


def test_exportar_informe_del_proyecto_pdf(qapp, tmp_path, monkeypatch, sin_dialogos):
    from PySide6.QtWidgets import QFileDialog
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._agregar(TipoFundacion.BASE_COMBINADA)
    pdf = tmp_path / "proyecto.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    v._exportar_proyecto_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF"
    assert any("Base combinada" in a and "exportar desde su propio panel" in a for a in sin_dialogos)


def test_muro_de_contencion_muestra_el_panel_en_desarrollo(qapp, tmp_path):
    proy, ruta = _proyecto(tmp_path)
    v = ui.VentanaProyecto(proy, ruta)
    v._agregar(TipoFundacion.MURO_CONTENCION)
    assert isinstance(v.panel, ui.PanelEnDesarrollo)
    assert v.panel.obtener_datos() == {"campos": {}, "hipotesis": []}
    v._seleccionar(0)                                        # sincroniza sin romper


def test_pantalla_inicio_lista_y_abre_proyectos(qapp, tmp_path, monkeypatch):
    proy, ruta = _proyecto(tmp_path)
    monkeypatch.setattr(ui, "listar_proyectos", lambda: [ruta])
    inicio = ui.PantallaInicio()
    assert inicio.lista.count() == 1 and inicio.lista.item(0).text() == "obra_x"
    abiertos = []
    inicio.proyecto_abierto.connect(lambda p, r: abiertos.append((p.nombre, r)))
    inicio.lista.setCurrentRow(0)
    inicio._abrir_seleccion()
    assert abiertos == [("Obra X", ruta)]


def test_pantalla_inicio_vacia_no_abre_nada(qapp, monkeypatch):
    monkeypatch.setattr(ui, "listar_proyectos", lambda: [])
    inicio = ui.PantallaInicio()
    abiertos = []
    inicio.proyecto_abierto.connect(lambda *a: abiertos.append(a))
    inicio._abrir_seleccion()
    assert abiertos == [] and "todavía no hay" in inicio.lista.item(0).text()


def test_navegacion_inicio_proyecto_inicio(qapp, tmp_path, monkeypatch):
    proy, ruta = _proyecto(tmp_path)
    monkeypatch.setattr(ui, "listar_proyectos", lambda: [ruta])
    app = ui.AplicacionFundar()
    app.mostrar_inicio()
    app.inicio.abrir_ruta(ruta)
    assert app.inicio is None and isinstance(app.ventana, ui.VentanaProyecto)
    app.ventana._volver()
    assert app.ventana is None and app.inicio is not None


def test_dialogo_de_tipo_devuelve_el_elegido(qapp):
    dlg = ui.DialogoTipoFundacion()
    dlg._radios[TipoFundacion.BASE_COMBINADA].setChecked(True)
    dlg._aceptar()
    assert dlg.resultado is TipoFundacion.BASE_COMBINADA


def test_dialogo_de_proyecto_exige_nombre(qapp, sin_dialogos):
    dlg = ui.DialogoProyecto(None, "Nuevo", pedir_nombre=True)
    dlg._aceptar()
    assert dlg.resultado is None and any("nombre" in a for a in sin_dialogos)
    dlg.edits["nombre"].setText(" Mi obra ")
    dlg._aceptar()
    assert dlg.resultado["nombre"] == "Mi obra"


def test_nombre_de_archivo_saneado():
    assert ui.sanear_nombre_archivo("Obra: Nº1/2") == "Obra__Nº1_2"
    assert ui.sanear_nombre_archivo("  ") == "proyecto"
