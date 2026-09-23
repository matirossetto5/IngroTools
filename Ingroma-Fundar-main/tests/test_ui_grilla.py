"""
Test de humo del panel de grilla de la UI (`fundar.ui.proyectos.PanelGrilla`).

Se saltea automáticamente si el entorno no tiene Tk/display (p. ej. CI
headless).
"""

import pytest

tk = pytest.importorskip("tkinter")
pytest.importorskip("matplotlib")

from fundar.core.proyecto import Grilla


@pytest.fixture
def panel():
    from fundar.ui.proyectos import PanelGrilla

    try:
        raiz = tk.Tk()
    except tk.TclError as exc:      # sin display
        pytest.skip(f"Sin display para Tk: {exc}")
    raiz.withdraw()
    grilla = Grilla(sep_x=[4.0, 5.0], sep_y=[3.5, 3.0])
    grilla.asignar(0, 0, "Zapata 1")
    p = PanelGrilla(raiz, grilla, lambda: ["Zapata 1", "Zapata 2"])
    p.pack()
    raiz.update()
    yield p
    raiz.destroy()


def test_panel_dibuja_y_cuenta(panel):
    assert panel._xs == [0.0, 4.0, 9.0]
    assert panel._ys == [0.0, 3.5, 6.5]
    assert "Zapata 1" in panel._lbl_conteo.cget("text")


def test_editar_separaciones_actualiza_grilla(panel):
    panel._var_x.set("3, 3, 3")
    panel._actualizar_ejes()
    assert panel._grilla.sep_x == [3.0, 3.0, 3.0]
    assert panel._grilla.n_ejes_x == 4


def test_asignar_desde_el_panel(panel):
    panel._asignar(2, 1, "Zapata 2")
    assert panel._grilla.asignada(2, 1) == "Zapata 2"
    assert "Zapata 2" in panel._lbl_conteo.cget("text")
    panel._asignar(2, 1, None)
    assert panel._grilla.asignada(2, 1) is None


def test_nudo_mas_cercano_respeta_tolerancia(panel):
    assert panel._nudo_mas_cercano(0.1, 0.1) == (0, 0)     # cerca del nudo A-1
    assert panel._nudo_mas_cercano(4.0, 3.5) == (1, 1)     # sobre B-2
    # Muy lejos de cualquier nudo (a más de media separación).
    assert panel._nudo_mas_cercano(1.9, 1.7) is None


def test_zoom_escala_la_vista_preservando_el_aspecto(panel):
    panel._ax.set_xlim(0, 10)
    panel._ax.set_ylim(0, 8)
    panel._zoom(0.8, 5, 4)                                 # acercar centrado
    x0, x1 = panel._ax.get_xlim()
    y0, y1 = panel._ax.get_ylim()
    assert abs((x1 - x0) - 8.0) < 1e-6
    assert abs((y1 - y0) - 6.4) < 1e-6                     # mismo factor en x e y
    assert panel._vista is not None


def test_ajustar_vista_deshace_el_zoom(panel):
    panel._ax.set_xlim(0, 10)
    panel._ax.set_ylim(0, 8)
    panel._zoom(0.5, 5, 4)
    assert panel._vista is not None
    panel._ajustar_vista()
    assert panel._vista is None                            # vuelve a auto-encuadre


def test_vista_se_reaplica_al_redibujar(panel):
    """Tras hacer zoom, un redibujado (p. ej. al asignar una fundación)
    conserva la vista en vez de volver a encuadrar todo el plano."""
    panel._ax.set_xlim(0, 10)
    panel._ax.set_ylim(0, 8)
    panel._zoom(0.8, 5, 4)
    vista = panel._vista
    panel._redibujar()
    assert panel._vista == vista
    x0, x1 = panel._ax.get_xlim()
    assert abs((x1 - x0) - 8.0) < 1e-6
