"""Acceso al PDF del CIRSOC 102-25 para mostrar el mapa de viento (Art. 1.5.1).

El PDF no viene en el repo: se busca junto a la carpeta de Ingrowind. PyMuPDF se importa
recién al usar la función, así que la interfaz abre aunque no esté instalado."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QImage

RUTA_REGLAMENTO = Path(__file__).resolve().parent.parent / "Reglamento-CIRSOC-102-25.pdf"

# Página física del PDF (no la paginación impresa "Cap.1-N"), verificada renderizando cada
# página e inspeccionando el pie de figura: Cat. II -> Fig. 1.5-1A, III/IV -> 1.5-1B,
# I -> 1.5-1C; la tabla de ciudades es la Fig. 1.5-1D.
PAGINA_MAPA_POR_RIESGO = {"I": 40, "II": 38, "III": 39, "IV": 39}
PAGINA_TABLA_CIUDADES = 41


class ReglamentoNoDisponible(Exception):
    """Falta el PDF o PyMuPDF; el mensaje es apto para mostrar al usuario."""


def pagina_de_mapa(ciudad: str, categoria_riesgo: str) -> int:
    """Con ciudad elegida corresponde la tabla de la Fig. 1.5-1D; si no, el mapa del riesgo."""
    if ciudad != "(Personalizado)":
        return PAGINA_TABLA_CIUDADES
    return PAGINA_MAPA_POR_RIESGO[categoria_riesgo]


def renderizar_pagina(pagina: int, dpi: int = 150) -> QImage:
    if not RUTA_REGLAMENTO.exists():
        raise ReglamentoNoDisponible(f"No está el archivo:\n{RUTA_REGLAMENTO}")
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise ReglamentoNoDisponible(
            "Falta PyMuPDF para leer el reglamento:  python -m pip install PyMuPDF") from None
    try:
        doc = fitz.open(RUTA_REGLAMENTO)
        try:
            pix = doc[pagina - 1].get_pixmap(dpi=dpi)
            imagen = QImage(pix.samples, pix.width, pix.height, pix.stride,
                            QImage.Format_RGB888 if pix.n == 3 else QImage.Format_RGBA8888)
            return imagen.copy()               # desacopla del buffer de PyMuPDF
        finally:
            doc.close()
    except Exception as exc:  # noqa: BLE001 -- cualquier falla de lectura se informa igual
        raise ReglamentoNoDisponible(f"No se pudo leer el PDF:\n{exc}") from exc
