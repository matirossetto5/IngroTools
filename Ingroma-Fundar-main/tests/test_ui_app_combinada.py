"""
Test de humo de la vista Tkinter de bases combinadas (sin mainloop).

Se saltea automáticamente si el entorno no tiene Tkinter o display
(p. ej. CI headless) — mismo criterio que `test_ui_app.py`.
"""

import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture
def app():
    from fundar.ui.app_combinada import FundarAppCombinada
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:      # sin display
        pytest.skip(f"Sin display para Tk: {exc}")
    a = FundarAppCombinada(master=root)
    a.update()
    yield a
    root.destroy()


def test_precarga_hipotesis_por_defecto(app):
    assert len(app._hipotesis) == len(app._tabla.get_children())
    assert len(app._hipotesis) >= 1


def test_calculo_muestra_resultado(app):
    app._calcular()
    assert app._resultado is not None
    assert "VERIFICA" in app._estado_var.get()
    texto = app._texto.get("1.0", "end")
    assert "Bloque A" in texto and "Bloque B" in texto


def test_obtener_y_cargar_datos_roundtrip(app):
    datos = app.obtener_datos()
    assert "campos" in datos and "hipotesis" in datos
    app.cargar_datos(datos["campos"], datos["hipotesis"], nombre_fundacion="BC-99")
    assert app._nombre_fundacion == "BC-99"
