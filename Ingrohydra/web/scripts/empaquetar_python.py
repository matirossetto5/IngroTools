"""Empaqueta el código de cálculo de Ingrohydra (y el motor común de memorias, sin Qt ni matplotlib) en
public/py/ingrohydra.zip, que el navegador descomprime dentro de Pyodide. Es el MISMO código de escritorio:
no hay una segunda copia de las fórmulas."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
HYDRA = WEB.parent
SHARED = HYDRA.parent / "shared"
SALIDA = WEB / "public" / "py" / "ingrohydra.zip"


def archivos():
    for ruta in sorted((HYDRA / "ingrohydra").rglob("*.py")):
        yield ruta, ruta.relative_to(HYDRA)
    yield SHARED / "ingro_brand" / "__init__.py", Path("ingro_brand/__init__.py")
    for ruta in sorted((SHARED / "ingro_brand" / "memoria").glob("*.py")):
        yield ruta, Path("ingro_brand/memoria") / ruta.name


def main() -> int:
    if not (SHARED / "ingro_brand").is_dir():
        print("No se encuentra shared/ingro_brand", file=sys.stderr)
        return 1
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SALIDA, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, nombre in archivos():
            z.write(ruta, nombre.as_posix())
    print(f"{SALIDA.relative_to(WEB)}: {SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
