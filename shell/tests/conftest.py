import os
import sys
from pathlib import Path

_SHELL = Path(__file__).resolve().parent.parent
for ruta in (_SHELL, _SHELL.parent / "shared"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
