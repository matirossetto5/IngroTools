"""Cierre limpio de Qt al terminar la sesión de tests.

Sin esto, los tests de UI pasaban pero el proceso moría con segfault/abort (exit 139/134)
al salir: los widgets sin padre que quedan vivos se destruyen DESPUÉS de la QApplication
durante el cierre del intérprete. Se cierran y destruyen antes, mientras la aplicación existe.
"""

import gc

import pytest


@pytest.fixture(scope="session", autouse=True)
def _cerrar_qt_al_final():
    yield
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:          # tests del núcleo sin PySide6
        return
    app = QApplication.instance()
    if app is not None:
        for w in list(app.topLevelWidgets()):
            w.close()
            w.deleteLater()
        app.processEvents()
    gc.collect()
