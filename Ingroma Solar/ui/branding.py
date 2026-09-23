"""Acceso a los assets de marca de Ingroma Solar (ícono e isologo), para
usarlos como ícono de la app y membrete de los reportes técnicos."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

_BRANDING_DIR = Path(__file__).parent / "resources" / "branding"

ICON_BLACK = _BRANDING_DIR / "icon-black.webp"
ICON_WHITE = _BRANDING_DIR / "icon-white.webp"
WORDMARK_BLACK = _BRANDING_DIR / "wordmark-black.webp"
WORDMARK_WHITE = _BRANDING_DIR / "wordmark-white.webp"


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    return QIcon(str(ICON_BLACK))


@lru_cache(maxsize=1)
def wordmark_pixmap(height: int = 28) -> QPixmap:
    pixmap = QPixmap(str(WORDMARK_BLACK))
    if pixmap.isNull():
        return pixmap
    return pixmap.scaledToHeight(height, Qt.SmoothTransformation)


def logo_data_uri(variant: str = "black") -> str | None:
    """Devuelve el isologo (ícono + nombre) como data URI, para incrustarlo
    en el membrete de la memoria técnica HTML (que debe quedar autocontenida)."""
    path = WORDMARK_BLACK if variant == "black" else WORDMARK_WHITE
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/webp;base64,{encoded}"
