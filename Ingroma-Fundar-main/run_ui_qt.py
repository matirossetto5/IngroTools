"""Lanzador de la interfaz de escritorio nueva (PySide6) de Ingroma Fundar.

Fase 1 de la migración desde Tkinter: por ahora solo la pestaña "Cargas"
está migrada (ver ESTADO_MIGRACION_PYSIDE6.md); el resto son placeholders.
La interfaz Tkinter completa sigue disponible con `python run_ui.py`.

Ejecutar:  python run_ui_qt.py
"""

import importlib.util
import sys
import traceback

MSG_INSTALAR = (
    "Falta instalar la dependencia 'PySide6' para ejecutar la interfaz nueva "
    "de Ingroma Fundar.\n\n"
    "Instalala ejecutando en una terminal (cmd o PowerShell), dentro de la "
    "carpeta del proyecto:\n\n"
    "    pip install PySide6\n\n"
    "y luego volvé a ejecutar run_ui_qt.py.\n\n"
    "(Mientras tanto, la interfaz Tkinter completa sigue disponible con "
    "python run_ui.py.)"
)


def _mostrar_error(titulo: str, mensaje: str) -> None:
    print(f"\n{titulo}\n{'-' * len(titulo)}\n{mensaje}\n", file=sys.stderr)
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Presioná Enter para cerrar...")
        except EOFError:
            pass


def principal() -> int:
    if importlib.util.find_spec("PySide6") is None:
        _mostrar_error("Ingroma Fundar (PySide6) - dependencia faltante", MSG_INSTALAR)
        return 1

    try:
        from fundar.ui_pyside.app import main
        return main()
    except Exception:
        _mostrar_error(
            "Ingroma Fundar (PySide6) - error al iniciar",
            "Ocurrió un error inesperado al iniciar la aplicación:\n\n"
            + traceback.format_exc(),
        )
        return 1


if __name__ == "__main__":
    sys.exit(principal())
