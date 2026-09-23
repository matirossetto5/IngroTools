"""Acceso a los assets de marca INGROMA (ícono, isologo, QSS) y helper para
aplicar el tema visual de la plataforma a una QApplication.

Este es el mismo isologo y la misma paleta que ya usa Ingroma Solar; vive acá
para que el shell y el resto de los módulos (a medida que se migren a
PySide6) compartan una única fuente de verdad en vez de copiar archivos."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication

_ASSETS_DIR = Path(__file__).parent / "assets"
_STYLE_PATH = Path(__file__).parent / "style.qss"

ICON_BLACK = _ASSETS_DIR / "icon-black.webp"
ICON_WHITE = _ASSETS_DIR / "icon-white.webp"
WORDMARK_BLACK = _ASSETS_DIR / "wordmark-black.webp"
WORDMARK_WHITE = _ASSETS_DIR / "wordmark-white.webp"


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    return QIcon(str(ICON_BLACK))


@lru_cache(maxsize=8)
def wordmark_pixmap(height: int = 28, variant: str = "black") -> QPixmap:
    path = WORDMARK_BLACK if variant == "black" else WORDMARK_WHITE
    pixmap = QPixmap(str(path))
    if pixmap.isNull():
        return pixmap
    return pixmap.scaledToHeight(height, Qt.SmoothTransformation)


def logo_data_uri(variant: str = "black") -> str | None:
    """Devuelve el isologo como data URI, para incrustarlo en membretes de
    reportes HTML que deben quedar autocontenidos."""
    path = WORDMARK_BLACK if variant == "black" else WORDMARK_WHITE
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/webp;base64,{encoded}"


def apply_theme(app: QApplication) -> None:
    """Aplica el estilo visual de la plataforma (Fusion + QSS + ícono) a una
    QApplication recién creada. Llamar una sola vez, al arrancar."""
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    if _STYLE_PATH.exists():
        app.setStyleSheet(_STYLE_PATH.read_text(encoding="utf-8"))
