"""Punto de entrada de la plataforma INGROMA.

Ejecutar con:
    python main.py
(desde la carpeta shell/, ver el launcher en la raíz del monorepo)
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ingro_brand import apply_theme
from ingro_shell.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
