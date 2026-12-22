"""Empaqueta el código de cálculo de Fundar en public/py/fundar.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO código de escritorio (`fundar/core`, `fundar/calculo`, `fundar/controlador.py` y el informe
`fundar/reporte/informe.py`) más el puente `web_api.py`: no hay una segunda copia de las fórmulas. También van los
esquemas (`fundar/reporte/esquemas.py` y `dibujo3d.py`), que el navegador dibuja con matplotlib recién cuando se piden.
Quedan afuera los tests, la interfaz Qt, la grilla y el plano."""

from __future__ import annotations

import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
FUNDAR = WEB.parent
SALIDA = WEB / "public" / "py" / "fundar.zip"
SUELTOS = ["web_api.py", "fundar/__init__.py", "fundar/controlador.py", "fundar/reporte/__init__.py",
           "fundar/reporte/informe.py", "fundar/reporte/esquemas.py", "fundar/reporte/dibujo3d.py"]


def archivos():
    for nombre in SUELTOS:
        yield FUNDAR / nombre
    for sub in ("core", "calculo"):
        yield from sorted((FUNDAR / "fundar" / sub).rglob("*.py"))


def main() -> int:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SALIDA, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in archivos():
            z.write(ruta, ruta.relative_to(FUNDAR).as_posix())
    print(f"{SALIDA.relative_to(WEB)}: {SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
