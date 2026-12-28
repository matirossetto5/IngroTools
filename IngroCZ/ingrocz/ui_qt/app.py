"""Punto de entrada de la interfaz de escritorio de IngroCZ (PySide6).

Ejecutar:  python app.py [proyecto.json]     (o  python -m ingrocz.ui_qt.app)"""

from __future__ import annotations

import sys

import ingrocz  # noqa: F401  -- agrega `shared/` al sys.path (marca y memorias comunes de la plataforma)


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    from ingro_brand import apply_theme
    from ingro_brand.cierre import archivo_inicial

    from .ventana import abrir_ventana

    argv = list(sys.argv if argv is None else argv)
    app = QApplication(argv)
    apply_theme(app)
    ventana = abrir_ventana(argv[1] if len(argv) > 1 else archivo_inicial())
    ventana.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
