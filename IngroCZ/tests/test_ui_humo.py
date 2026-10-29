"""Humo de la interfaz Tkinter (`ingrocz/app.py`, ~2400 líneas sin tests propios).

Se saltea si no hay `tkinter` o no hay pantalla (en CI corre bajo Xvfb:
`xvfb-run -a python -m pytest`). Ejercita: cálculo de los 4 tipos de correa,
armados, apoyo, el nivel de viento guardado en el caso y la coma decimal.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tk = pytest.importorskip("tkinter")
pytest.importorskip("matplotlib.backends.backend_tkagg")


@pytest.fixture(scope="module")
def raiz():
    try:
        r = tk.Tk()
    except tk.TclError as exc:                       # sin pantalla
        pytest.skip(f"sin pantalla para Tkinter: {exc}")
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture
def mensajes(monkeypatch):
    from tkinter import messagebox
    vistos = []
    for nombre in ("showerror", "showwarning", "showinfo"):
        monkeypatch.setattr(messagebox, nombre,
                            lambda *a, _n=nombre, **k: vistos.append((_n, a)))
    return vistos


def _editor(raiz, caso, tipo="cubierta"):
    from ingrocz.app import EditorCorreaFrame
    top = tk.Toplevel(raiz)
    ed = EditorCorreaFrame(top, caso, tipo_correa=tipo)
    ed.pack()
    raiz.update()
    return top, ed


@pytest.mark.parametrize("tipo", ["cubierta", "lateral", "frente_posterior", "entrepiso"])
def test_calcula_el_caso_por_defecto_de_cada_tipo(raiz, mensajes, tipo):
    from ingrocz.entrada import caso_por_defecto_para_tipo
    top, ed = _editor(raiz, caso_por_defecto_para_tipo(tipo), tipo)
    try:
        ed._calcular()
        raiz.update()
        assert not mensajes, mensajes
        assert "Calculado" in ed.status.get()
    finally:
        top.destroy()


@pytest.mark.parametrize("armado", ["espalda_espalda", "tubo"])
def test_calcula_secciones_armadas(raiz, mensajes, armado):
    from ingrocz.entrada import caso_por_defecto
    caso = caso_por_defecto()
    caso["perfil"]["armado_tipo"] = armado
    caso["perfil"]["armado_separacion_almas_mm"] = 10
    top, ed = _editor(raiz, caso)
    try:
        ed._calcular()
        assert not mensajes, mensajes
    finally:
        top.destroy()


def test_calcula_con_apoyo(raiz, mensajes):
    from ingrocz.entrada import caso_por_defecto
    caso = caso_por_defecto()
    caso["configuracion"]["apoyo_incluir"] = True
    top, ed = _editor(raiz, caso)
    try:
        ed._calcular()
        assert not mensajes, mensajes
    finally:
        top.destroy()


def test_coma_decimal_en_un_campo_numerico(raiz, mensajes):
    from ingrocz.entrada import caso_por_defecto
    top, ed = _editor(raiz, caso_por_defecto())
    try:
        ed.v_g_sep_porticos.set("6,5")
        assert ed.v_g_sep_porticos.get() == 6.5
        assert ed.obtener_caso()["geometria"]["separacion_porticos_m"] == 6.5
        ed._calcular()
        assert not mensajes, mensajes
    finally:
        top.destroy()


def test_campo_invalido_nombra_el_campo(raiz, mensajes):
    from ingrocz.entrada import caso_por_defecto
    top, ed = _editor(raiz, caso_por_defecto())
    try:
        ed.v_g_sep_porticos.set("abc")
        ed._calcular()
        assert mensajes and mensajes[0][0] == "showerror"
        assert "Luz entre pórticos" in str(mensajes[0][1])
    finally:
        top.destroy()


def test_nivel_de_viento_se_guarda_y_se_recarga(raiz, mensajes):
    from ingrocz.entrada import caso_por_defecto
    caso = caso_por_defecto()
    top, ed = _editor(raiz, caso)
    try:
        assert ed.obtener_caso()["opciones"]["factor_viento"] == 1.6
        ed.v_o_viento.set("1,0 — W último (CIRSOC 102-25 / Ingrowind)")
        guardado = ed.obtener_caso()
        assert guardado["opciones"]["factor_viento"] == 1.0
        ed._calcular()
        assert not mensajes, mensajes
    finally:
        top.destroy()
    top2, ed2 = _editor(raiz, guardado)
    try:
        assert ed2.obtener_caso()["opciones"]["factor_viento"] == 1.0
    finally:
        top2.destroy()
