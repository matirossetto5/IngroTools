"""Empaqueta el código de cálculo de Ingrowind en public/py/ingrowind.zip, que el navegador descomprime dentro de
Pyodide. Es el MISMO código de escritorio (núcleo `viento102`, ejecutores `gui/ejecutar_*.py`, memoria guiada
`ui/widgets/memoria_html.py`), las escenas 3D y los esquemas de `reportes/` más el puente `web_api.py`: no hay una
segunda copia de las fórmulas ni de los dibujos. Quedan afuera los tests y todo lo que usa Qt (matplotlib, que usan
los esquemas, lo carga el navegador recién cuando se pide uno)."""

from __future__ import annotations

import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
WIND = WEB.parent
SALIDA = WEB / "public" / "py" / "ingrowind.zip"
SUELTOS = ["web_api.py", "gui/__init__.py", "reportes/__init__.py", "reportes/unidades.py",
           "reportes/escena_3d.py", "reportes/escenas_tipologias.py", "reportes/visual_edificio.py",
           "reportes/mapa_zonas_cr.py", "reportes/esquemas.py", "ui/__init__.py",
           "ui/citas.py", "ui/widgets/__init__.py", "ui/widgets/memoria_html.py"]


def archivos():
    for nombre in SUELTOS:
        yield WIND / nombre
    yield from sorted((WIND / "gui").glob("ejecutar_*.py"))
    for ruta in sorted((WIND / "viento102").rglob("*.py")):
        if "tests" not in ruta.relative_to(WIND).parts:
            yield ruta


def main() -> int:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SALIDA, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in archivos():
            z.write(ruta, ruta.relative_to(WIND).as_posix())
    print(f"{SALIDA.relative_to(WEB)}: {SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
