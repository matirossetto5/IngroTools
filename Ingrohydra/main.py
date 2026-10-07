"""Punto de entrada de Ingrohydra: abre la interfaz gráfica (PySide6)."""

import sys

try:
    from ui.app import main
except ImportError as exc:  # PySide6 (extra `ui`) no instalado
    sys.stderr.write(
        f"Falta una dependencia de la interfaz gráfica: {exc}\n"
        "Instalala con:  python -m pip install PySide6\n"
        "(o, desde esta carpeta:  python -m pip install -e \".[ui]\")\n")
    raise SystemExit(1)

if __name__ == "__main__":
    raise SystemExit(main())
