"""
IngroCZ — Cálculo y verificación de correas C y Z conformadas en frío
según CIRSOC 303-2009.

Autor del proyecto: Matías Rossetto (INGROMA).
Regla no negociable: solo se implementan verificaciones exigidas por CIRSOC
303 (el método vinculante de ancho efectivo, Cap. B y C); no se incluye
ningún método complementario ajeno al reglamento argentino.
"""

import sys as _sys
from pathlib import Path as _Path

# Memorias, marca e interfaz comunes de la plataforma (shared/ingro_brand); empaquetado ya viene incluida.
if not getattr(_sys, "frozen", False):
    _SHARED = _Path(__file__).resolve().parent.parent.parent / "shared"
    if _SHARED.is_dir() and str(_SHARED) not in _sys.path:
        _sys.path.insert(0, str(_SHARED))
