"""
Lanzador de la aplicación de escritorio — IngroCZ (PySide6).

Cálculo de correas C y Z conformadas en frío según CIRSOC 303-2009: proyecto con varias correas, memoria de
cálculo en PDF/Word, resumen y cómputo, estudio de correas. Mismo motor de cálculo (`ingrocz/main.py`).

Cómo correrla:
    python app.py [proyecto.json]
"""

import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from ingrocz.ui_qt.app import main

if __name__ == "__main__":
    sys.exit(main())
