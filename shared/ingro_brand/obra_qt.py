"""Lado Qt de las obras (ver `ingro_brand.obras`): lo instala `apply_theme` al arrancar cada herramienta.

Si la herramienta se abrió desde una obra del tablero, los diálogos de archivo de Qt proponen la carpeta de la
herramienta dentro de la obra (cuando la herramienta solo sugiere un nombre de archivo, o nada), y el nombre de la obra
se ve en el título de las ventanas. Sin obra no cambia nada."""

from __future__ import annotations

import functools

from PySide6.QtWidgets import QApplication, QFileDialog

from ingro_brand import obras

_METODOS = ("getSaveFileName", "getOpenFileName", "getOpenFileNames", "getExistingDirectory")


def _con_carpeta(original, carpeta):
    @functools.wraps(original)
    def envoltura(*args, **kwargs):
        args = list(args)
        if len(args) >= 3:
            args[2] = obras.resolver_ruta_inicial(args[2], carpeta)
        elif "dir" in kwargs:
            kwargs["dir"] = obras.resolver_ruta_inicial(kwargs["dir"], carpeta)
        else:
            args += [None, ""][len(args):]   # parent y caption por defecto
            args.append(obras.resolver_ruta_inicial("", carpeta))
        return original(*args, **kwargs)
    envoltura._ingro_obra = True  # type: ignore[attr-defined]
    return envoltura


def instalar(app: QApplication) -> obras.Obra | None:
    """Engancha la obra activa (si la hay) a esta aplicación. Devuelve la obra o None."""
    obra = obras.obra_activa()
    carpeta = obras.carpeta_activa() if obra is not None else None
    if obra is None or carpeta is None:
        return None
    for nombre in _METODOS:
        actual = getattr(QFileDialog, nombre)
        if not getattr(actual, "_ingro_obra", False):
            setattr(QFileDialog, nombre, staticmethod(_con_carpeta(actual, carpeta)))
    app.setApplicationDisplayName(f"Obra: {obra.nombre}")
    return obra
