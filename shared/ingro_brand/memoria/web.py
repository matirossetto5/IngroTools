"""Exportar la memoria a PDF o Word desde la versión web: el mismo motor del escritorio, corriendo en el navegador.

Lo usa la función `exportar` del puente (`web_api.py`) de cada herramienta. Las imágenes que el navegador ya dibujó (SVG,
vistas 3D) llegan como PNG en base64 y el archivo sale igual, dentro de un JSON.
"""

from __future__ import annotations

import base64
import io
import json
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from ingro_brand.memoria import DatosProyecto, Memoria, exportar_docx, exportar_pdf

_EXPORTADORES = {"pdf": exportar_pdf, "docx": exportar_docx}


def proyecto(ident: Mapping[str, str] | None) -> DatosProyecto:
    """Carátula a partir de los «Datos de la obra» de la página (`shared/web/obra.tsx`)."""
    d = {k: str(v).strip() for k, v in (ident or {}).items()}
    return DatosProyecto(obra=d.get("Obra", ""), comitente=d.get("Comitente", ""), ubicacion=d.get("Ubicación", ""),
                         calculista=d.get("Profesional", ""), revision=d.get("Revisión") or "0")


def imagen(png_base64: str):
    """PNG en base64 (con o sin el prefijo `data:`) -> arreglo RGBA para un bloque `figura`."""
    import numpy as np
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(png_base64.rpartition(",")[2]))).convert("RGBA"))


def exportar(armar: Callable[[], Memoria], formato: str) -> str:
    """JSON `{ok, base64}` con el archivo («pdf» o «docx»), o `{ok: False, error}` si los datos no permiten armarlo."""
    try:
        escribir = _EXPORTADORES[formato]
        memoria = armar()
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / f"memoria.{formato}"
            escribir(memoria, str(ruta))
            contenido = ruta.read_bytes()
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError) as exc:
        error = str(exc) if isinstance(exc, ValueError) else f"No se pudo armar la memoria: {exc}"
        return json.dumps({"ok": False, "error": error}, ensure_ascii=False)
    return json.dumps({"ok": True, "base64": base64.b64encode(contenido).decode("ascii")})
