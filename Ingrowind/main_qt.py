"""Punto de entrada de Ingrowind con la interfaz nueva (PySide6).

La interfaz Tkinter (`python main.py`) sigue disponible hasta que se retire."""

import sys

try:
    from ui.app import main
except ImportError as exc:  # PySide6 no instalado
    sys.stderr.write(
        f"Falta una dependencia de la interfaz gráfica: {exc}\n"
        "Instalala con:  python -m pip install PySide6 matplotlib PyMuPDF\n")
    raise SystemExit(1)

if __name__ == "__main__":
    raise SystemExit(main())
