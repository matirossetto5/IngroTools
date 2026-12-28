"""INGROMA Entrepisos (losas huecas SHAP y steel deck) como aplicación de escritorio (sin navegador).

Abre la interfaz ya compilada (`www/`, generada con `npm run build` y
versionada en el repo) dentro de una ventana propia de Qt (QtWebEngine, que
viene con PySide6). No hace falta Node.js, ni `npm run dev`, ni internet para
cargar la herramienta.

Para servir los módulos ES sin que Chromium los bloquee bajo `file://`, se
atiende `www/` con un servidor HTTP mínimo en 127.0.0.1 (puerto efímero, solo
loopback) que vive y muere con la ventana.

La ventana (menú Archivo, guardar, exportar la memoria, aviso al cerrar) está en
`ventana.py`; acá solo se arranca, sin importar Qt hasta que hace falta.
"""

from __future__ import annotations

import functools
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
WWW = HERE / "www"


class _Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # pythonw no tiene stderr
        pass

    def list_directory(self, path):  # sin listado de carpetas: solo se sirven archivos que la página pide por nombre
        self.send_error(404, "No encontrado")
        return None


def _servir() -> ThreadingHTTPServer:
    handler = functools.partial(_Silencioso, directory=str(WWW))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> int:
    shared = str(HERE.parent / "shared")
    if shared not in sys.path:
        sys.path.insert(0, shared)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        from ventana import VentanaEntrepisos
    except ImportError as exc:
        print(f"Falta un paquete ({exc}).\n"
              "Instalá con: python -m pip install PySide6 numpy matplotlib pillow python-docx", file=sys.stderr)
        return 1
    from ingro_brand import apply_theme

    app = QApplication(sys.argv)
    apply_theme(app)
    if not (WWW / "index.html").is_file():
        QMessageBox.critical(
            None, "Entrepisos",
            "Falta la interfaz compilada (carpeta www/).\n"
            "Generala con 'npm install' y 'npm run build'.")
        return 1

    server = _servir()
    ventana = VentanaEntrepisos(f"http://127.0.0.1:{server.server_address[1]}/index.html")
    ventana.show()
    code = app.exec()
    server.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
