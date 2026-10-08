"""Alias de `run_ui_qt.py` (la interfaz Tkinter que lanzaba este archivo se retiró).

Ejecutar:  python run_ui.py
"""

import sys

from run_ui_qt import principal

if __name__ == "__main__":
    sys.exit(principal())
