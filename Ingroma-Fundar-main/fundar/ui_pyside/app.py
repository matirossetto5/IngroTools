"""Punto de entrada de la interfaz de escritorio nueva (PySide6).

Abre la pantalla de proyectos. Reemplazó a la interfaz Tkinter anterior (retirada) — ver
ESTADO_MIGRACION_PYSIDE6.md.

Ejecutar con:
    python -m fundar.ui_pyside.app
"""

from __future__ import annotations

import sys
from pathlib import Path

# `ingro_brand` (marca compartida de la plataforma INGROMA) vive en
# `shared/`, en la raíz del monorepo IngroTools/ — cuatro niveles arriba de
# este archivo (fundar/ui_pyside/app.py -> fundar/ -> Ingroma-Fundar-main/ ->
# IngroTools/). Se agrega a sys.path acá, no como dependencia instalada, por
# el mismo motivo que en Ingrohydra: si el módulo se distribuye suelto sin
# el monorepo al lado, esta línea no encuentra nada y el import de más abajo
# falla con un mensaje claro en vez de romper la estructura del proyecto.
_ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
_SHARED_DIR = _ROOT_DIR / "shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from PySide6.QtWidgets import QApplication

from ingro_brand import apply_theme
from ingro_brand.cierre import archivo_inicial

from .inicio import PantallaInicio


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)
    window = PantallaInicio()
    window.show()
    ruta = archivo_inicial()
    if ruta is not None:
        window.abrir_ruta(ruta)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
