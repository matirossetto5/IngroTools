"""Empaqueta el código de cálculo de Fundar en public/py/fundar.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO código de escritorio (`fundar/core`, `fundar/calculo`, `fundar/controlador.py` y el informe
`fundar/reporte/informe.py`) más el puente `web_api.py`: no hay una segunda copia de las fórmulas. También van los
esquemas (`fundar/reporte/esquemas.py` y `dibujo3d.py`), que el navegador dibuja con matplotlib recién cuando se piden, y
la memoria en PDF y Word (`fundar/reporte/comun.py` con el motor común).
Quedan afuera los tests, la interfaz Qt, la grilla y el plano."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
FUNDAR = WEB.parent
sys.path.insert(0, str(FUNDAR.parent / "shared" / "web"))

from empaquetar import empaquetar, motor_memorias  # noqa: E402

SUELTOS = ["web_api.py", "fundar/__init__.py", "fundar/controlador.py", "fundar/reporte/__init__.py",
           "fundar/reporte/informe.py", "fundar/reporte/esquemas.py", "fundar/reporte/dibujo3d.py",
           "fundar/reporte/escena3d.py",
           "fundar/reporte/comun.py"]


def archivos():
    for nombre in SUELTOS:
        yield FUNDAR / nombre, Path(nombre)
    for sub in ("core", "calculo"):
        for ruta in sorted((FUNDAR / "fundar" / sub).rglob("*.py")):
            yield ruta, ruta.relative_to(FUNDAR)
    yield from motor_memorias()


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "fundar.zip", archivos(),
                                # El plano y la carpeta de la obra (varias fundaciones) son solo del escritorio.
                                a_proposito=["fundar.reporte.grilla", "ingro_brand.obras"]))
