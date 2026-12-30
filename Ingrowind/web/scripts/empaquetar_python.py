"""Empaqueta el código de cálculo de Ingrowind en public/py/ingrowind.zip, que el navegador descomprime dentro de
Pyodide. Es el MISMO código de escritorio (núcleo `viento102`, ejecutores `gui/ejecutar_*.py`, memoria guiada
`ui/widgets/memoria_html.py`), las escenas 3D y los esquemas de `reportes/` más el puente `web_api.py`: no hay una
segunda copia de las fórmulas ni de los dibujos. Quedan afuera los tests y todo lo que usa Qt (matplotlib, que usan
los esquemas y la memoria en PDF y Word, lo carga el navegador recién cuando se pide uno)."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
WIND = WEB.parent
sys.path.insert(0, str(WIND.parent / "shared" / "web"))

from empaquetar import empaquetar, motor_memorias  # noqa: E402

SUELTOS = ["web_api.py", "gui/__init__.py", "gui/numeros.py", "reportes/__init__.py", "reportes/unidades.py",
           "reportes/escena_3d.py", "reportes/escenas_tipologias.py", "reportes/visual_edificio.py",
           "reportes/mapa_zonas_cr.py", "reportes/esquemas.py", "reportes/documento_pdf.py",
           "reportes/memoria_pdf.py", "reportes/memoria_comun.py", "ui/__init__.py",
           "ui/citas.py", "ui/widgets/__init__.py", "ui/widgets/memoria_html.py"]


def archivos():
    for nombre in SUELTOS:
        yield WIND / nombre, Path(nombre)
    for ruta in sorted((WIND / "gui").glob("ejecutar_*.py")):
        yield ruta, ruta.relative_to(WIND)
    for ruta in sorted((WIND / "viento102").rglob("*.py")):
        if "tests" not in ruta.relative_to(WIND).parts:
            yield ruta, ruta.relative_to(WIND)
    yield from motor_memorias()


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "ingrowind.zip", archivos()))
