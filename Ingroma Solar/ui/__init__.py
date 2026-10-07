"""Interfaz de escritorio de Ingroma Solar.

La marca (ícono, isologo, QSS, FlowLayout) vive en `shared/ingro_brand`, común
a toda la plataforma INGROMA. Corriendo desde el repo, esa carpeta se agrega al
`sys.path`; empaquetado (PyInstaller) ya viene incluida en el bundle."""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    _SHARED_DIR = Path(__file__).resolve().parent.parent.parent / "shared"
    if _SHARED_DIR.is_dir() and str(_SHARED_DIR) not in sys.path:
        sys.path.insert(0, str(_SHARED_DIR))
