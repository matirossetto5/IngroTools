"""El documento PDF de las memorias vive ahora en la base común (`shared/ingro_brand/memoria`), así todas las
herramientas INGROMA comparten carátula, índice, membrete y pie. Este módulo conserva los nombres de siempre."""

from __future__ import annotations

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria.documento_pdf import *  # noqa: E402,F401,F403
from ingro_brand.memoria.documento_pdf import (  # noqa: E402,F401
    MARGEN_LATERAL_MM, DatosProyecto, Documento, _ajustar,
)
