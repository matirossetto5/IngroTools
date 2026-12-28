"""Cierre limpio de Qt al terminar la sesión de tests.

Sin esto, los tests de UI pasaban pero el proceso moría con segfault/abort (exit 139/134)
al salir: los widgets sin padre que quedan vivos se destruyen DESPUÉS de la QApplication
durante el cierre del intérprete. Se cierran y destruyen antes, mientras la aplicación existe.
"""

import gc
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))


def _sin_preguntas():
    """Al cerrar una ventana con cambios se pregunta si guardarlos: en los tests nadie contesta, así que se descartan
    (los tests del cierre reemplazan `preguntar_guardar` por la respuesta que prueban)."""
    from ingro_brand import cierre
    cierre.preguntar_guardar = lambda *_a: cierre.Respuesta.NO_GUARDAR


@pytest.fixture(scope="session", autouse=True)
def _cerrar_qt_al_final():
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:          # tests del núcleo sin PySide6
        yield
        return
    _sin_preguntas()
    yield
    app = QApplication.instance()
    if app is not None:
        for w in list(app.topLevelWidgets()):
            w.close()
            w.deleteLater()
        app.processEvents()
    gc.collect()
