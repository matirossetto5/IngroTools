"""Empaqueta el código de cálculo de IngroCZ en public/py/ingrocz.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO código de escritorio (paquete `ingrocz`: perfiles, cargas, viga continua, verificaciones de CIRSOC 303) más
el puente `web_api.py`: no hay una segunda copia de las fórmulas. Quedan afuera la interfaz Qt, los dibujos
(matplotlib), el PDF, Excel y el resumen del proyecto."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
CZ = WEB.parent
sys.path.insert(0, str(CZ.parent / "shared" / "web"))

from empaquetar import empaquetar  # noqa: E402

EXCLUIDOS = {"ui_dibujos.py", "informe_pdf.py", "excel_estudio.py", "resumen_proyecto.py",
             "estudio_correas.py", "predefinidos.py"}


def archivos():
    yield CZ / "web_api.py"
    for ruta in sorted((CZ / "ingrocz").glob("*.py")):
        if ruta.name not in EXCLUIDOS:
            yield ruta


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "ingrocz.zip", ((r, r.relative_to(CZ)) for r in archivos())))
