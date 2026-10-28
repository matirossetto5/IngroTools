"""Cierre limpio de Qt al terminar la sesión de tests.

Los tests de interfaz crean su `QApplication` en fixtures de módulo: al terminar cada módulo la
aplicación quedaba sin referencias y se destruía mientras otras ventanas seguían vivas, y el
proceso moría con segfault (exit 139) al salir, de forma intermitente, aunque todos los tests
pasaran. Acá la aplicación vive durante TODA la sesión (los fixtures reutilizan
`QApplication.instance()`) y, antes de soltarla, se cierran y destruyen las ventanas que queden.
"""

import gc
import os
import sys

import pytest

# Sin pantalla (CI, o `pytest viento102` solo): la aplicación se crea con la plataforma offscreen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session", autouse=True)
def _qt_durante_toda_la_sesion():
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:          # tests del núcleo sin PySide6
        yield
        return
    app = QApplication.instance() or QApplication(sys.argv)
    yield
    for w in list(app.topLevelWidgets()):
        w.close()
        w.deleteLater()
    app.processEvents()
    gc.collect()
