"""Acceso a los assets de marca INGROMA (ícono, isologo, QSS) y helper para
aplicar el tema visual de la plataforma a una QApplication.

Este es el mismo isologo y la misma paleta que ya usa Ingroma Solar; vive acá
para que el shell y el resto de los módulos (a medida que se migren a
PySide6) compartan una única fuente de verdad en vez de copiar archivos."""

from __future__ import annotations

import base64
import logging
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QEvent, QLibraryInfo, QObject, Qt, QTranslator
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDial,
    QSlider,
    QWidget,
)

_ASSETS_DIR = Path(__file__).parent / "assets"
_STYLE_PATH = Path(__file__).parent / "style.qss"

ICON_BLACK = _ASSETS_DIR / "icon-black.webp"
ICON_WHITE = _ASSETS_DIR / "icon-white.webp"
WORDMARK_BLACK = _ASSETS_DIR / "wordmark-black.webp"
WORDMARK_WHITE = _ASSETS_DIR / "wordmark-white.webp"

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    if not ICON_BLACK.exists():
        logger.warning("Asset de marca faltante: %s (se usará un ícono vacío)", ICON_BLACK)
    return QIcon(str(ICON_BLACK))


@lru_cache(maxsize=8)
def wordmark_pixmap(height: int = 28, variant: str = "black") -> QPixmap:
    path = WORDMARK_BLACK if variant == "black" else WORDMARK_WHITE
    if not path.exists():
        logger.warning("Asset de marca faltante: %s (se usará un pixmap vacío)", path)
    pixmap = QPixmap(str(path))
    if pixmap.isNull():
        return pixmap
    return pixmap.scaledToHeight(height, Qt.SmoothTransformation)


@lru_cache(maxsize=2)
def logo_data_uri(variant: str = "black") -> str | None:
    """Devuelve el isologo como data URI, para incrustarlo en membretes de
    reportes HTML que deben quedar autocontenidos. Cacheado: el archivo no
    cambia en tiempo de ejecución y esto puede llamarse una vez por reporte
    generado."""
    path = WORDMARK_BLACK if variant == "black" else WORDMARK_WHITE
    if not path.exists():
        return None
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/webp;base64,{encoded}"


_WHEEL_GUARDED = (QAbstractSpinBox, QComboBox, QSlider, QDial)


class _WheelGuard(QObject):
    """Evita que la rueda del mouse cambie valores (spinboxes, combos,
    sliders) al scrollear la página con el cursor encima de un campo. El
    evento se reenvía al widget padre para que el scroll de la página siga
    funcionando con normalidad."""

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 -- API de Qt
        if event.type() == QEvent.Wheel and isinstance(obj, _WHEEL_GUARDED):
            parent = obj.parentWidget()
            if isinstance(parent, QWidget):
                QApplication.sendEvent(parent, event)
            else:
                event.ignore()
            return True
        return False


def install_wheel_guard(app: QApplication) -> None:
    """Instala el filtro global que bloquea la rueda sobre campos editables.
    Idempotente. Los módulos con su propio QApplication fuera de
    apply_theme pueden llamarlo directamente."""
    if getattr(app, "_ingro_wheel_guard", None) is None:
        guard = _WheelGuard(app)
        app.installEventFilter(guard)
        app._ingro_wheel_guard = guard


def install_spanish(app: QApplication) -> None:
    """Textos propios de Qt en español (botones Sí/No/Cancelar, menú contextual de los campos, diálogos). Solo
    traduce: el formato de los números no cambia. Idempotente."""
    if getattr(app, "_ingro_traductor", None) is None:
        traductor = QTranslator(app)
        if traductor.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(traductor)
        app._ingro_traductor = traductor


def apply_theme(app: QApplication) -> None:
    """Aplica el estilo visual de la plataforma (Fusion + QSS + ícono) a una
    QApplication recién creada. Llamar una sola vez, al arrancar."""
    install_wheel_guard(app)
    install_spanish(app)
    # La marca es de tema claro (el QSS fija sus colores): si el sistema está en modo oscuro, Fusion
    # pintaría los widgets sin estilo con la paleta oscura y quedarían letras oscuras sobre fondo oscuro.
    set_scheme = getattr(app.styleHints(), "setColorScheme", None)  # Qt >= 6.8
    if set_scheme is not None:
        set_scheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    if _STYLE_PATH.exists():
        app.setStyleSheet(_STYLE_PATH.read_text(encoding="utf-8"))
    # Abierta desde una obra del tablero: los diálogos de archivo proponen la carpeta de la obra.
    from ingro_brand import obra_qt
    obra_qt.instalar(app)
