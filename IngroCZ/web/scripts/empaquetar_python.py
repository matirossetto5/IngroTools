"""Empaqueta el código de cálculo de IngroCZ en public/py/ingrocz.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO código de escritorio (paquete `ingrocz`: perfiles, cargas, viga continua, verificaciones de CIRSOC 303) más
el puente `web_api.py`: no hay una segunda copia de las fórmulas. También van los dibujos y la
memoria en PDF y Word (`informe_pdf.py` con el motor común), que necesitan matplotlib: el navegador lo carga recién al
exportar. Quedan afuera la interfaz Qt y el Excel."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
CZ = WEB.parent
sys.path.insert(0, str(CZ.parent / "shared" / "web"))

from empaquetar import empaquetar, motor_memorias  # noqa: E402

EXCLUIDOS = {"excel_estudio.py", "predefinidos.py"}


def archivos():
    yield CZ / "web_api.py", Path("web_api.py")
    for ruta in sorted((CZ / "ingrocz").glob("*.py")):
        if ruta.name not in EXCLUIDOS:
            yield ruta, ruta.relative_to(CZ)
    yield from motor_memorias()


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "ingrocz.zip", archivos()))
