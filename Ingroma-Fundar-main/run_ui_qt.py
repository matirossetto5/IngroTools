"""Lanzador de la interfaz de escritorio nueva (PySide6) de Ingroma Fundar.

Abre la pantalla de proyectos (crear/abrir un proyecto y, dentro de él, agregar y calcular
sus fundaciones). La interfaz Tkinter anterior se retiró; ver ESTADO_MIGRACION_PYSIDE6.md.

Ejecutar:  python run_ui_qt.py   (o el alias  python run_ui.py)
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
    "y luego volvé a ejecutar run_ui_qt.py."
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
