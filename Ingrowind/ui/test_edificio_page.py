"""Interfaz PySide6 de Ingrowind (SPRFV de Edificio). Offscreen; se salta si PySide6 no está."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

_SHARED = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from ui import modelo_edificio as modelo
from ui import reglamento
from ui.main_window import MainWindow
from ui.widgets.reporte_view import PATRON_CITA, ReporteView


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def pagina(qapp):
    ventana = MainWindow()              # la ventana debe seguir viva mientras dura el test
    yield ventana.edificio
    ventana.close()


@pytest.fixture
def dialogos(monkeypatch):
    avisos: list[str] = []
    for nombre in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, nombre,
                            lambda *a, _n=nombre, **k: avisos.append(f"{_n}: {a[2]}"))
    return avisos


# ----------------------------------------------------------------- modelo (sin Qt)
def test_armar_args_con_valores_por_defecto():
    args = modelo.armar_args(dict(modelo.VALORES_POR_DEFECTO))
    assert (args.cumbrera, args.normal_cumbrera, args.altura, args.theta, args.v) == (
        40.0, 20.0, 8.0, 15.0, 45.0)
    assert args.exposicion == "C" and args.clasificacion == "cerrado"
    assert args.altura_abertura is None and args.g is None


def test_armar_args_acepta_coma_decimal_y_g_opcional():
    v = {**modelo.VALORES_POR_DEFECTO, "altura": "8,5", "g": "0,9"}
    args = modelo.armar_args(v)
    assert args.altura == 8.5 and args.g == 0.9


def test_armar_args_dato_invalido_o_faltante():
    with pytest.raises(ErrorEntrada, match="no es un número válido"):
        modelo.armar_args({**modelo.VALORES_POR_DEFECTO, "theta": "abc"})
    with pytest.raises(ErrorEntrada):
        modelo.armar_args({**modelo.VALORES_POR_DEFECTO, "v": ""})


def test_parcialmente_cerrado_exige_altura_de_abertura():
    v = {**modelo.VALORES_POR_DEFECTO, "clasificacion": "parcialmente_cerrado"}
    with pytest.raises(ErrorEntrada, match="Art. 2.4.1"):
        modelo.armar_args(v)
    assert modelo.armar_args({**v, "altura_abertura": "3"}).altura_abertura == 3.0


# ------------------------------------------------------------------ reglamento
def test_pagina_de_mapa_segun_ciudad_y_riesgo():
    assert reglamento.pagina_de_mapa("(Personalizado)", "II") == 38
    assert reglamento.pagina_de_mapa("(Personalizado)", "IV") == 39
    assert reglamento.pagina_de_mapa("Córdoba", "II") == reglamento.PAGINA_TABLA_CIUDADES


def test_reglamento_ausente_da_un_aviso_claro(monkeypatch, tmp_path):
    monkeypatch.setattr(reglamento, "RUTA_REGLAMENTO", tmp_path / "no_existe.pdf")
    with pytest.raises(reglamento.ReglamentoNoDisponible, match="No está el archivo"):
        reglamento.renderizar_pagina(38)


# ------------------------------------------------------------------- reporte
def test_resaltador_marca_las_citas(qapp):
    assert PATRON_CITA.search("q = 0,5 ρ V² [Art. 1.7.3]")
    assert not PATRON_CITA.search("sin cita")
    vista = ReporteView()
    vista.set_resultado("1. Coeficientes\n  1.1 Kz  [Fig. 1.5-1A]\n")
    assert vista.toPlainText().startswith("1. Coeficientes")


# -------------------------------------------------------------------- página
def test_ventana_abre_y_dibuja_las_vistas(qapp):
    w = MainWindow()
    p = w.edificio
    p.actualizar_vistas()
    assert p._ultimo_resultado is not None
    assert len(p.figura_vista.axes) >= 1 and len(p.figura_presiones.axes) >= 1


def test_calcular_llena_el_reporte(pagina, dialogos):
    p = pagina
    assert p.calcular() is True
    texto = p.reporte.toPlainText()
    assert "MEMORIA DE CÁLCULO" in texto.upper() or "Art." in texto
    assert p.tabs.currentWidget() is p.reporte and dialogos == []


def test_calcular_con_dato_invalido_avisa_y_no_rompe(pagina, dialogos):
    p = pagina
    p._edits["theta"].setText("x")
    assert p.calcular() is False and any("critical" in a for a in dialogos)
    p.actualizar_vistas()                       # con datos inválidos: sin excepción, sin resultado
    assert p._ultimo_resultado is None


def test_ciudad_completa_v_y_cambia_con_el_riesgo(pagina):
    from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
    from viento102.edificio_sprfv.tipos import CategoriaRiesgo
    p = pagina
    ciudad = ciudades_disponibles()[0]
    p._combos["ciudad"].setCurrentText(ciudad)
    assert p._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.II):.1f}"
    p._combos["categoria_riesgo"].setCurrentText("IV")
    assert p._edits["v"].text() == f"{v_por_ciudad(ciudad, CategoriaRiesgo.IV):.1f}"


def test_altura_de_abertura_se_habilita_solo_si_corresponde(pagina):
    p = pagina
    assert not p._edits["altura_abertura"].isEnabled()
    p._combos["clasificacion"].setCurrentText("parcialmente_cerrado")
    assert p._edits["altura_abertura"].isEnabled()
    p._edits["altura_abertura"].setText("4")
    p._combos["clasificacion"].setCurrentText("cerrado")
    assert not p._edits["altura_abertura"].isEnabled() and p._edits["altura_abertura"].text() == ""


def test_restablecer_vuelve_a_los_valores_por_defecto(pagina):
    p = pagina
    p._edits["v"].setText("30")
    p._combos["exposicion"].setCurrentText("B")
    p.restablecer()
    assert p.valores()["v"] == "45" and p.valores()["exposicion"] == "C"


def test_los_selectores_de_vista_redibujan(pagina):
    p = pagina
    for direccion in ("Normal a la cumbrera", "Paralela a la cumbrera"):
        p.combo_direccion.setCurrentText(direccion)
        for gcpi in ("GCpi+", "GCpi-"):
            p.combo_gcpi.setCurrentText(gcpi)
            for techo in ("Succión", "Presión"):
                p.combo_techo.setCurrentText(techo)
                p.actualizar_vistas()
                assert p._ultimo_resultado is not None


def test_exportar_pdf(pagina, tmp_path, monkeypatch, dialogos):
    p = pagina
    pdf = tmp_path / "memoria.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    p.exportar_pdf()
    assert pdf.read_bytes()[:4] == b"%PDF" and any("information" in a for a in dialogos)


def test_ver_mapa_sin_el_pdf_avisa(pagina, monkeypatch, tmp_path, dialogos):
    monkeypatch.setattr(reglamento, "RUTA_REGLAMENTO", tmp_path / "x.pdf")
    p = pagina
    p._ver_mapa_viento()
    p._ver_reglamento_completo()
    assert sum("No está el archivo" in a for a in dialogos) == 2
