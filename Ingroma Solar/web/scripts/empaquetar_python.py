"""Empaqueta el código de cálculo de Ingroma Solar en public/py/solar.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO motor de escritorio (paquete `engine`: clima, cotización rápida, finanzas, propuesta para el cliente) más el
puente `web_api.py`: no hay una segunda copia de las fórmulas. Queda afuera la interfaz Qt (`ui/`). El Excel y la lectura de
facturas con OCR/PDF van en el zip pero no se usan: sus librerías se importan recién al usarlas."""

from __future__ import annotations

import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
SOLAR = WEB.parent
SALIDA = WEB / "public" / "py" / "solar.zip"
EXCLUIDOS: set[str] = set()


def archivos():
    yield SOLAR / "web_api.py"
    for ruta in sorted((SOLAR / "engine").rglob("*.py")):
        if ruta.name not in EXCLUIDOS:
            yield ruta


def main() -> int:
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SALIDA, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in archivos():
            z.write(ruta, ruta.relative_to(SOLAR).as_posix())
    print(f"{SALIDA.relative_to(WEB)}: {SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
