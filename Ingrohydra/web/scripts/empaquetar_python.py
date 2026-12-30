"""Empaqueta el código de cálculo de Ingrohydra (y el motor común de memorias, sin Qt) en
public/py/ingrohydra.zip, que el navegador descomprime dentro de Pyodide. Es el MISMO código de escritorio:
no hay una segunda copia de las fórmulas."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
HYDRA = WEB.parent
sys.path.insert(0, str(HYDRA.parent / "shared" / "web"))

from empaquetar import empaquetar, motor_memorias  # noqa: E402


def archivos():
    for ruta in sorted((HYDRA / "ingrohydra").rglob("*.py")):
        yield ruta, ruta.relative_to(HYDRA)
    yield from motor_memorias()


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "ingrohydra.zip", archivos()))
