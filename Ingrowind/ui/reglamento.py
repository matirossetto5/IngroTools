"""Acceso al PDF del reglamento CIRSOC 102-25: páginas del mapa de viento y visor de páginas.

El PDF no viene en el repositorio (`Reglamento-CIRSOC-102-25.pdf`, junto a `main.py`); se
extrae SOLO la página pedida como imagen para no buscarla entre las ~290 páginas."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .citas import Cita

RUTA_REGLAMENTO = Path(__file__).resolve().parent.parent / "Reglamento-CIRSOC-102-25.pdf"


def _pymupdf():
    """PyMuPDF. El nombre actual del módulo es `pymupdf`; `fitz` es el alias viejo, que
    avisa con un FutureWarning y se va a retirar, así que solo se usa si no hay otro."""
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        import fitz
        return fitz

# Página física del PDF (no la paginación impresa «Cap.1-N»), verificada renderizando cada
# página e inspeccionando el pie de figura (Art. 1.5.1: Cat. II -> Fig. 1.5-1A, III/IV ->
# 1.5-1B, I -> 1.5-1C; tabla de ciudades -> Fig. 1.5-1D).
PAGINA_MAPA_POR_RIESGO = {"I": 40, "II": 38, "III": 39, "IV": 39}
PAGINA_TABLA_CIUDADES = 41


def pagina_mapa(ciudad_personalizada: bool, categoria_riesgo: str) -> int:
    return PAGINA_MAPA_POR_RIESGO[categoria_riesgo] if ciudad_personalizada else PAGINA_TABLA_CIUDADES


def _ruta(ruta: Path | None) -> Path:
    """`RUTA_REGLAMENTO` se lee en cada llamada (no como valor por defecto fijado al importar), así una ruta
    reemplazada después —en los tests o desde la configuración— vale para todas las funciones."""
    return Path(ruta) if ruta is not None else RUTA_REGLAMENTO


def renderizar_pagina(pagina: int, dpi: int = 150, ruta: Path | None = None) -> bytes:
    """PNG de la página `pagina` (1-based). Levanta FileNotFoundError si falta el PDF."""
    ruta = _ruta(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No está el archivo:\n{ruta}")
    doc = _pymupdf().open(ruta)
    try:
        return doc[pagina - 1].get_pixmap(dpi=dpi).tobytes("png")
    finally:
        doc.close()


# --------------------------------------------------------------------------- páginas de las citas
ARCHIVO_PAGINAS = Path(__file__).resolve().parent / "paginas_reglamento.json"
ARCHIVO_INDICE = Path.home() / ".ingrowind" / "indice_reglamento.json"

_HOJA_DE_RUTA = re.compile(r"\.{4,}|(?:\.\s){4,}")           # «Figura 5.3-1 ........ 166»: línea del índice general
_RE_FIG = re.compile(r"^\s*Fig(?:ura)?s?\.?\s+(\d+\.\d+-\d+[A-Z]?)\b")
_RE_TABLA = re.compile(r"^\s*Tabla\s+(C\s?)?(\d+\.\d+-\d+)\b")
_RE_ART = re.compile(r"^\s*([1-6](?:\.\d+)+)\s+[A-ZÁÉÍÓÚÑ]")


def semillas(ruta: Path = ARCHIVO_PAGINAS) -> dict[str, int]:
    """Páginas verificadas a mano (prioridad máxima). Un archivo ausente o roto equivale a ninguna."""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: int(v) for k, v in datos.items() if not k.startswith("_") and isinstance(v, int)}


def indexar_paginas(textos: list[str]) -> dict[str, int]:
    """Índice «cita -> página (1-based)» a partir del texto de cada página del PDF.

    Una cita se ubica en la PRIMERA página donde aparece al comienzo de una línea (epígrafe de figura o tabla,
    título de artículo), ignorando las líneas del índice general (con puntos guía). Es una heurística: si el
    epígrafe es una imagen sin texto, la figura queda sin ubicar y conviene cargarla en `paginas_reglamento.json`."""
    indice: dict[str, int] = {}
    for n, texto in enumerate(textos, 1):
        for linea in texto.splitlines():
            if _HOJA_DE_RUTA.search(linea):
                continue
            if m := _RE_FIG.match(linea):
                indice.setdefault(f"fig:{m.group(1)}", n)
            elif m := _RE_TABLA.match(linea):
                indice.setdefault(f"tabla:{(m.group(1) or '').strip()}{m.group(2)}", n)
            elif m := _RE_ART.match(linea):
                indice.setdefault(f"art:{m.group(1)}", n)
    return indice


def _firma(ruta: Path) -> list[int]:
    st = ruta.stat()
    return [st.st_size, int(st.st_mtime)]


def construir_indice(ruta: Path | None = None, cache: Path | None = ARCHIVO_INDICE) -> dict[str, int]:
    """Lee el PDF una vez y guarda el índice en `cache` (se rehace si el PDF cambia)."""
    ruta = _ruta(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No está el archivo:\n{ruta}")
    firma = _firma(ruta)
    if cache is not None:
        try:
            guardado = json.loads(cache.read_text(encoding="utf-8"))
            if guardado.get("firma") == firma:
                return guardado["indice"]
        except (OSError, ValueError, KeyError):
            pass
    doc = _pymupdf().open(ruta)
    try:
        indice = indexar_paginas([pagina.get_text() for pagina in doc])
    finally:
        doc.close()
    if cache is not None:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"firma": firma, "indice": indice}), encoding="utf-8")
        except OSError:
            pass                                # sin permisos de escritura: se sigue sin caché
    return indice


_INDICE_EN_MEMORIA: dict[Path, dict[str, int]] = {}


def pagina_de_cita(cita: Cita, ruta: Path | None = None) -> int | None:
    """Página física del PDF donde está la cita, o None si no se pudo ubicar.
    Orden: páginas verificadas a mano > índice automático del PDF. Levanta FileNotFoundError si falta el PDF
    y la cita no está entre las verificadas."""
    fija = semillas().get(cita.clave)
    if fija is not None:
        return fija
    clave = ruta = _ruta(ruta)
    if clave not in _INDICE_EN_MEMORIA:
        # un índice por PDF: antes el primero que se leía valía para cualquier otra ruta
        _INDICE_EN_MEMORIA[clave] = construir_indice(ruta)
    return _INDICE_EN_MEMORIA[clave].get(cita.clave)


def olvidar_indice() -> None:
    """Descarta el índice en memoria (para releerlo, p. ej. tras reemplazar el PDF)."""
    _INDICE_EN_MEMORIA.clear()


def total_paginas(ruta: Path | None = None) -> int:
    ruta = _ruta(ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"No está el archivo:\n{ruta}")
    doc = _pymupdf().open(ruta)
    try:
        return doc.page_count
    finally:
        doc.close()
