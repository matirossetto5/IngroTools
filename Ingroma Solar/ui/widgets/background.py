"""Descargas en segundo plano: un solo registro de hilos en curso para toda la aplicación.

Destruir un `QThread` que está corriendo aborta el proceso. Por eso los hilos se mantienen vivos acá hasta que terminan
(aunque se cierre el diálogo o la página que los pidió) y, al salir con una descarga todavía en curso, `leave` termina el
proceso sin destruirlos."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QThread

_RUNNING: set[QThread] = set()


def start(thread: QThread) -> None:
    _RUNNING.add(thread)
    thread.finished.connect(lambda: _RUNNING.discard(thread))
    thread.start()


def leave(code: int) -> int:
    """Código de salida de la aplicación. Si queda una descarga en curso no la espera (puede tardar 30 s)."""
    if any(thread.isRunning() for thread in _RUNNING):
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:  # con pythonw no hay consola
                stream.flush()
        os._exit(code)
    return code
