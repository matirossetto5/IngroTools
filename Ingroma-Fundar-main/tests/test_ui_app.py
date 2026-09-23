"""
Test de humo de la vista Tkinter (sin mainloop).

Se saltea automáticamente si el entorno no tiene display (p. ej. CI headless).
"""

import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture
def app():
    from fundar.ui.app import FundarApp
    try:
        a = FundarApp()
    except tk.TclError as exc:      # sin display
        pytest.skip(f"Sin display para Tk: {exc}")
    a.withdraw()
    a.update()
    yield a
    a.destroy()


def test_precarga_hipotesis(app):
    # 3 hipótesis de ejemplo (D, L, W).
    assert len(app._tree.get_children()) == 3
    tipos = {app._tree.item(i, "values")[0] for i in app._tree.get_children()}
    assert "D" in tipos and "W" in tipos


def test_calculo_genera_combinaciones_y_verifica(app):
    app._calcular()
    assert "VERIFICA" in app._estado.cget("text")
    memoria = app._salida.get("1.0", "end")
    assert "Bloque A" in memoria and "Bloque B" in memoria
    # Las combinaciones generadas se listan (agrupadas) en la pestaña de cargas.
    grupos = [app._combos_tree.item(i, "text")
              for i in app._combos_tree.get_children()]
    assert any("SERVICIO" in g for g in grupos)
    assert any("ÚLTIMAS" in g for g in grupos)
    assert str(app._btn_pdf.cget("state")) == "normal"


def test_agregar_y_quitar_hipotesis(app):
    n0 = len(app._tree.get_children())
    app._hip_inputs["tipo"].set("S")
    app._hip_inputs["nombre"].insert(0, "Nieve")
    app._hip_inputs["Rz"].delete(0, "end")
    app._hip_inputs["Rz"].insert(0, "-10")
    app._agregar_hip()
    assert len(app._tree.get_children()) == n0 + 1
    ultimo = app._tree.get_children()[-1]
    app._tree.selection_set(ultimo)
    app._quitar_hip()
    assert len(app._tree.get_children()) == n0


def test_coeficientes_bloqueados_por_defecto(app):
    # Al abrir, los coeficientes están deshabilitados (solo lectura).
    assert str(app._f1.cget("state")) == "disabled"
    assert app._coef_editable is False


def test_editar_y_restaurar_coeficientes(app):
    app._toggle_coef()                       # desbloquear
    assert app._coef_editable is True
    assert str(app._f1.cget("state")) == "readonly"
    app._f1.set("1.0")
    app._restaurar_cirsoc()                   # restaurar según CIRSOC
    assert app._f1.get() == "0.5"            # volvió al valor reglamentario
    assert str(app._f1.cget("state")) == "disabled"   # y re-bloqueó
    assert app._coef_editable is False


def test_columna_excentrica_esquina_calcula_y_dibuja(app):
    # Flujo: elegir esquina +x/+y, poner distancia al borde, calcular.
    app._ecc_lado.set("+x/+y")
    app._on_ecc_lado_cambiado()
    assert str(app._ecc_dist.cget("state")) == "normal"
    app._ecc_dist.insert(0, "0.05")

    app._calcular()
    assert "VERIFICA" in app._estado.cget("text")
    memoria = app._salida.get("1.0", "end")
    assert "excéntrica" in memoria
    assert "+x/+y" in memoria

    app._dibujar()
    assert app._canvas_vista.find_all()

    # Volver a centrada deshabilita el campo de distancia.
    app._ecc_lado.set("centrada")
    app._on_ecc_lado_cambiado()
    assert str(app._ecc_dist.cget("state")) == "disabled"


def test_dibujo_geometria_no_falla(app):
    # El dibujo debe ejecutarse sin excepción con los defaults.
    app._dibujar()
    # Y también con la geometría cambiada.
    app._entradas["L"].delete(0, "end")
    app._entradas["L"].insert(0, "3.2")
    app._dibujar()
    assert app._canvas_vista.find_all()    # hay items dibujados


def test_visor_esquemas_vista_y_zoom(app):
    # Selector de vista: cada una dibuja en el visor único.
    for vista in ("planta", "corte_x", "corte_y"):
        app._seleccionar_vista(vista)
        assert app._vista == vista
        assert app._canvas_vista.find_all()
        # El botón de la vista activa queda resaltado.
        assert str(app._btns_vista[vista].cget("style")) == "Accent.TButton"

    # Zoom in/out cambia la escala; "Ajustar" la resetea a 1.0.
    z0 = app._zoom
    app._zoom_in()
    assert app._zoom > z0
    app._zoom_out(); app._zoom_out()
    assert app._zoom < z0
    app._zoom_ajustar()
    assert app._zoom == 1.0
    assert app._pan == [0.0, 0.0]
