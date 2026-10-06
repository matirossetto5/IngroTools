"""Lanzador de Losetas Pretensadas para el shell INGROMA.

La herramienta es una web (Vite + React). Este script, solo con la librería
estándar, hace lo que haría el usuario a mano: `npm install` si falta
`node_modules`, `npm run dev` y abrir el navegador. Si el servidor ya está
corriendo en el puerto, solo abre el navegador.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 3000  # el mismo de vite.config.ts
URL = f"http://localhost:{PORT}"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # solo Windows


def _aviso(msg: str) -> None:
    """Muestra un error: el shell lanza esto con pythonw (sin consola)."""
    print(msg, file=sys.stderr)
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, msg, "Losetas Pretensadas", 0x10)


def _puerto_abierto() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def main() -> int:
    if _puerto_abierto():
        webbrowser.open(URL)
        return 0

    npm = shutil.which("npm")
    if npm is None:
        _aviso(
            "No se encontró Node.js (npm).\n"
            "Instalalo desde https://nodejs.org y volvé a abrir la herramienta."
        )
        return 1

    if not (HERE / "node_modules").exists():
        r = subprocess.run([npm, "install"], cwd=HERE, creationflags=NO_WINDOW)
        if r.returncode != 0:
            _aviso("Falló 'npm install'. Probalo a mano en la carpeta del módulo.")
            return 1

    server = subprocess.Popen(
        [npm, "run", "dev", "--", "--port", str(PORT), "--strictPort"],
        cwd=HERE,
        creationflags=NO_WINDOW,
    )
    for _ in range(60):
        if server.poll() is not None:
            _aviso("El servidor de Losetas Pretensadas se cerró al iniciar.")
            return 1
        if _puerto_abierto():
            webbrowser.open(URL)
            break
        time.sleep(0.5)
    return server.wait()


if __name__ == "__main__":
    sys.exit(main())
