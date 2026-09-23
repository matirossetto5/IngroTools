"""Punto de entrada de la interfaz de escritorio (PySide6).

Ejecutar con:
    python -m ui.app
"""

from __future__ import annotations

import sys
from pathlib import Path

# `ingro_brand` (marca compartida de la plataforma INGROMA) vive en
# `shared/`, un nivel arriba de la carpeta de este módulo (IngroTools/).
# Se agrega a sys.path acá en vez de instalarlo como dependencia para no
# atar Ingrohydra a la estructura del monorepo si en algún momento se
# distribuye suelto: sin `shared/` al lado, esta línea simplemente no
# encuentra nada nuevo y el import de más abajo fallaría con un mensaje claro.
_ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_SHARED_DIR = _ROOT_DIR / "shared"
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
