"""Punto de entrada de la aplicación de escritorio.

Ejecutar con:
    python -m ui.app
"""

from __future__ import annotations

import sys

from ingro_brand import apply_theme
from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from ui.state import AppState
from ui.widgets.background import leave


def main() -> int:
    app = QApplication(sys.argv)
    # Coma decimal en los campos numéricos, igual que en tablas y reportes.
    QLocale.setDefault(QLocale(QLocale.Language.Spanish, QLocale.Country.Argentina))
    apply_theme(app)
    state = AppState.create()
    window = MainWindow(state)
    window.show()
    return leave(app.exec())


if __name__ == "__main__":
    sys.exit(main())
