"""Punto de entrada de Ingrowind: abre la interfaz gráfica (PySide6).

La ventana Tkinter anterior (`gui/gui_edificio.py`) se retiró cuando la interfaz de `ui/` alcanzó la paridad y la
superó (una pestaña por tipología); sigue en el historial de git.
"""

from ui.app import main

if __name__ == "__main__":
    raise SystemExit(main())
