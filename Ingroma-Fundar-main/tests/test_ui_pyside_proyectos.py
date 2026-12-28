"""Tests de la gestión de proyectos de la interfaz PySide6 (offscreen)."""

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

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from fundar import controlador as ctrl
from fundar.core.proyecto import Fundacion, Proyecto, TipoFundacion, cargar, guardar
from fundar.ui_pyside import ventana_proyecto as vp
from fundar.ui_pyside.pages.grilla_page import (
    GrillaPage, fmt_separaciones, parsear_separaciones,
)
from fundar.ui_pyside.ventana_proyecto import VentanaProyecto


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def sin_dialogos(monkeypatch):
    """Los cuadros modales bloquearían el test: se responden solos."""
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def ventana(qapp, sin_dialogos, tmp_path):
    ruta = str(tmp_path / "p.json")
    proy = Proyecto(nombre="Obra X", cliente="C")
    guardar(proy, ruta)
    w = VentanaProyecto(proy, ruta)
    w._cerrado = True          # que closeEvent no pregunte al destruirse
    yield w
    w.close()


def test_separaciones():
    assert parsear_separaciones("4, 5; 4 x -1 0") == [4.0, 5.0, 4.0]
    assert fmt_separaciones([4.0, 5.5]) == "4, 5.5"


def test_arranca_con_una_fundacion_precargada(ventana):
    assert len(ventana.proyecto.fundaciones) == 1
    assert ventana._lista.count() == 1
    assert ventana.panel is not None


def test_agregar_combinada_y_duplicar_renombrar_eliminar(ventana, monkeypatch):
    class Dlg:
        Accepted = 1
        resultado = TipoFundacion.BASE_COMBINADA
        def __init__(self, *a): pass
        def exec(self): return 1
    monkeypatch.setattr(vp, "DialogoTipoFundacion", Dlg)
    ventana._agregar()
    assert [f.tipo for f in ventana.proyecto.fundaciones] == [
        TipoFundacion.ZAPATA_AISLADA, TipoFundacion.BASE_COMBINADA]
    assert type(ventana.panel).__name__ == "CombinadaPage"

    ventana._duplicar()
    assert len(ventana.proyecto.fundaciones) == 3
    assert ventana.proyecto.fundaciones[2].nombre.endswith("(copia)")

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Pilar 1", True)))
    ventana.proyecto.grilla.sep_x, ventana.proyecto.grilla.sep_y = [4.0], [4.0]
    viejo = ventana.proyecto.fundaciones[ventana._idx_actual].nombre
    ventana.proyecto.grilla.asignar(0, 0, viejo)
    ventana._renombrar()
    assert ventana.proyecto.grilla.asignada(0, 0) == "Pilar 1"
    assert ventana.panel._nombre_fundacion == "Pilar 1"

    ventana._eliminar()
    assert len(ventana.proyecto.fundaciones) == 2
    assert ventana.proyecto.grilla.asignada(0, 0) is None


def test_cambiar_de_fundacion_conserva_datos(ventana):
    ventana.proyecto.fundaciones[0].campos  # primera
    ventana._duplicar()
    ventana._seleccionar(0)
    ventana.panel.estado.set_campo("L", "3.3")
    ventana._seleccionar(1)
    assert ventana.proyecto.fundaciones[0].campos["L"] == "3.3"
    ventana._seleccionar(0)
    assert ventana.panel.estado.campos["L"] == "3.3"


def test_guardar_y_reabrir(ventana):
    ventana._seleccionar(0)
    ventana.panel.estado.set_campo("L", "3.7")
    ventana._guardar()
    assert cargar(ventana.ruta).fundaciones[0].campos["L"] == "3.7"


def test_plano_y_asignacion(ventana):
    ventana._duplicar()
    ventana._mostrar_grilla()
    g = ventana._panel_grilla
    assert isinstance(g, GrillaPage)
    g._edit_x.setText("4, 5")
    g._edit_y.setText("3")
    g._actualizar_ejes()
    assert ventana.proyecto.grilla.sep_x == [4.0, 5.0]
    g._asignar(0, 0, ventana.proyecto.fundaciones[0].nombre)
    assert "×1" in g._lbl_conteo.text()
    # Vuelve a una fundación desde el plano.
    ventana._on_seleccion(1)
    assert ventana._idx_actual == 1


