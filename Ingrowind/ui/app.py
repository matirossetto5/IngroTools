"""Punto de entrada de la interfaz de escritorio de Ingrowind (PySide6).

Ejecutar con:
    python -m ui.app        (o  python run_ui_qt.py)
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# `ingro_brand` (marca compartida de la plataforma INGROMA) vive en `shared/`, un nivel
# arriba de este módulo (IngroTools/); mismo mecanismo que Ingrohydra.
_SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication

from ingro_brand import apply_theme

from .main_window import MainWindow


ARCHIVO_LOG = Path.home() / ".ingrowind" / "errores.log"


def configurar_log(ruta: Path | None = None) -> bool:
    """Deja un registro de errores en el directorio del usuario. En la ventana lanzada con `pythonw` (sin consola)
    nadie ve el stderr: el archivo permite diagnosticar lo que reporte un usuario. Devuelve False si no se pudo
    escribir (sin permisos): en ese caso se sigue solo con stderr. Las excepciones no capturadas también se registran."""
    ruta = ruta or ARCHIVO_LOG
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(ruta, encoding="utf-8")
    except OSError:
        return False
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.setLevel(logging.WARNING)
    raiz = logging.getLogger()
    raiz.addHandler(handler)
    raiz.setLevel(min(raiz.level or logging.WARNING, logging.WARNING))

    previo = sys.excepthook

    def registrar(tipo, valor, traza):
        logging.getLogger("ingrowind").critical("Excepción no capturada", exc_info=(tipo, valor, traza))
        previo(tipo, valor, traza)

    sys.excepthook = registrar
    return True


def main() -> int:
    configurar_log()
    app = QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
