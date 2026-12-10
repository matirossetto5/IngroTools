"""Word (.docx) de las memorias de Fundar: lo arma el motor común de la plataforma (ver `comun.py`).
Se conserva el módulo para los imports de siempre (`from ..reporte.memoria_docx import memoria_docx`)."""

from __future__ import annotations

from .memoria import memoria_docx, memoria_docx_combinada, memoria_docx_proyecto

__all__ = ["memoria_docx", "memoria_docx_combinada", "memoria_docx_proyecto"]
