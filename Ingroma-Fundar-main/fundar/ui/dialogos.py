"""Diálogos compartidos por las pantallas de la interfaz (Tkinter).

Aislado en su propio módulo para no duplicar el manejo del error de
`python-docx` en las tres pantallas que exportan a Word (`app.py`,
`app_combinada.py`, `proyectos.py`). Importa Tkinter de forma perezosa dentro
de las funciones, para que el módulo se pueda importar en entornos sin display
(por ejemplo, en los tests del controlador).
"""

from __future__ import annotations

from typing import Callable

from . import controlador as ctrl


def exportar_docx_con_autoinstall(
    generar: Callable[[], None],
    *,
    exito: Callable[[], None],
    parent=None,
) -> None:
    """Ejecuta `generar()` (que produce el .docx) manejando la ausencia de
    `python-docx`.

    Flujo:
      1. Intenta generar el documento. Si sale bien, llama `exito()`.
      2. Si falta `python-docx` (`ModuleNotFoundError`), ofrece instalarlo en el
         intérprete actual y, si el usuario acepta y la instalación funciona,
         reintenta la generación una vez.
      3. Cualquier otro error se muestra en un cuadro de error.

    `parent` es la ventana Tk sobre la que centrar los diálogos (opcional).
    """
    from tkinter import messagebox

    kw = {"parent": parent} if parent is not None else {}

    try:
        generar()
    except ModuleNotFoundError:
        pass  # Falta python-docx: se maneja abajo.
    except Exception as exc:
        messagebox.showerror(
            "Word", f"No se pudo generar el documento Word:\n{exc}", **kw
        )
        return
    else:
        exito()
        return

    # --- python-docx no está instalado -----------------------------------
    if not messagebox.askyesno(
        "Word",
        ctrl.mensaje_falta_docx()
        + "\n\n¿Querés que lo instale automáticamente ahora?",
        **kw,
    ):
        return

    ok, salida = ctrl.instalar_docx()
    if not ok:
        messagebox.showerror(
            "Word",
            "No se pudo instalar 'python-docx' automáticamente:\n\n"
            + salida
            + "\n\nProbá instalarlo a mano con:\n\n    "
            + ctrl.comando_instalar_docx(),
            **kw,
        )
        return

    # Instalado correctamente: reintentar la generación una sola vez.
    try:
        generar()
    except Exception as exc:
        messagebox.showerror(
            "Word",
            "'python-docx' quedó instalado, pero no se pudo generar el "
            f"documento:\n{exc}",
            **kw,
        )
        return
    exito()
