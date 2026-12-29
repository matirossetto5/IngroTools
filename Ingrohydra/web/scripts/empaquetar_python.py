"""Empaqueta el código de cálculo de Ingrohydra (y el motor común de memorias, sin Qt ni matplotlib) en
public/py/ingrohydra.zip, que el navegador descomprime dentro de Pyodide. Es el MISMO código de escritorio:
no hay una segunda copia de las fórmulas."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
HYDRA = WEB.parent
SHARED = HYDRA.parent / "shared"
sys.path.insert(0, str(SHARED / "web"))

from empaquetar import empaquetar  # noqa: E402


def archivos():
    for ruta in sorted((HYDRA / "ingrohydra").rglob("*.py")):
        yield ruta, ruta.relative_to(HYDRA)
    yield SHARED / "ingro_brand" / "__init__.py", Path("ingro_brand/__init__.py")
    for ruta in sorted((SHARED / "ingro_brand" / "memoria").glob("*.py")):
        yield ruta, Path("ingro_brand/memoria") / ruta.name


if __name__ == "__main__":
    # `ingro_brand.theme` es la marca en Qt: solo la usa el escritorio.
    raise SystemExit(empaquetar(WEB / "public" / "py" / "ingrohydra.zip", archivos(), a_proposito=["ingro_brand.theme"]))
