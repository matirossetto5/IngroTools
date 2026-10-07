"""Acceso a los assets de marca de Ingroma Solar (ícono e isologo), para
usarlos como ícono de la app y membrete de los reportes técnicos.

Los assets viven en `shared/ingro_brand` (marca común de la plataforma
INGROMA); este módulo solo los re-exporta para no tocar a quienes ya
importan `ui.branding`."""

from __future__ import annotations

from ingro_brand.theme import (  # noqa: F401
    ICON_BLACK,
    ICON_WHITE,
    WORDMARK_BLACK,
    WORDMARK_WHITE,
    app_icon,
    logo_data_uri,
    wordmark_pixmap,
)
