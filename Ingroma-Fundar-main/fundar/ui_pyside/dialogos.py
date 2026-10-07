"""Diálogos compartidos por las pantallas de la interfaz PySide6: manejo de la
dependencia opcional `python-docx` al exportar a Word (versión Qt de
`fundar/ui/dialogos.py`)."""

from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QMessageBox, QWidget

from ..ui import controlador as ctrl


def exportar_docx_con_autoinstall(
    parent: QWidget | None, generar: Callable[[], None], *, exito: Callable[[], None],
) -> bool:
    """Ejecuta `generar()` (que produce el .docx) manejando la ausencia de `python-docx`.

    1. Intenta generar; si sale bien llama `exito()`.
    2. Si falta `python-docx`, ofrece instalarlo en el intérprete actual y, si el
       usuario acepta y funciona, reintenta una sola vez.
    3. Cualquier otro error se muestra en un cuadro de error.
    Devuelve True si el documento quedó generado."""
    try:
        generar()
    except ModuleNotFoundError:
        pass                                   # falta python-docx: se maneja abajo
    except Exception as exc:  # noqa: BLE001 -- se informa al usuario
        QMessageBox.critical(parent, "Word", f"No se pudo generar el documento Word:\n{exc}")
        return False
    else:
        exito()
        return True

    respuesta = QMessageBox.question(
        parent, "Word",
        ctrl.mensaje_falta_docx() + "\n\n¿Querés que lo instale automáticamente ahora?")
    if respuesta != QMessageBox.Yes:
        return False
    ok, salida = ctrl.instalar_docx()
    if not ok:
        QMessageBox.critical(
            parent, "Word",
            "No se pudo instalar 'python-docx' automáticamente:\n\n" + salida
            + "\n\nProbá instalarlo a mano con:\n\n    " + ctrl.comando_instalar_docx())
        return False
    try:
        generar()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(
            parent, "Word",
            f"'python-docx' quedó instalado, pero no se pudo generar el documento:\n{exc}")
        return False
    exito()
    return True
