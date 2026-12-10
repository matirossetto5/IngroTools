"""Exportación de las memorias a Word (.docx).

Conserva la API de siempre (`exportar(memorias, ruta)`, `DISPONIBLE`), pero el documento lo arma el motor común
de la plataforma (`shared/ingro_brand/memoria`): mismo formato que en las demás herramientas INGROMA.
`python-docx` es opcional: si falta, `exportar` lanza un error con el comando de instalación.
"""

from __future__ import annotations

from . import comun
from ingro_brand.memoria import docx_

DISPONIBLE = docx_.DISPONIBLE


def exportar(memorias: list[tuple[str, list[tuple[str, str]]]], ruta: str,
             identificacion: dict[str, str] | None = None) -> str:
    """Escribe una o varias memorias (nombre, segmentos) en un .docx y devuelve la ruta."""
    return docx_.exportar_docx(comun.memoria_completa(memorias, identificacion), ruta)
