"""Memoria de Entrepisos por el motor común de memorias de la plataforma (`shared/ingro_brand/memoria`).

La interfaz web (`utils/memoria.ts`) entrega la memoria del sistema activo como JSON neutro; acá se la convierte a
`Memoria` y el motor común saca PDF, Word y texto con el mismo membrete, carátula, índice y pie que el resto de las
herramientas. Sin Qt: se puede usar y probar sin interfaz.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

_SHARED = Path(__file__).resolve().parent.parent / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

APP = "INGROMA Entrepisos"
_TIPOS = {"titulo", "seccion", "sub", "texto", "dato", "nota", "ok", "nok", "sep", "tabla", "figura"}
ALCANCE = (("Responsabilidad", ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad "
                                "profesional del diseño quedan a cargo del profesional actuante.",)),)


def _pares(valor) -> list[tuple[str, str]]:
    return [(str(k), str(v)) for k, v in (valor or [])]


def _imagen_de_archivo(relativa: str, carpeta: Path | None):
    """Imagen de catálogo (webp/png) de `www/` como arreglo RGBA; None si no está o no se puede leer."""
    if carpeta is None:
        return None
    ruta = (carpeta / relativa).resolve()
    if carpeta.resolve() not in ruta.parents or not ruta.is_file():     # nunca fuera de www/
        return None
    try:
        import numpy as np
        from PIL import Image
        with Image.open(ruta) as im:
            return np.asarray(im.convert("RGBA")).copy()
    except (OSError, ValueError, ImportError):
        return None


def _bloque(d: dict, rasterizar: Callable[[str], object] | None, carpeta: Path | None) -> Bloque | None:
    tipo = d.get("tipo")
    if tipo not in _TIPOS:
        raise ValueError(f"Tipo de bloque desconocido en la memoria: {tipo!r}")
    if tipo == "figura":
        if d.get("png"):                                       # ya dibujada por la página (versión web)
            from ingro_brand.memoria import web
            imagen = web.imagen(d["png"])
        elif d.get("svg"):
            imagen = rasterizar(d["svg"]) if rasterizar is not None else None
        else:
            imagen = _imagen_de_archivo(str(d.get("archivo") or ""), carpeta)
        return Bloque("figura", str(d.get("texto") or ""), imagen) if imagen is not None else None
    if tipo == "tabla":
        filas = tuple(tuple(str(c) for c in fila) for fila in d.get("filas") or ())
        if not filas:
            return Bloque("sep")
        estilos = tuple(d.get("estilos") or ()) or ("",) * len(filas)
        return Bloque("tabla", str(d.get("texto") or ""), filas=filas, estilos=estilos)
    return Bloque(tipo, str(d.get("texto") or ""))


def memoria_desde_json(texto: str, rasterizar: Callable[[str], object] | None = None,
                       carpeta_imagenes: Path | None = None) -> Memoria:
    """`Memoria` a partir del JSON de `MemoriaNeutra` (ver `utils/memoria.ts`). Las figuras necesitan
    `rasterizar(svg) -> ndarray RGBA` (esquemas, con Qt) y `carpeta_imagenes` (`www/`, detalles de catálogo);
    sin ellos se omiten."""
    datos = json.loads(texto)
    if not isinstance(datos, dict) or datos.get("app") != APP:
        raise ValueError("La página no entregó una memoria de INGROMA Entrepisos.")
    p = datos.get("proyecto") or {}
    calculista = " — Mat. ".join(x for x in (p.get("profesional", "").strip(), p.get("matricula", "").strip()) if x)
    return Memoria(
        titulo=datos.get("titulo", "Memoria de cálculo"),
        subtitulo=datos.get("subtitulo", ""),
        producto=datos.get("producto", APP),
        bloques=[b for b in (_bloque(x, rasterizar, carpeta_imagenes) for x in datos.get("bloques", [])) if b is not None],
        datos=_pares(datos.get("datos")),
        resultados=_pares(datos.get("resultados")),
        proyecto=DatosProyecto(obra=p.get("obra", ""), comitente=p.get("comitente", ""),
                               ubicacion=p.get("ubicacion", ""), calculista=calculista,
                               revision=p.get("revision", "").strip() or "0"),
        alcance=ALCANCE,
    )


def exportar(formato: str, texto: str) -> str:
    """Versión web (Pyodide): la memoria en PDF o Word. `texto` es el JSON de `MemoriaNeutra` con cada figura en `png`."""
    from ingro_brand.memoria import web
    return web.exportar(lambda: memoria_desde_json(texto), formato)
