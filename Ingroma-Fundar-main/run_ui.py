"""Lanzador de la interfaz de escritorio de Ingroma Fundar.

Abre la pantalla de Proyectos (crear/abrir un proyecto y, dentro de él,
agregar y calcular sus Fundaciones).

Ejecutar:  python run_ui.py
"""

import importlib.util
import sys
import traceback

# Dependencias externas que la UI necesita al arrancar. Se verifican antes
# de importar la aplicación para poder mostrar un mensaje claro (al hacer
# doble clic en Windows, la consola se cierra antes de que se pueda leer
# el traceback de un ModuleNotFoundError).
DEPENDENCIAS = ("numpy", "matplotlib", "reportlab")

MSG_INSTALAR = (
    "Faltan dependencias para ejecutar Ingroma Fundar: {faltantes}\n\n"
    "Instalalas ejecutando en una terminal (cmd o PowerShell), dentro de la "
    "carpeta del proyecto:\n\n"
    "    pip install -r requirements.txt\n\n"
    "y luego volvé a ejecutar run_ui.py."
)


def _mostrar_error(titulo: str, mensaje: str) -> None:
    """Muestra el error en una ventana si tkinter está disponible; siempre
    lo imprime y deja la consola abierta para que se pueda leer."""
    print(f"\n{titulo}\n{'-' * len(titulo)}\n{mensaje}\n", file=sys.stderr)
    try:
        import tkinter as tk
        from tkinter import messagebox

        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror(titulo, mensaje)
        raiz.destroy()
    except Exception:
        pass
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Presioná Enter para cerrar...")
        except EOFError:
            pass


def _verificar_dependencias() -> list:
    faltantes = []
    if importlib.util.find_spec("tkinter") is None:
        faltantes.append("tkinter (viene con el instalador de Python de "
                         "python.org; en Linux: sudo apt install python3-tk)")
    for nombre in DEPENDENCIAS:
        if importlib.util.find_spec(nombre) is None:
            faltantes.append(nombre)
    return faltantes


def principal() -> int:
    faltantes = _verificar_dependencias()
    if faltantes:
        _mostrar_error(
            "Ingroma Fundar - dependencias faltantes",
            MSG_INSTALAR.format(faltantes=", ".join(faltantes)),
        )
        return 1

    try:
        from fundar.ui.proyectos import main
        main()
    except Exception:
        _mostrar_error(
            "Ingroma Fundar - error al iniciar",
            "Ocurrió un error inesperado al iniciar la aplicación:\n\n"
            + traceback.format_exc(),
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal())
