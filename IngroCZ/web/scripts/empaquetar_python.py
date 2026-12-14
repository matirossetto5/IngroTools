"""Empaqueta el código de cálculo de IngroCZ en public/py/ingrocz.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO código de escritorio (paquete `ingrocz`: perfiles, cargas, viga continua, verificaciones de CIRSOC 303) más
el puente `web_api.py`: no hay una segunda copia de las fórmulas. Quedan afuera la interfaz Qt, los dibujos
(matplotlib), el PDF, Excel y el resumen del proyecto."""

from __future__ import annotations

import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
CZ = WEB.parent
SALIDA = WEB / "public" / "py" / "ingrocz.zip"
EXCLUIDOS = {"ui_dibujos.py", "informe_pdf.py", "io_excel.py", "excel_estudio.py", "resumen_proyecto.py",
             "estudio_correas.py", "predefinidos.py"}


def archivos():
    yield CZ / "web_api.py"
    for ruta in sorted((CZ / "ingrocz").glob("*.py")):
        if ruta.name not in EXCLUIDOS:
            yield ruta


def main() -> int:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SALIDA, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in archivos():
            z.write(ruta, ruta.relative_to(CZ).as_posix())
    print(f"{SALIDA.relative_to(WEB)}: {SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
