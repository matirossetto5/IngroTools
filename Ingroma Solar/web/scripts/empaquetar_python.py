"""Empaqueta el código de cálculo de Ingroma Solar en public/py/solar.zip, que el navegador descomprime dentro de Pyodide.
Es el MISMO motor de escritorio (paquete `engine`: clima, cotización rápida, finanzas, propuesta para el cliente) más el
puente `web_api.py`: no hay una segunda copia de las fórmulas. Queda afuera la interfaz Qt (`ui/`). El Excel y la lectura de
facturas con OCR/PDF van en el zip pero no se usan: sus librerías se importan recién al usarlas."""

from __future__ import annotations

import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
SOLAR = WEB.parent
sys.path.insert(0, str(SOLAR.parent / "shared" / "web"))

from empaquetar import empaquetar  # noqa: E402


def archivos():
    yield SOLAR / "web_api.py"
    yield from sorted((SOLAR / "engine").rglob("*.py"))


if __name__ == "__main__":
    raise SystemExit(empaquetar(WEB / "public" / "py" / "solar.zip", ((r, r.relative_to(SOLAR)) for r in archivos())))
