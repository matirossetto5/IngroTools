"""Punto de entrada de la aplicación de escritorio.

Ejecutar con:
    python -m ui.app
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ui.branding import app_icon
from ui.main_window import MainWindow
from ui.state import AppState

_STYLE_PATH = Path(__file__).parent / "resources" / "style.qss"


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    if _STYLE_PATH.exists():
        app.setStyleSheet(_STYLE_PATH.read_text(encoding="utf-8"))
    state = AppState.create()
    window = MainWindow(state)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
