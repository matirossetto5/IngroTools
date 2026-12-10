"""INGROMA Entrepisos (losas huecas SHAP y steel deck) como aplicación de escritorio (sin navegador).

Abre la interfaz ya compilada (`www/`, generada con `npm run build` y
versionada en el repo) dentro de una ventana propia de Qt (QtWebEngine, que
viene con PySide6). No hace falta Node.js, ni `npm run dev`, ni internet para
cargar la herramienta.

Para servir los módulos ES sin que Chromium los bloquee bajo `file://`, se
atiende `www/` con un servidor HTTP mínimo en 127.0.0.1 (puerto efímero, solo
loopback) que vive y muere con la ventana.

El asistente IA (opcional) sí necesita internet y `GEMINI_API_KEY` en
`.env.local`; el lanzador la inyecta en runtime, no queda en el bundle.
"""

from __future__ import annotations

import functools
import json
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
WWW = HERE / "www"

# Únicas variables de `.env.local` que se le entregan a la página: el resto no debe llegar al navegador.
ENV_PERMITIDAS = frozenset({"GEMINI_API_KEY", "GEMINI_MODEL"})


def _leer_env_local() -> dict[str, str]:
    """Lee `.env.local` y devuelve SOLO las variables de `ENV_PERMITIDAS`."""
    env: dict[str, str] = {}
    f = HERE / ".env.local"
    if f.is_file():
        for linea in f.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                if k.strip() in ENV_PERMITIDAS:
                    env[k.strip()] = v.strip().strip("\"'")
    return env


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
    try:
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtGui import QIcon
        from PySide6.QtWebEngineCore import QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QVBoxLayout, QWidget
    except ImportError as exc:
        print(f"Falta PySide6 (con QtWebEngine): {exc}\n"
              "Instalá con: python -m pip install PySide6", file=sys.stderr)
        return 1

    shared = HERE.parent / "shared"
    if shared.exists() and str(shared) not in sys.path:
        sys.path.insert(0, str(shared))
    from ingro_brand import apply_theme
    from ingro_brand.ventana import barra_marca, instalar_exportar_en_menu
    from memoria_web import memoria_desde_json
    from svg_raster import svg_a_array

    app = QApplication(sys.argv)
    apply_theme(app)
    if not (WWW / "index.html").is_file():
        QMessageBox.critical(
            None, "Entrepisos",
            "Falta la interfaz compilada (carpeta www/).\n"
            "Generala con 'npm install' y 'npm run build'.")
        return 1

    server = _servir()
    view = QWebEngineView()
    ventana = QMainWindow()
    ventana.setWindowTitle("INGROMA — Entrepisos")
    icon = HERE.parent / "shared" / "ingro_brand" / "assets" / "icon-black.webp"
    if icon.is_file():
        ventana.setWindowIcon(QIcon(str(icon)))

    # Clave del asistente IA, disponible antes de que cargue la página.
    script = QWebEngineScript()
    script.setName("ingro-env")
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setSourceCode(
        "window.__INGRO_ENV__ = %s;" % json.dumps(_leer_env_local()))
    view.page().scripts().insert(script)

    # La rueda del mouse no debe cambiar valores de campos numéricos (el
    # bundle compilado en www/ puede no incluir aún el mismo arreglo).
    wheel = QWebEngineScript()
    wheel.setName("ingro-no-wheel-number")
    wheel.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    wheel.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    wheel.setSourceCode(
        "document.addEventListener('wheel', function () {"
        "var e = document.activeElement;"
        "if (e && e.tagName === 'INPUT' && e.type === 'number') e.blur();"
        "}, {passive: true});")
    view.page().scripts().insert(wheel)

    # window.print() (informe de cálculo): QtWebEngine no lo resuelve solo;
    # se ofrece guardar el informe como PDF.
    def guardar_pdf():
        ruta, _ = QFileDialog.getSaveFileName(
            view, "Guardar informe", "memoria_entrepiso.pdf", "PDF (*.pdf)")
        if ruta:
            # Con el diseño por defecto Qt usa márgenes 0 e ignora el @page
            # del CSS: el texto quedaba pegado al borde de la hoja.
            from PySide6.QtCore import QMarginsF
            from PySide6.QtGui import QPageLayout, QPageSize
            hoja = QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                               QPageLayout.Orientation.Portrait,
                               QMarginsF(15, 15, 15, 15),
                               QPageLayout.Unit.Millimeter)
            view.page().printToPdf(ruta, hoja)

    if hasattr(view.page(), "printRequested"):
        view.page().printRequested.connect(guardar_pdf)

    # «Guardar caso» (JSON) y «Bajar planilla» de precios (CSV) descargan desde la página:
    # QtWebEngine no guarda descargas solo, se pregunta dónde guardarlo.
    def guardar_descarga(descarga):
        nombre = descarga.downloadFileName()
        titulo, filtro = (("Guardar planilla de precios", "Planilla CSV (*.csv)") if nombre.lower().endswith(".csv")
                          else ("Guardar caso", "Caso de Entrepisos (*.json)"))
        ruta, _ = QFileDialog.getSaveFileName(view, titulo, nombre, filtro)
        if not ruta:
            descarga.cancel()
            return
        destino = Path(ruta)
        descarga.setDownloadDirectory(str(destino.parent))
        descarga.setDownloadFileName(destino.name)
        descarga.accept()

    view.page().profile().downloadRequested.connect(guardar_descarga)

    # Misma ventana que el resto de la plataforma: marca arriba, menú Archivo con «Exportar memoria» común.
    # La memoria la arma la página (utils/memoria.ts) y el motor común la saca en PDF, Word o texto.
    def pedir_json() -> str | None:
        resultado: list[str | None] = []
        bucle = QEventLoop()

        def listo(valor):
            resultado.append(valor)
            bucle.quit()

        view.page().runJavaScript(
            "window.__ingroMemoria ? window.__ingroMemoria() : null", listo)
        QTimer.singleShot(5000, bucle.quit)
        bucle.exec()
        return resultado[0] if resultado else None

    def obtener_memoria():
        texto = pedir_json()
        if not texto:
            return None
        try:
            memoria = memoria_desde_json(texto, svg_a_array, WWW)
        except ValueError as exc:
            QMessageBox.critical(ventana, "Memoria", str(exc))
            return None
        return memoria

    menu = ventana.menuBar().addMenu("&Archivo")
    instalar_exportar_en_menu(ventana, menu, obtener_memoria, "memoria_entrepiso")
    menu.addSeparator()
    menu.addAction("Salir", ventana.close)

    centro = QWidget()
    col = QVBoxLayout(centro)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(0)
    col.addWidget(barra_marca("Entrepisos", "Losas SHAP y steel deck — CIRSOC 201"))
    col.addWidget(view, 1)
    ventana.setCentralWidget(centro)
    ventana.resize(1280, 900)
    view.load(QUrl(f"http://127.0.0.1:{server.server_address[1]}/index.html"))
    ventana.show()
    code = app.exec()
    server.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
