"""Punto de entrada de la interfaz de escritorio de Ingrowind (PySide6).

Ejecutar con:
    python -m ui.app        (o  python run_ui_qt.py)
"""

from __future__ import annotations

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


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
