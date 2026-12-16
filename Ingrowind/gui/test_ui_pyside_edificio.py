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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel, QMessageBox

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from ui.main_window import MainWindow
from ui.widgets import formulario as fm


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


def test_planta_y_gablete_en_pantalla(pagina):
    """La planta y el gablete de la hoja «Geometría de la nave» del PDF también se ven en pantalla."""
    assert len(pagina.geometria.figura.axes) == 2
    pagina.poner("altura", "abc")
    pagina.actualizar_vistas()
    assert len(pagina.geometria.figura.axes) == 1  # solo el aviso


def test_calcular_llena_el_reporte(pagina):
    pagina.calcular()
    texto = pagina.reporte.toPlainText()
    assert "MEMORIA DE CÁLCULO" in texto.upper() or len(texto) > 500
    assert pagina.tabs.currentWidget() is pagina.reporte


def test_dato_invalido_no_rompe_las_vistas(pagina):
    pagina.poner("altura", "abc")
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is None
    with pytest.raises(ErrorEntrada):
        pagina.armar_args()


def test_dato_invalido_muestra_el_motivo_y_se_limpia(pagina):
    # Antes el error de validación se tragaba y la pantalla quedaba en «—» sin explicación.
    assert not pagina.aviso_calculo.isVisibleTo(pagina)
    pagina.poner("kzt", "9")
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is None
    assert pagina.aviso_calculo.isVisibleTo(pagina) and "Kzt" in pagina.aviso_calculo.text()
    pagina.poner("kzt", "1")
    pagina.actualizar_vistas()
    assert not pagina.aviso_calculo.isVisibleTo(pagina) and pagina.aviso_calculo.text() == ""


def test_error_inesperado_muestra_aviso(pagina, monkeypatch):
    from ui.pages import edificio_sprfv_page as mod
    monkeypatch.setattr(mod, "calcular_resultados", lambda a: (_ for _ in ()).throw(RuntimeError("boom")))
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is None
    assert "inesperado" in pagina.aviso_calculo.text().lower()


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
    ciudad = fm.ciudades_disponibles()[0]
    pagina.poner("ciudad", ciudad)
    esperado = fm.v_por_ciudad(ciudad, fm.CategoriaRiesgo.II)
    assert float(pagina.valor("v")) == pytest.approx(esperado, abs=0.05)


