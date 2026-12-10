"""Marcado matemático de las memorias. El módulo vive en la base común
(`shared/ingro_brand/memoria/mathmarkup.py`); acá se conserva la ruta de siempre."""

from __future__ import annotations

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[3] / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria.mathmarkup import *  # noqa: E402,F401,F403
from ingro_brand.memoria.mathmarkup import (  # noqa: E402,F401
    frac, parse, sqrt, sub, sup, to_plain, to_runs,
)
