"""
Lanzador de la aplicación de escritorio — IngroCZ.

Reemplaza el flujo de Excel (io_excel.py) como interfaz principal del
proyecto: ventanas con pestañas (Perfil, Geometría, Hipótesis, Opciones,
Configuración, Resultado), mismo motor de cálculo (`ingrocz/main.py::
calcular_correa()`), sin fórmulas vivas ni celdas — Tkinter, incluido con
Python, sin dependencias nuevas.

Cómo correrla:
    python app.py
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from ingrocz.app import main

if __name__ == "__main__":
    main()