def test_exportar_pdf(pagina, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog

    from reportes.documento_pdf import DatosProyecto
    from ui.pages import edificio_sprfv_page
    destino = str(tmp_path / "m.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    monkeypatch.setattr(edificio_sprfv_page, "pedir_datos_proyecto", lambda *_: DatosProyecto(obra="Obra X"))
    pagina.exportar_pdf()
    assert os.path.getsize(destino) > 1000
    texto = "".join(p.get_text() for p in pytest.importorskip("pymupdf").open(destino))
    assert "Obra X" in texto and "Índice" in texto and "Alcance y limitaciones" in texto
    doc = pytest.importorskip("pymupdf").open(destino)
    assert sum(len(p.get_images()) for p in doc) >= 6 + len(doc)  # 6 figuras (+ el logo de cada hoja)


def test_exportar_pdf_con_la_edicion_2005(pagina, monkeypatch, tmp_path):
    """Con la 2005 también hay PDF (antes solo texto): mismo motor, solo la memoria de texto."""
    from PySide6.QtWidgets import QFileDialog

    from reportes.documento_pdf import DatosProyecto
    from ui.pages import edificio_sprfv_page
    destino = str(tmp_path / "m2005.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    monkeypatch.setattr(edificio_sprfv_page, "pedir_datos_proyecto", lambda *_: DatosProyecto(obra="Obra 05"))
    pagina.poner("norma", "CIRSOC 102-2005")
    pagina.exportar_pdf()
    assert os.path.getsize(destino) > 1000


def test_exportar_pdf_cancelado_en_datos_de_obra_no_guarda(pagina, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog

    from ui.pages import edificio_sprfv_page
    llamado = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: llamado.append(1) or ("", "")))
    monkeypatch.setattr(edificio_sprfv_page, "pedir_datos_proyecto", lambda *_: None)
    pagina.exportar_pdf()
    assert not llamado


def test_dialogo_datos_de_obra_recuerda_lo_ultimo(qapp, monkeypatch, tmp_path):
    from PySide6.QtCore import QSettings

    from ui.widgets import datos_proyecto as dp
    monkeypatch.setattr(dp, "_ajustes", lambda: QSettings(str(tmp_path / "a.ini"), QSettings.IniFormat))
    dialogo = dp.DialogoDatosProyecto()
    dialogo.campos["obra"].setText("Galpón Norte")
    dialogo.campos["revision"].setText("")
    assert dialogo.datos().revision == "0"
    dialogo.accept()
    assert dp.ultimos_datos().obra == "Galpón Norte"
    otro = dp.DialogoDatosProyecto()
    assert otro.campos["obra"].text() == "Galpón Norte"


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


# ------------------------------------------------------------------ pestaña C&R
@pytest.fixture
def cr(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.edificio_cr
    ventana.close()


def test_cr_arranca_con_resultados(cr):
    assert cr._ultimo_resultado is not None
    assert cr.tabla.rowCount() == 5                      # 2 de pared + 3 de cubierta
    assert cr.tabla_areas.rowCount() == 5 * 7
    assert "MEMORIA" in cr.reporte.toPlainText()


def test_cr_h_mayor_20_pasa_a_la_parte_2_y_muestra_sus_datos(cr):
    cr.poner("altura", "40")
    cr.poner("theta", "3")
    cr.actualizar()
    assert cr._ultimo_resultado is not None and cr._ultimo_resultado.parte == 2
    assert not cr.g_parte2.isHidden() and cr.g_elevado.isHidden()
    assert "Parte 2" in cr.resumen.text() and "qz(pared a barlovento)" in cr.resumen.text()
    assert "Ec. 5.4-1" in cr.reporte.toPlainText()
    cr.poner("altura", "8")
    cr.actualizar()
    assert cr.g_parte2.isHidden() and not cr.g_elevado.isHidden()


def test_cr_zona_1_prima_y_baja_pendiente(cr):
    cr.poner("theta", "3")
    cr._campos["zona_1_prima"].setChecked(True)
    cr.actualizar()
    assert cr.tabla.rowCount() == 6


def test_cr_piso_minimo_marcado(cr):
    cr.poner("area", "100")
    cr.actualizar()
    celdas = [cr.tabla.item(r, 5) for r in range(cr.tabla.rowCount())]
    assert any("800" in (c.toolTip() or "") for c in celdas)


def test_cr_exportar_texto(cr, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    destino = str(tmp_path / "r.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    cr.exportar_texto()
    assert "Ec. 5.3-1" in open(destino, encoding="utf-8").read()


def test_cr_resumen_no_pierde_texto_con_menor_que(cr):
    # «7°<θ≤20°» se leía como una etiqueta HTML y cortaba el resumen
    assert "&lt;" in cr.resumen.text() and "20°" in cr.resumen.text()


def test_titulo_de_pestana_cr_muestra_el_ampersand(qapp):
    ventana = MainWindow()
    assert ventana.tabs.tabText(1).replace("&&", "&") == "Edificio — C&R"
    ventana.close()


# ------------------------------------------------------------------ pestaña Cartel
@pytest.fixture
def cartel(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.cartel
    ventana.close()


def test_cartel_arranca_con_resultado_y_esquema(cartel):
    assert cartel._ultimo is not None and "kN" in cartel.resumen.text()
    assert len(cartel.esquema.figura.axes) == 2
    assert "Ec. 4.4-1" in cartel.reporte.toPlainText()


def test_cartel_caso_c_aparece_con_b_s_mayor_2(cartel):
    cartel.poner("ancho", "4")
    cartel.actualizar()
    assert "Caso C obligatorio" not in cartel.resumen.text()
    cartel.poner("ancho", "12")
    cartel.actualizar()
    assert "Caso C obligatorio" in cartel.resumen.text()


def test_cartel_s_mayor_que_h_avisa(cartel):
    cartel.poner("alto", "10")
    cartel.actualizar()
    assert cartel._ultimo is None and "s/h" in cartel.resumen.text()


def test_cartel_opcionales_vacios_y_con_valor(cartel):
    cartel.poner("solidez", "0.8")
    cartel.actualizar()
    assert cartel._ultimo.factor_porosidad < 1.0
    cartel.poner("solidez", "x")
    cartel.actualizar()
    assert cartel._ultimo is None


# ------------------------------------------------------------------ pestaña Cubierta aislada
@pytest.fixture
def ca(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.cubierta_aislada
    ventana.close()


def test_ca_arranca_con_las_tres_tablas(ca):
    assert ca._ultimo is not None
    assert ca.tabla_normal.rowCount() == 4              # vertiente única: γ 0° y 180°, casos A y B
    assert ca.tabla_paralelo.rowCount() == 6            # 3 franjas × casos A y B
    assert ca.tabla_cr.rowCount() == 3 + 9
    assert "tu área" in ca.tabla_cr.item(0, 0).text()


def test_ca_cambiar_forma_cambia_las_filas(ca):
    ca.poner("forma", "Dos aguas (diedro positivo)")
    ca.actualizar()
    assert ca.tabla_normal.rowCount() == 2


def test_ca_h_sobre_l_fuera_de_rango_avisa(ca):
    ca.poner("altura", "1")
    ca.actualizar()
    assert ca._ultimo is None and "h/L" in ca.resumen.text() and ca.tabla_normal.rowCount() == 0


def test_ca_bloqueo_y_exportar(ca, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    ca._campos["bloqueo"].setChecked(True)
    ca.actualizar()
    assert "Con bloqueo" in ca.reporte.toPlainText()
    destino = str(tmp_path / "ca.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    ca.exportar_texto()
    assert "Ec. 5.5-1" in open(destino, encoding="utf-8").read()


def test_ningun_texto_de_pestana_o_etiqueta_pierde_un_ampersand(qapp):
    """Un «&» suelto en un QLabel/QTabWidget/QCheckBox se lee como atajo de teclado y se come: «C&R» -> «CR»."""
    import re
    from PySide6.QtWidgets import QAbstractButton, QTabWidget
    ventana = MainWindow()
    sueltos = []
    for tw in ventana.findChildren(QTabWidget) + [ventana.tabs]:
        for i in range(tw.count()):
            sueltos += re.findall(r"(?<!&)&(?!&|\w+;)\w", tw.tabText(i))
    for w in ventana.findChildren(QAbstractButton):
        sueltos += re.findall(r"(?<!&)&(?!&|\w+;)\w", w.text())
    for w in ventana.findChildren(QLabel):
        if w.textFormat() != Qt.RichText and w.buddy() is None:
            sueltos += re.findall(r"(?<!&)&(?!&|\w+;)\w", w.text())
    ventana.close()
    assert not sueltos, sueltos


# ------------------------------------------------------------------ pestaña Silos y tanques
@pytest.fixture
def silos(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.silos
    ventana.close()


def test_silos_arranca_con_tablas_y_empuje(silos):
    assert silos._ultimo is not None and "Fe" in silos.resumen.text()
    assert silos.tablas["SPRFV"].rowCount() == 3                 # pared + techo zonas 1 y 2
    assert silos.tablas["C&R paredes"].rowCount() == 13          # α = 0° a 180° cada 15°
    assert silos.tablas["C&R fondo"].rowCount() == 0


def test_silos_agrupado_cambia_las_filas_y_avisa_en_intermedio(silos):
    silos.poner("s_d", "1.0")
    silos.actualizar()
    assert all("agrupada" in silos.tablas["C&R paredes"].item(r, 0).text()
               for r in range(silos.tablas["C&R paredes"].rowCount()))
    silos.poner("s_d", "1.6")
    silos.actualizar()
    assert "interpola" in silos.resumen.text()


def test_silos_fondo_separado_llena_la_tabla(silos):
    silos.poner("separacion_fondo", "1")
    silos.actualizar()
    assert silos.tablas["C&R fondo"].rowCount() == 4


def test_silos_fuera_de_rango_avisa(silos):
    silos.poner("altura", "100")
    silos.actualizar()
    assert silos._ultimo is None
    assert "40" in silos.resumen.text()                          # «h ≤ 40 m»
    assert silos.tablas["SPRFV"].rowCount() == 0


def test_silos_exportar(silos, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    destino = str(tmp_path / "s.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    silos.exportar_texto()
    assert "Ec. 5.10-7" in open(destino, encoding="utf-8").read()


# ------------------------------------------------------------------ pestaña Paneles solares
@pytest.fixture
def paneles(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.paneles
    ventana.close()


def test_paneles_arranca_sobre_techo_con_tres_zonas(paneles):
    assert paneles._ultimo is not None and paneles.tabla_techo.rowCount() == 3
    assert not paneles.g_inclinado.isHidden() and paneles.g_terreno.isHidden()
    assert paneles.tabla_terreno.isHidden()


def test_paneles_cambiar_de_instalacion_cambia_grupos_y_tablas(paneles):
    paneles.poner("modo", "Sobre el terreno, inclinación fija (Art. 4.5.5)")
    paneles.actualizar()
    assert not paneles.g_terreno.isHidden() and paneles.g_techo.isHidden() and paneles.g_inclinado.isHidden()
    assert paneles.tabla_terreno.rowCount() == 2 and paneles.tabla_techo.rowCount() == 0
    assert "ESTÁTICO" in paneles.nota.text()
    paneles.poner("modo", "Paralelo al techo (Art. 4.5.4)")
    paneles.poner("omega", "1")
    paneles.poner("h2", "0.15")
    paneles.actualizar()
    assert not paneles.g_paralelo.isHidden() and paneles.tabla_techo.rowCount() == 3


def test_paneles_terreno_fuera_de_condiciones_avisa(paneles):
    paneles.poner("modo", "Sobre el terreno, inclinación fija (Art. 4.5.5)")
    paneles.poner("numero_filas", "2")
    paneles.actualizar()
    assert paneles._ultimo is None and "3 filas" in paneles.resumen.text()


def test_paneles_dato_invalido_y_exportar(paneles, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    paneles.poner("d0", "x")
    paneles.actualizar()
    assert paneles._ultimo is None
    paneles.poner("d0", "6")
    paneles.actualizar()
    destino = str(tmp_path / "p.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    paneles.exportar_texto()
    assert "Ec. 4.5-5" in open(destino, encoding="utf-8").read()


# ------------------------------------------------------------------ pestaña Otras estructuras
@pytest.fixture
def otras(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.otras
    ventana.close()


def test_otras_arranca_con_equipo_y_su_control_minimo(otras):
    assert otras._ultimo is not None and otras.tabla.rowCount() == 5
    assert not otras.g_equipo.isHidden() and otras.g_parapeto.isHidden() and otras.g_cubierta.isHidden()
    assert "0,8" in otras.tabla.item(4, 0).text()


@pytest.mark.parametrize("elemento,filas", [
    ("Parapeto (Arts. 2.4.5 y 5.6)", 2 + 8),
    ("Voladizo de cubierta (Arts. 2.4.4 y 5.7)", 2),
    ("Alero adosado a pared (Art. 5.9)", 6),
])
def test_otras_cada_elemento_muestra_sus_grupos_y_filas(otras, elemento, filas):
    otras.poner("modo", elemento)
    otras.actualizar()
    assert otras._ultimo is not None and otras.tabla.rowCount() == filas
    assert otras.g_equipo.isHidden()
    assert otras.g_parapeto.isHidden() == (not elemento.startswith("Parapeto"))
    assert otras.g_alero.isHidden() == (not elemento.startswith("Alero"))


def test_otras_h_mayor_20_en_parapeto_avisa(otras):
    otras.poner("modo", "Parapeto (Arts. 2.4.5 y 5.6)")
    otras.poner("altura", "30")
    otras.actualizar()
    assert otras._ultimo is None and "Parte 2" in otras.resumen.text()


def test_otras_viento_bajo_activa_el_aviso_de_carga_minima(otras):
    otras.poner("v", "15")
    otras.actualizar()
    assert "Art. 4.8" in otras.nota.text()


def test_otras_exportar(otras, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    destino = str(tmp_path / "o.txt")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    otras.exportar_texto()
    assert "Ec. 4.5-2" in open(destino, encoding="utf-8").read()


# ------------------------------------------------------------------ C&R: formas de cubierta restantes
@pytest.mark.parametrize("forma,filas", [
    ("Escalonada (Fig. 5.3-3)", 5), ("A dos aguas múltiple (Fig. 5.3-4)", 5), ("De vertiente única (Fig. 5.3-5)", 5),
    ("En diente de sierra (Fig. 5.3-6)", 5), ("Abovedada (Fig. 5.3-8)", 4),
])
def test_cr_cada_forma_calcula_y_muestra_su_figura(cr, forma, filas):
    cr.poner("theta", "3" if forma.startswith("Escalonada") else "15")
    cr.poner("forma", forma)
    cr.actualizar()
    assert cr._ultimo_resultado is not None, cr.resumen.text()
    assert cr.tabla.rowCount() == filas
    assert forma.split("(")[1].rstrip(")") in cr.resumen.text() or "Fig." in cr.resumen.text()


def test_cr_cupula_pide_la_altura_del_domo(cr):
    cr.poner("forma", "Cúpula (Fig. 5.3-7)")
    cr.poner("theta", "45")
    cr.actualizar()
    assert cr._ultimo_resultado is None and "hD+f" in cr.resumen.text()
    assert not cr.g_forma.isHidden() and cr._campos["z_domo"].isEnabled()
    cr.poner("z_domo", "14")
    cr.actualizar()
    assert cr._ultimo_resultado is not None and "q(hD+f)" in cr.resumen.text()
    assert cr.tabla_areas.rowCount() == 0


def test_cr_edificio_elevado_agrega_la_superficie_inferior(cr):
    cr.poner("theta", "3")
    cr._campos["elevado"].setChecked(True)
    cr.actualizar()
    assert cr._ultimo_resultado is not None and len(cr._ultimo_resultado.inferior) == 5
    assert cr.tabla.rowCount() == 5 + 5 and "aB" in cr.resumen.text()
    cr.poner("hb", "0.3")
    cr.actualizar()
    assert cr._ultimo_resultado is None and "hB" in cr.resumen.text() and "no aplica" in cr.resumen.text()


def test_cr_sierra_habilita_solo_los_campos_de_su_forma(cr):
    cr.poner("forma", "En diente de sierra (Fig. 5.3-6)")
    cr.actualizar()
    assert cr._campos["modulo_sierra"].isEnabled() and not cr._campos["r_flecha"].isEnabled()
    cr.poner("forma", "Abovedada (Fig. 5.3-8)")
    cr.actualizar()
    assert cr._campos["r_flecha"].isEnabled() and not cr._campos["modulo_sierra"].isEnabled()


# ------------------------------------------------------------------ retiro de la Tkinter
def test_configurar_log_escribe_en_el_archivo_y_registra_excepciones(tmp_path, monkeypatch):
    import logging
    import sys as _sys
    from ui import app as ui_app
    log = tmp_path / "sub" / "errores.log"
    raiz = logging.getLogger()
    antes_handlers, antes_hook, antes_nivel = list(raiz.handlers), _sys.excepthook, raiz.level
    try:
        assert ui_app.configurar_log(log) is True
        logging.getLogger("prueba").warning("algo raro")
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            _sys.excepthook(*_sys.exc_info())
        for h in raiz.handlers:
            h.flush()
        texto = log.read_text(encoding="utf-8")
        assert "algo raro" in texto and "Excepción no capturada" in texto and "boom" in texto
    finally:
        for h in list(raiz.handlers):
            if h not in antes_handlers:
                raiz.removeHandler(h)
                h.close()
        _sys.excepthook = antes_hook
        raiz.setLevel(antes_nivel)


def test_configurar_log_sin_permisos_no_rompe(tmp_path):
    from ui import app as ui_app
    archivo = tmp_path / "es_un_archivo"
    archivo.write_text("x")
    assert ui_app.configurar_log(archivo / "errores.log") is False      # el «directorio» es un archivo


def test_main_py_lanza_la_interfaz_pyside():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ingrowind_main", Path(__file__).resolve().parent.parent / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from ui.app import main
    assert mod.main is main


def test_ingrowind_no_necesita_tkinter():
    """Importar y construir toda la interfaz con tkinter bloqueado: sin dependencias de la ventana vieja."""
    import subprocess
    codigo = (
        "import sys; sys.modules['tkinter'] = None; sys.modules['matplotlib.backends.backend_tkagg'] = None\n"
        "sys.path.insert(0, '../shared')\n"
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication([])\n"
        "from ui.main_window import MainWindow\n"
        "w = MainWindow(); print('ok', w.tabs.count())\n"
    )
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=120,
                       cwd=Path(__file__).resolve().parent.parent,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "MPLBACKEND": "Agg"})
    assert r.returncode == 0 and "ok 8" in r.stdout, r.stderr[-800:]


def test_cerramiento_solo_en_las_pestanas_que_lo_usan(qapp):
    ventana = MainWindow()
    for pagina in (ventana.cartel, ventana.cubierta_aislada, ventana.silos, ventana.paneles):
        assert "clasificacion" not in pagina._campos
        pagina.restablecer(avisar=False)            # los defectos no deben tocar el combo ausente
    for pagina in (ventana.edificio, ventana.edificio_cr, ventana.otras):
        assert "clasificacion" in pagina._campos
    ventana.close()


def test_clasificar_por_aberturas_pone_el_combo(pagina):
    # Portón de 30 m² en un hastial, el resto cerrado: parcialmente cerrado (Art. 1.10).
    pagina.poner("ab_hastial1", "30")
    assert pagina.clasificar_por_aberturas() == "parcialmente_cerrado"
    assert pagina.valor("clasificacion") == "parcialmente_cerrado"
    assert pagina._campos["altura_abertura"].isEnabled()
    assert "Hastial 1" in pagina.resultado_aberturas.text()
    # Sin aberturas vuelve a cerrado.
    pagina.poner("ab_hastial1", "")
    assert pagina.clasificar_por_aberturas() == "cerrado"
    # Abertura mayor que la pared: avisa, no cambia el combo.
    pagina.poner("ab_hastial1", "9999")
    assert pagina.clasificar_por_aberturas() is None
    assert pagina.valor("clasificacion") == "cerrado"


def test_metodo_de_rafaga_flexible(pagina):
    from gui.ejecutar_edificio_sprfv import METODOS_G
    assert not pagina._campos["n1"].isEnabled()
    pagina.poner("metodo_g", METODOS_G["flexible"])
    assert pagina._campos["n1"].isEnabled()
    pagina.poner("n1", "0.5")
    pagina.poner("beta", "2")
    args = pagina.armar_args()
    assert (args.metodo_g, args.n1, args.beta) == ("flexible", 0.5, pytest.approx(0.02))
    pagina.calcular()
    assert "Ec. 1.9-10" in pagina.reporte.toPlainText()
    # Estimar n1: el campo n1 se deshabilita y el runner usa el sistema.
    pagina.poner("origen_n1", "Estimar: pórtico de acero (Ec. 1.9-2)")
    assert not pagina._campos["n1"].isEnabled()
    assert pagina.armar_args().sistema_n1 == "portico_acero"
    pagina.restablecer(avisar=False)
    assert pagina.armar_args().metodo_g == "fijo_085"


def test_modelo_3d(pagina):
    # El visor 3D muestra las presiones con flechas y la barra del caso de carga; la geometría lleva cotas.
    assert pagina.visor.escena.caras and pagina.visor.escena.flechas
    assert pagina.visor.escena.leyenda is not None
    pagina.tabs.setCurrentWidget(pagina.tab_modelo)
    assert not pagina.barra_caso.isHidden()
    pagina.modo_3d.elegir("Geometría")
    assert pagina.visor.escena.cotas and not pagina.visor.escena.flechas
    assert not pagina.combo_direccion.isEnabled()
    pagina.modo_3d.elegir("Presiones")
    assert pagina.combo_direccion.isEnabled()
    pagina.tabs.setCurrentWidget(pagina.reporte)
    assert pagina.barra_caso.isHidden()
    # Tarjetas de resultados al día con el formulario.
    assert "kN/m²" in pagina.tarjetas["qh"].valor.text()
    # Con datos inválidos deja el aviso en vez de romper.
    pagina.poner("altura", "abc")
    pagina.actualizar_vistas()
    assert not pagina.visor.escena.caras and pagina.visor.escena.aviso
    assert pagina.tarjetas["qh"].valor.text() == "—"
    assert not pagina.visor.imagen(400, 300).isNull()


def test_clasificacion_muestra_etiquetas_legibles(pagina):
    combo = pagina._campos["clasificacion"]
    assert combo.currentText() == "Cerrado" and pagina.valor("clasificacion") == "cerrado"
    pagina.poner("clasificacion", "parcialmente_abierto")      # por clave (archivos viejos) ...
    assert combo.currentText() == "Parcialmente abierto"
    pagina.poner("clasificacion", "Abierto")                   # ... o por etiqueta
    assert pagina.valor("clasificacion") == "abierto"


# ------------------------------------------------------------------ diseño común de las tipologías
PAGINAS_TIPOLOGIA = ("cartel", "cubierta_aislada", "silos", "edificio_cr", "otras", "paneles")


@pytest.mark.parametrize("nombre", PAGINAS_TIPOLOGIA)
def test_tipologias_tienen_modelo_3d_tarjetas_y_pdf(qapp, monkeypatch, tmp_path, nombre):
    """Todas las pestañas usan el diseño de SPRFV: secciones, tarjetas, pestaña «Modelo 3D» primero, memoria al
    final, y exportan la memoria a PDF con las vistas 3D."""
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    pagina = getattr(ventana, nombre)
    assert pagina.tabs.tabText(0) == "Modelo 3D" and pagina.tabs.widget(0) is pagina.vista
    assert pagina.tabs.tabText(pagina.tabs.count() - 1) == "Memoria de cálculo"
    assert pagina._secciones and all(s.form.rowCount() for s in pagina._secciones)
    # Numeración corrida solo de las secciones visibles.
    visibles = [s.insignia.text() for s in pagina._secciones if not s.isHidden()]
    assert visibles == [str(i) for i in range(1, len(visibles) + 1)]
    # Tarjetas y modelo 3D al día con el cálculo inicial.
    assert pagina.resultado_actual() is not None
    assert all(t.valor.text() != "—" for t in list(pagina.tarjetas.values())[:2])
    escena = pagina.vista.visor.escena
    assert escena.caras and escena.flechas and not escena.aviso       # (el equipo solo lleva fuerzas, sin leyenda)
    casos = pagina.vista.casos()
    assert casos and pagina.vista.combo.isHidden() == (len(casos) == 1)
    for caso in casos:
        assert pagina.vista.escena(caso).caras
    # PDF: portada + una página por caso + memoria.
    ruta = tmp_path / "memoria.pdf"
    pagina.generar_pdf(str(ruta))
    assert ruta.read_bytes()[:4] == b"%PDF" and ruta.stat().st_size > 20_000
    datos = dict(pagina.datos_formulario())
    assert "Velocidad básica del viento V [m/s]" in datos and "Ciudad (Fig. 1.5-1D, opcional)" not in datos
    ventana.close()


@pytest.mark.parametrize("nombre", PAGINAS_TIPOLOGIA)
def test_tipologias_con_datos_invalidos_vacian_3d_y_tarjetas(qapp, nombre):
    ventana = MainWindow()
    pagina = getattr(ventana, nombre)
    pagina.poner("v", "abc")
    pagina.actualizar()
    assert pagina.resultado_actual() is None
    assert not pagina.vista.visor.escena.caras and pagina.vista.visor.escena.aviso
    assert all(t.valor.text() == "—" for t in pagina.tarjetas.values())
    ventana.close()


def test_secciones_con_ampersand_no_pierden_la_letra(qapp):
    ventana = MainWindow()
    titulos = [s.boton.text() for s in ventana.silos._secciones]
    assert "Presión interna y C&&R" in titulos
    ventana.close()


def test_alturas_por_columna_y_cumbrera(pagina):
    pagina.poner("modo_alturas", "columna_cumbrera")
    pagina.poner("normal_cumbrera", "20")
    pagina.poner("altura_columna", "6")
    pagina.poner("altura_cumbrera", "9")
    args = pagina.armar_args()
    assert args.theta == pytest.approx(16.699, abs=1e-3)
    assert args.altura == pytest.approx(7.5)
    assert pagina._campos["altura"].isReadOnly() and not pagina._campos["altura_columna"].isReadOnly()


def test_alturas_por_columna_y_pendiente(pagina):
    pagina.poner("modo_alturas", "columna_theta")
    pagina.poner("altura_columna", "6")
    pagina.poner("theta", "5")
    args = pagina.armar_args()
    assert args.altura == 6.0 and args.theta == 5.0
    assert float(pagina.valor("altura_cumbrera")) == pytest.approx(6 + 10 * 0.0874887, abs=1e-3)


def test_alturas_el_modo_h_theta_muestra_alero_y_cumbrera(pagina):
    pagina.poner("altura", "8")
    pagina.poner("theta", "15")
    assert float(pagina.valor("altura_columna")) < 8 < float(pagina.valor("altura_cumbrera"))


def test_alturas_cumbrera_bajo_la_columna_es_error(pagina):
    pagina.poner("modo_alturas", "columna_cumbrera")
    pagina.poner("altura_columna", "6")
    pagina.poner("altura_cumbrera", "5")
    with pytest.raises(ErrorEntrada, match="cumbrera"):
        pagina.armar_args()


def test_unidad_de_presion_cambia_tarjetas_y_se_restablece(qapp, monkeypatch):
    from reportes import unidades as un
    ventana = MainWindow()
    try:
        pagina = ventana.edificio
        base = pagina.tarjetas["pmax"].valor.text()
        assert "kN/m²" in base
        ventana.combo_unidad.setCurrentText("kg/m²")
        assert "kg/m²" in pagina.tarjetas["pmax"].valor.text()
        ventana.combo_unidad.setCurrentText("tn/m²")
        assert "tn/m²" in pagina.tarjetas["qh"].valor.text()
    finally:
        un.poner("kN/m²")
        ventana.close()


def test_conversion_de_unidades():
    from reportes import unidades as un
    try:
        un.poner("kg/m²")
        assert un.fmt(1000, 2) == "+102"          # 1 kN/m² ≈ 101,97 kgf/m²
        un.poner("tn/m²")
        assert un.fmt(1000, 2) == "+0.102"
    finally:
        un.poner("kN/m²")


def test_unidad_llega_a_tablas_y_resumenes_de_todas_las_pestanas(qapp):
    from reportes import unidades as un
    ventana = MainWindow()
    try:
        ventana.combo_unidad.setCurrentText("kg/m²")
        cr = ventana.edificio_cr
        assert "[kg/m²]" in cr.tabla.horizontalHeaderItem(5).text()
        assert "kg/m²" in cr.resumen.text() and "N/m²" not in cr.resumen.text()
        assert "kg/m²" in ventana.cubierta_aislada.resumen.text()
        assert "[kg/m²]" in ventana.cubierta_aislada.tabla_normal.horizontalHeaderItem(4).text()
        assert "[kg/m²]" in ventana.paneles.tabla_techo.horizontalHeaderItem(3).text()
        ventana.combo_unidad.setCurrentText("kN/m²")
        assert "[kN/m²]" in cr.tabla.horizontalHeaderItem(5).text()
    finally:
        un.poner("kN/m²")
        ventana.close()


@pytest.fixture
def curvas(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    ventana = MainWindow()
    yield ventana.curvas
    ventana.close()


def test_curvas_arranca_con_resultado_y_esquema(curvas):
    assert curvas._ultimo is not None and "kN" in curvas.resumen.text() or "N/m" in curvas.resumen.text()
    assert "Ec. 2.4-1" in curvas.reporte.toPlainText()
    assert len(curvas.esquema.figura.axes) == 1
    assert len(curvas.casos_3d(curvas._ultimo)) == 4


def test_curvas_cambia_a_cupula_y_valida(curvas):
    curvas.poner("modo", "cupula")
    curvas.poner("altura_base", "0")
    curvas.actualizar()
    assert curvas._ultimo is not None and curvas._ultimo.modo == "cupula"
    assert not curvas._campos["longitud"].isVisibleTo(curvas)
    curvas.poner("flecha", "0.2")            # f/D = 0,01 < 0,05
    curvas.actualizar()
    assert curvas._ultimo is None and "0,05" in curvas.resumen.text()


def test_curvas_3d_y_pdf(curvas, tmp_path):
    from ui.widgets.visor_3d import renderizar
    for modo in ("abovedada", "cupula"):
        curvas.poner("modo", modo)
        curvas.actualizar()
        for caso in curvas.casos_3d(curvas._ultimo):
            assert curvas.escena_3d(curvas._ultimo, caso).caras
    ruta = tmp_path / "curvas.pdf"
    curvas.generar_pdf(str(ruta))
    assert ruta.stat().st_size > 5000
    assert renderizar is not None


# ------------------------------------------------------------------ asistente de Kzt
def _asistente(qapp, exposicion="C", **previos):
    from ui.widgets.asistente_kzt import AsistenteKzt
    from viento102.edificio_sprfv.tipos import CategoriaExposicion
    return AsistenteKzt(CategoriaExposicion(exposicion), None, previos or None)


def test_asistente_kzt_calcula_y_coincide_con_el_nucleo(qapp):
    from viento102.edificio_sprfv.tipos import CategoriaExposicion
    from viento102.edificio_sprfv.topografia import (DatosTopograficos, FormaTopografica, PosicionCresta,
                                                     calcular_kzt)
    d = _asistente(qapp)
    assert d.kzt is None and not d.botones.button(QDialogButtonBox.Ok).isEnabled()      # sin H ni Lh todavía
    d.campos["H"].setText("30"); d.campos["Lh"].setText("100"); d.campos["x"].setText("20"); d.campos["z"].setText("8")
    esperado = calcular_kzt(DatosTopograficos(FormaTopografica.LOMA_BIDIMENSIONAL, True, 30, 100, 20,
                                              PosicionCresta.BARLOVENTO, 8), CategoriaExposicion.C)
    assert d.kzt == pytest.approx(esperado) and esperado > 1
    assert d.botones.button(QDialogButtonBox.Ok).isEnabled() and "Kzt" in d.resultado.text()


def test_asistente_kzt_condicion_incumplida_da_1_y_lo_explica(qapp):
    d = _asistente(qapp, "B")
    d.campos["H"].setText("10"); d.campos["Lh"].setText("100")                    # H < 20 m en B y H/Lh < 0,2
    assert d.kzt == 1.0 and "Condición 3" in d.resultado.text() and "Condición 2" in d.resultado.text()
    d.zona_valida.setChecked(False)
    assert "Condición 1" in d.resultado.text()


def test_asistente_kzt_datos_invalidos_bloquean_el_boton(qapp):
    d = _asistente(qapp)
    d.campos["H"].setText("-5"); d.campos["Lh"].setText("100")
    assert d.kzt is None and not d.botones.button(QDialogButtonBox.Ok).isEnabled()
    d.campos["H"].setText("abc")
    assert not d.botones.button(QDialogButtonBox.Ok).isEnabled()


def test_asistente_kzt_recuerda_los_datos_y_sugiere_z(qapp):
    from ui.widgets.asistente_kzt import AsistenteKzt
    from viento102.edificio_sprfv.tipos import CategoriaExposicion
    d = AsistenteKzt(CategoriaExposicion.C, 8.0, None)
    assert d.campos["z"].text() == "8"
    d.campos["H"].setText("30"); d.campos["Lh"].setText("100")
    d2 = AsistenteKzt(CategoriaExposicion.C, 12.0, d.datos())
    assert d2.campos["H"].text() == "30" and d2.campos["z"].text() == "8"          # lo recordado gana a la sugerencia


def test_boton_del_asistente_carga_kzt_en_todas_las_pestanas(qapp, monkeypatch):
    from ui.widgets import asistente_kzt
    ventana = MainWindow()
    visto = {}
    def falso(exposicion, z_sugerida, previos, parent=None):
        visto["z"] = z_sugerida
        return 1.234, {"H": "30"}
    monkeypatch.setattr(asistente_kzt, "pedir_kzt", falso)
    for i in range(ventana.tabs.count()):
        pagina = ventana.tabs.widget(i)
        pagina.abrir_asistente_kzt()
        assert pagina.valor("kzt") == "1.234", ventana.tabs.tabText(i)
    assert visto["z"] is not None                                               # al menos una pestaña tiene altura h
    ventana.close()


# ------------------------------------------------------------------ C&R: asistente de área efectiva y mapa de zonas
def test_cr_asistente_de_area_efectiva_aplica_la_regla_de_un_tercio(cr):
    cr.poner("luz_comp", "6")
    cr.poner("ancho_comp", "0,5")
    cr.poner("ancho_comp", "0.5")
    assert "12" in cr.res_area_comp.text() and "luz/3" in cr.res_area_comp.text()
    assert cr.btn_usar_area.isEnabled()
    cr.usar_area_calculada()
    cr.actualizar()
    assert float(cr.valor("area")) == pytest.approx(12.0)
    assert cr._ultimo_resultado.args.area == pytest.approx(12.0)


def test_cr_asistente_de_area_efectiva_datos_invalidos_bloquean_el_boton(cr):
    cr.poner("luz_comp", "-2")
    cr.poner("ancho_comp", "1")
    assert not cr.btn_usar_area.isEnabled()
    assert "positivo" in cr.res_area_comp.text()
    cr.poner("luz_comp", "")
    assert cr.res_area_comp.text() == ""


def test_cr_mapa_de_zonas_dibuja_planta_y_elevaciones(cr):
    textos = " ".join(t.get_text() for ax in cr.mapa.figura.axes for t in ax.texts)
    assert "Z1" in textos and "Z4" in textos and "Z5" in textos
    assert len(cr.mapa.figura.axes) == 3
    cr.caso_mapa.setCurrentIndex(1)
    assert "presión" in cr.mapa.figura._suptitle.get_text()


def test_cr_mapa_de_zonas_otras_formas_avisa(cr):
    cr.poner("forma", "A cuatro aguas")
    cr.actualizar()
    textos = " ".join(t.get_text() for ax in cr.mapa.figura.axes for t in ax.texts)
    assert "dos aguas" in textos


def test_sprfv_rumbo_de_la_cumbrera_rotula_ejes_y_dibuja_el_norte(pagina):
    pagina.poner("rumbo_cumbrera", "30")
    pagina.actualizar_vistas()
    assert "NNE" in pagina.nota_rumbo.text() and "ESE" in pagina.nota_rumbo.text()
    textos = [t.get_text() for ax in pagina.presiones.figura.axes for t in ax.texts]
    assert "N" in textos
    assert "NNE–SSO" in pagina.presiones.figura.axes[0].get_title() or "ESE–ONO" in pagina.presiones.figura.axes[0].get_title()
    assert pagina.armar_args().rumbo_cumbrera == 30.0
    pagina.poner("rumbo_cumbrera", "")
    pagina.actualizar_vistas()
    assert pagina.armar_args().rumbo_cumbrera is None
    assert "N" not in [t.get_text() for ax in pagina.presiones.figura.axes for t in ax.texts]


def test_sprfv_kzt_variable_por_direccion_se_lee_y_se_ve_en_la_tarjeta(pagina):
    pagina.poner("kzt", "1.5")
    pagina.poner("kzt_paralela", "1.2")
    pagina.actualizar_vistas()
    pagina.calcular()
    args = pagina.armar_args()
    assert (args.kzt, args.kzt_paralela, args.kzt_abertura) == (1.5, 1.2, None)
    assert "paralelo" in pagina.tarjetas["qh"].detalle.text() if hasattr(pagina.tarjetas["qh"], "detalle") else True
    pagina.poner("kzt_paralela", "")
    assert pagina.armar_args().kzt_paralela is None


def test_sprfv_asistente_de_kzt_extra_carga_el_campo_destino_con_la_altura_de_la_abertura(pagina, monkeypatch):
    llamadas = []

    def falso(exposicion, z, previos, parent, contexto=""):
        llamadas.append((z, contexto, previos))
        return 1.234, {"H": "30", "Lh": "100", "x": "0", "z": f"{z:g}", "z_tocado": "1"}

    monkeypatch.setattr("ui.widgets.asistente_kzt.pedir_kzt", falso)
    pagina.poner("altura_abertura", "5")
    pagina._asistente_kzt_extra("kzt_abertura", "viento normal a la cumbrera, a la altura de la abertura")
    assert pagina.valor("kzt_abertura") == "1.234"
    assert llamadas[0][0] == 5.0 and "abertura" in llamadas[0][1]
    pagina._asistente_kzt_extra("kzt_paralela", "paralelo, a h")
    assert pagina.valor("kzt_paralela") == "1.234"
    assert llamadas[1][0] == 8.0                                         # altura media h del formulario
    assert llamadas[1][2] is None                                        # sin Kzt principal previo, no hay datos que heredar


# --- Selector de norma 2005 / 2025 y comparación -------------------------------------------------------------------
def test_sprfv_norma_2005_calcula_con_la_edicion_anterior(pagina):
    qh_2025 = pagina._ultimo_resultado.qh
    assert pagina._ultimo_resultado.norma == "2025"
    pagina.poner("norma", "CIRSOC 102-2005")
    pagina.actualizar_vistas()
    r = pagina._ultimo_resultado
    assert r is not None and r.norma == "2005" and r.importancia == 1.0
    assert r.qh != qh_2025                                     # otro perfil de Kz (tope 2,01) → no es el mismo número
    assert "2005" in pagina.subtitulo.text()
    assert "I = 1.00" in pagina.tarjetas["qh"].detalle.text()
    pagina.calcular()
    texto = pagina.reporte.toPlainText()
    assert "CIRSOC 102-2005" in texto and "Tabla 5" in texto
    assert pagina.reporte.document().property("sin_citas") is True   # las citas no apuntan al PDF de la 2025
    pagina.poner("norma", "CIRSOC 102-25")
    assert not pagina.reporte.document().property("sin_citas")


def test_sprfv_norma_2005_usa_v_propia_y_categoria_para_I(pagina):
    pagina.poner("norma", "CIRSOC 102-2005")
    pagina.poner("categoria_riesgo", "III")
    pagina.poner("v_2005", "40")
    pagina.actualizar_vistas()
    r = pagina._ultimo_resultado
    assert r.importancia == 1.15
    base = pagina._ultimo_resultado.qh
    pagina.poner("v_2005", "")                                 # vacío = la misma V
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado.qh == pytest.approx(base * (45 / 40) ** 2)


def test_sprfv_exposicion_a_solo_en_2005(pagina):
    pagina.poner("exposicion", "A")
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is None and "exposición A" in pagina.aviso_calculo.text()
    pagina.poner("norma", "CIRSOC 102-2005")
    pagina.actualizar_vistas()
    assert pagina._ultimo_resultado is not None and pagina._ultimo_resultado.exposicion.value == "A"


def test_sprfv_pestana_de_comparacion_muestra_las_dos_ediciones(pagina):
    pagina.poner("v_2005", "42")
    pagina.actualizar_vistas()
    texto = pagina.comparacion.toPlainText()
    assert "COMPARACIÓN CIRSOC 102-2005 vs CIRSOC 102-25" in texto
    assert "42.0 m/s (2005)" in texto and "45.0 m/s (2025)" in texto
    pagina.poner("kzt", "9")
    pagina.actualizar_vistas()
    assert "No se puede comparar" in pagina.comparacion.toPlainText()


def test_sprfv_norma_2005_vistas_y_pdf(pagina, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog

    from reportes.documento_pdf import DatosProyecto
    from ui.pages import edificio_sprfv_page
    destino = str(tmp_path / "vistas2005.pdf")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (destino, "")))
    monkeypatch.setattr(edificio_sprfv_page, "pedir_datos_proyecto", lambda *_: DatosProyecto(obra="Obra 05"))
    pagina.poner("norma", "CIRSOC 102-2005")
    for caso in ("Succión", "Presión"):                        # la 2005 no siempre tiene «caso presión» en la cubierta
        pagina.combo_techo.setCurrentText(caso)
        for direccion in ("Normal a la cumbrera", "Paralela a la cumbrera"):
            pagina.combo_direccion.setCurrentText(direccion)
            pagina.actualizar_vistas()
    pagina.exportar_pdf()                                      # la 2005 también sale en PDF (mismo motor)
    assert os.path.getsize(destino) > 1000


# --- C&R: selector de norma 2005 / 2025 y comparación --------------------------------------------------------------
def test_cr_norma_2005_calcula_y_muestra_comparacion(cr):
    cr.poner("norma", "CIRSOC 102-2005")
    cr.actualizar()
    r = cr.resultado_actual()
    assert r is not None and r.norma == "2005" and r.importancia == 1.0
    assert "CIRSOC 102-2005" in cr.reporte.toPlainText()
    assert "COMPARACIÓN C&R" in cr.comparacion.toPlainText()
    assert cr.tabla.rowCount() > 0 and "I = 1.00" in cr.tarjetas["qh"].toolTip() + str(cr.tarjetas_de(r)["qh"])


def test_cr_exposicion_a_solo_con_2005(cr):
    cr.poner("exposicion", "A")
    cr.actualizar()
    assert cr.resultado_actual() is None and "exposición A" in cr.resumen.text()
    cr.poner("norma", "CIRSOC 102-2005")
    cr.actualizar()
    assert cr.resultado_actual() is not None


def test_cr_norma_2005_forma_no_disponible_avisa(cr):
    cr.poner("norma", "CIRSOC 102-2005")
    cr.poner("forma", "Cúpula (Fig. 5.3-7)")
    cr.actualizar()
    assert cr.resultado_actual() is None and "2005" in cr.resumen.text()


# --- Cartel: selector de norma 2005 / 2025 y comparación -----------------------------------------------------------
def test_cartel_norma_2005_calcula_y_compara(cartel):
    cartel.poner("norma", "CIRSOC 102-2005")
    cartel.actualizar()
    r = cartel._ultimo
    assert r is not None and r.norma == "2005" and r.cf == 1.2
    assert "CIRSOC 102-2005" in cartel.reporte.toPlainText() and "Tabla 11" in cartel.reporte.toPlainText()
    assert "COMPARACIÓN CARTEL" in cartel.comparacion.toPlainText()


def test_cartel_exposicion_a_solo_con_2005(cartel):
    cartel.poner("exposicion", "A")
    cartel.actualizar()
    assert cartel._ultimo is None and "exposición A" in cartel.resumen.text()
    cartel.poner("norma", "CIRSOC 102-2005")
    cartel.actualizar()
    assert cartel._ultimo is not None


def test_cartel_2005_pdf_avisa(cartel, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a[2])))
    cartel.poner("norma", "CIRSOC 102-2005")
    cartel.actualizar()
    cartel.exportar_pdf()
    assert avisos and "solo para CIRSOC 102-25" in avisos[0]


def test_cr_2005_pdf_avisa(cr, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a[2])))
    cr.poner("norma", "CIRSOC 102-2005")
    cr.actualizar()
    cr.exportar_pdf()
    assert avisos and "solo para CIRSOC 102-25" in avisos[0]


def test_cartel_2005_abierto_y_torre(cartel):
    cartel.poner("norma", "CIRSOC 102-2005")
    cartel.poner("tipo", "Cartel abierto / reticulado (Tabla 12)")
    cartel.poner("solidez", "0.2")
    cartel.actualizar()
    assert cartel._ultimo is not None and cartel._ultimo.tabla == "Tabla 12" and cartel._ultimo.cf == 1.8
    cartel.poner("tipo", "Torre reticulada cuadrada (Tabla 13)")
    cartel.actualizar()
    assert cartel._ultimo.tabla == "Tabla 13"
    cartel.poner("solidez", "")
    cartel.actualizar()
    assert cartel._ultimo is None and "solidez" in cartel.resumen.text()


def test_cr_2005_otras_formas(cr):
    cr.poner("norma", "CIRSOC 102-2005")
    for forma, filas in (("De vertiente única (Fig. 5.3-5)", 5), ("En diente de sierra (Fig. 5.3-6)", 3), ("A dos aguas múltiple (Fig. 5.3-4)", 3)):
        cr.poner("forma", forma)
        cr.poner("theta", "7" if "única" in forma else "20")
        cr.actualizar()
        assert cr.resultado_actual() is not None, forma
        assert len([f for f in cr.resultado_actual().filas if f.elemento == "Cubierta"]) == filas, forma
    cr.poner("forma", "Escalonada (Fig. 5.3-3)")
    cr.poner("theta", "5")
    cr.poner("escalon_h1", "10")
    cr.actualizar()
    assert cr.resultado_actual() is not None and "b = min" in cr.resumen.text().replace("1,5", "1,5")
    cr.poner("forma", "Cúpula (Fig. 5.3-7)")
    cr.actualizar()
    assert cr.resultado_actual() is None


# --- Cubierta aislada: selector de norma 2005 / 2025 y comparación -------------------------------------------------
def test_ca_norma_2005_calcula_y_compara(ca):
    ca.poner("norma", "CIRSOC 102-2005")
    ca.actualizar()
    r = ca._ultimo
    assert r is not None and r.norma == "2005" and r.global_.cpn_max == 0.5          # vertiente única, θ = 10° (Tabla I.1)
    assert ca.tabla_2005.rowCount() == 4
    assert "Anexo I" in ca.reporte.toPlainText() and "COMPARACIÓN CUBIERTA AISLADA" in ca.comparacion.toPlainText()
    assert ca.tabs.isTabVisible(ca.tabs.indexOf(ca.tab_2005)) and not ca.tabs.isTabVisible(ca.tabs.indexOf(ca.tabla_cr.parentWidget()))
    assert ca.tabs.tabText(ca.tabs.count() - 1) == "Memoria de cálculo"
    ca.poner("norma", "CIRSOC 102-25")
    ca.actualizar()
    assert getattr(ca._ultimo, "norma", "2025") == "2025"
    assert not ca.tabs.isTabVisible(ca.tabs.indexOf(ca.tab_2005))


def test_ca_exposicion_a_solo_con_2005(ca):
    ca.poner("exposicion", "A")
    ca.actualizar()
    assert ca._ultimo is None and "exposición A" in ca.resumen.text()
    ca.poner("norma", "CIRSOC 102-2005")
    ca.actualizar()
    assert ca._ultimo is not None


def test_ca_2005_diedro_negativo_y_pdf(ca, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: avisos.append(a[2])))
    ca.poner("norma", "CIRSOC 102-2005")
    ca.poner("forma", "Dos aguas con diedro negativo")
    ca.poner("theta", "10")
    ca.actualizar()
    assert ca._ultimo is not None and ca._ultimo.args.theta == -10 and len(ca._ultimo.locales) == 4
    ca.exportar_pdf()
    assert avisos and "solo para CIRSOC 102-25" in avisos[0]


