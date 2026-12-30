"""Empaqueta el armador de memorias (PDF y Word) de Entrepisos en dist-web/py/entrepisos.zip, que el navegador descomprime
dentro de Pyodide: el mismo `memoria_web.py` y el mismo motor común que usa la ventana de escritorio. El cálculo no pasa por
acá (es TypeScript): esto se carga recién al descargar una memoria."""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ.parent / "shared" / "web"))

from empaquetar import empaquetar, motor_memorias  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(empaquetar(RAIZ / "dist-web" / "py" / "entrepisos.zip",
                                [(RAIZ / "memoria_web.py", Path("memoria_web.py")), *motor_memorias()]))
