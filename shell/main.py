"""Lanzador de la plataforma INGROMA (tablero de módulos).

Ejecutar desde cualquier lado con:
    python shell/main.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_SHELL_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SHELL_DIR.parent
for path in (_SHELL_DIR, _ROOT_DIR / "shared"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ingro_shell.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
