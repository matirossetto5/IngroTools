"""Acceso al PDF del reglamento CIRSOC 102-25: páginas del mapa de viento y visor de páginas.

El PDF no viene en el repositorio (`Reglamento-CIRSOC-102-25.pdf`, junto a `main.py`); se
extrae SOLO la página pedida como imagen para no buscarla entre las ~290 páginas."""

from __future__ import annotations

from pathlib import Path

RUTA_REGLAMENTO = Path(__file__).resolve().parent.parent / "Reglamento-CIRSOC-102-25.pdf"

# Página física del PDF (no la paginación impresa «Cap.1-N»), verificada renderizando cada
# página e inspeccionando el pie de figura (Art. 1.5.1: Cat. II -> Fig. 1.5-1A, III/IV ->
# 1.5-1B, I -> 1.5-1C; tabla de ciudades -> Fig. 1.5-1D).
PAGINA_MAPA_POR_RIESGO = {"I": 40, "II": 38, "III": 39, "IV": 39}
PAGINA_TABLA_CIUDADES = 41


def pagina_mapa(ciudad_personalizada: bool, categoria_riesgo: str) -> int:
    return PAGINA_MAPA_POR_RIESGO[categoria_riesgo] if ciudad_personalizada else PAGINA_TABLA_CIUDADES


def renderizar_pagina(pagina: int, dpi: int = 150, ruta: Path = RUTA_REGLAMENTO) -> bytes:
    """PNG de la página `pagina` (1-based). Levanta FileNotFoundError si falta el PDF."""
    if not ruta.exists():
        raise FileNotFoundError(f"No está el archivo:\n{ruta}")
    import fitz  # PyMuPDF
    doc = fitz.open(ruta)
    try:
        return doc[pagina - 1].get_pixmap(dpi=dpi).tobytes("png")
    finally:
        doc.close()