def test_zoom_no_rompe(ventana):
    ventana._mostrar_grilla()
    g = ventana._panel_grilla
    g._zoom(0.8)
    assert g._vista is not None
    g._ajustar_vista()
    assert g._vista is None


def test_exportar_pdf_del_proyecto(ventana, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    destino = str(tmp_path / "memoria.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (destino, "")))
    ventana._exportar_proyecto("pdf")
    assert os.path.getsize(destino) > 1000


def test_el_informe_del_proyecto_calcula_todos_los_tipos(ventana):
    ventana.proyecto.fundaciones.append(Fundacion(
        nombre="BC", tipo=TipoFundacion.BASE_COMBINADA, campos=ctrl.campos_por_defecto_combinada(2),
        hipotesis=ctrl.hipotesis_por_defecto_combinada(2)))
    ventana.proyecto.fundaciones.append(Fundacion(nombre="M", tipo=TipoFundacion.MURO_CONTENCION))
    resultados, errores = ventana._recolectar_resultados_proyecto()
    assert "BC" in resultados and "columnas" in resultados["BC"].entrada
    assert errores == ["M: Muro de contención todavía no tiene motor de cálculo"]


def test_pantalla_inicio_abre_proyecto_y_vuelve(qapp, sin_dialogos, tmp_path, monkeypatch):
    from fundar.ui_pyside.inicio import PantallaInicio
    ruta = str(tmp_path / "q.json")
    guardar(Proyecto(nombre="Q"), ruta)
    inicio = PantallaInicio()
    inicio.abrir_ruta(ruta)
    w = inicio.ventana_proyecto
    assert w is not None and w.proyecto.nombre == "Q"
    assert inicio.isHidden()
    w._volver()
    assert not inicio.isHidden()
    inicio.close()


def test_abierta_desde_una_obra_propone_su_carpeta_y_sus_datos(qapp, sin_dialogos, tmp_path, monkeypatch):
    from ingro_brand import obras

    from fundar.core.proyecto import carpeta_por_defecto
    from fundar.ui_pyside import inicio as ini
    monkeypatch.setenv(obras.VAR_RAIZ, str(tmp_path))
    obra = obras.crear({"Obra": "Nave Pérez", "Comitente": "Pérez SA", "Profesional": "Ing. X"})
    for clave, valor in obras.entorno_para(obra, "Ingroma Fundar").items():
        monkeypatch.setenv(clave, valor)
    assert carpeta_por_defecto() == str(obra.carpeta / "Ingroma Fundar")

    vistos = {}

    class Dialogo:
        Accepted = 1
        def __init__(self, parent, titulo, valores=None, pedir_nombre=True):
            vistos["valores"] = valores
            self.resultado = None
        def exec(self):
            return 0
    monkeypatch.setattr(ini, "DialogoProyecto", Dialogo)
    inicio = ini.PantallaInicio()
    inicio._nuevo()
    inicio.close()
    assert vistos["valores"] == {"nombre": "Nave Pérez", "obra": "Nave Pérez", "cliente": "Pérez SA",
                                 "ingeniero": "Ing. X"}


# ---------------------------------------------------------------- volver y cerrar sin perder datos
@pytest.fixture
def inicio_con_proyecto(qapp, sin_dialogos, tmp_path):
    from fundar.ui_pyside.inicio import PantallaInicio
    ruta = str(tmp_path / "obra.json")
    guardar(Proyecto(nombre="Obra Z"), ruta)
    inicio = PantallaInicio()
    inicio.abrir_ruta(ruta)
    yield inicio, inicio.ventana_proyecto, ruta
    inicio.close()


def _responder(monkeypatch, *respuestas):
    from ingro_brand import cierre
    cola = [cierre.Respuesta(r) for r in respuestas]
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *a: cola.pop(0) if cola else pytest.fail("no preguntes"))
    return cola


def test_sin_cambios_se_vuelve_y_se_cierra_sin_preguntar(inicio_con_proyecto, monkeypatch):
    inicio, w, _ruta = inicio_con_proyecto
    _responder(monkeypatch)
    w._mostrar_grilla()
    w._on_seleccion(0)
    assert not w.hay_cambios()
    w._volver()
    assert inicio.isVisible() and not w.isVisible()


def test_recorrer_un_proyecto_viejo_con_campos_faltantes_no_es_un_cambio(qapp, sin_dialogos, tmp_path, monkeypatch):
    from fundar import controlador as ctrl
    from fundar.core.proyecto import Fundacion
    campos = ctrl.campos_por_defecto()
    campos.pop(next(iter(campos)))                      # como un archivo de una versión anterior
    proy = Proyecto(nombre="Vieja", fundaciones=[
        Fundacion(nombre="F1", campos=dict(campos), hipotesis=ctrl.hipotesis_por_defecto()),
        Fundacion(nombre="F2", tipo=TipoFundacion.BASE_COMBINADA, campos=ctrl.campos_por_defecto_combinada(),
                  hipotesis=ctrl.hipotesis_por_defecto_combinada())])
    ruta = str(tmp_path / "vieja.json")
    guardar(proy, ruta)
    _responder(monkeypatch)
    w = VentanaProyecto(cargar(ruta), ruta)
    w._seleccionar(1)
    w._seleccionar(0)
    assert not w.hay_cambios()
    w.panel.estado.set_campo("L", "9.9")
    assert w.hay_cambios()
    w._cerrado = True
    w.close()


def test_volver_con_cambios_cancelar_guardar_y_error(inicio_con_proyecto, monkeypatch):
    inicio, w, ruta = inicio_con_proyecto
    w.panel.estado.set_campo("L", "4.4")
    _responder(monkeypatch, "cancelar", "guardar", "guardar")
    w._volver()
    assert w.isVisible() and not inicio.isVisible()      # cancelar: sigue en el proyecto
    monkeypatch.setattr(vp, "guardar", lambda *a: (_ for _ in ()).throw(OSError("disco lleno")))
    w._volver()
    assert w.isVisible() and w.hay_cambios()             # no se pudo guardar: no se cierra ni se pierde nada
    monkeypatch.setattr(vp, "guardar", guardar)
    w._volver()
    assert inicio.isVisible() and cargar(ruta).fundaciones[0].campos["L"] == "4.4"


def test_cerrar_con_la_x_pregunta(inicio_con_proyecto, monkeypatch):
    _inicio, w, ruta = inicio_con_proyecto
    w.panel.estado.set_campo("L", "4.6")
    _responder(monkeypatch, "cancelar", "no_guardar")
    assert w.close() is False
    assert w.close() is True
    assert not cargar(ruta).fundaciones                  # «No guardar»: el archivo quedó como estaba


def test_no_abre_un_archivo_que_no_es_de_fundar(tmp_path):
    ajeno = tmp_path / "hydra.json"
    ajeno.write_text('{"tipo": "ingro-datos", "herramienta": "Ingrohydra", "paginas": {}}', encoding="utf-8")
    roto = tmp_path / "roto.json"
    roto.write_text("{", encoding="utf-8")
    for archivo in (ajeno, roto):
        with pytest.raises(ValueError):
            cargar(str(archivo))


def test_guardar_es_atomico(tmp_path, monkeypatch):
    import json
    ruta = str(tmp_path / "p.json")
    guardar(Proyecto(nombre="Buena"), ruta)
    monkeypatch.setattr(json, "dump", lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno")))
    with pytest.raises(OSError):
        guardar(Proyecto(nombre="Mala"), ruta)
    monkeypatch.undo()
    assert cargar(ruta).nombre == "Buena" and [p.name for p in tmp_path.iterdir()] == ["p.json"]
