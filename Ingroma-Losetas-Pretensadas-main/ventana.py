"""Ventana de escritorio de Entrepisos: la página de `www/` dentro de Qt (QtWebEngine), con el menú Archivo de las demás
herramientas (abrir, guardar, exportar la memoria), el aviso de cambios sin guardar y los datos recordados entre sesiones.

La página y la ventana se hablan por `window.__ingro` (ver `App.tsx`). El título de la página lleva «•» mientras hay
cambios sin guardar."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ingro_brand.archivo_datos import GestorDatos
from ingro_brand.estado_widgets import ArchivoDatosInvalido
from ingro_brand.ventana import barra_marca, guardar_identificacion, instalar_exportar_en_menu, leer_identificacion
from memoria_web import memoria_desde_json
from PySide6.QtCore import QElapsedTimer, QEventLoop, QMarginsF, QSettings, QTimer, QUrl
from PySide6.QtGui import QIcon, QPageLayout, QPageSize
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QVBoxLayout, QWidget
from svg_raster import svg_a_array

AQUI = Path(__file__).resolve().parent
WWW = AQUI / "www"

# La página recuerda estos datos en su localStorage, que acá no dura: el puerto cambia en cada sesión y Qt no guarda el
# perfil. La ventana los pone antes de que cargue la página y los vuelve a leer al cerrar.
CLAVE_OBRA = "ingrotools-obra-v1"             # datos de la obra, comunes a todas las herramientas
CLAVE_PRECIOS = "ingroma-entrepisos:precios"  # lista de precios unitarios


class GestorPagina(GestorDatos):
    """El mismo Abrir / Guardar / aviso al cerrar de las demás herramientas, con los datos en la página web."""

    def __init__(self, view: QWebEngineView):
        self._view = view
        super().__init__("Entrepisos", dict, extension=".entrepiso.json")

    def js(self, codigo: str, espera_ms: int = 5000) -> Any:
        """Corre ``codigo`` en la página y espera el resultado (None si no contesta)."""
        resultado: list[Any] = [None]
        bucle = QEventLoop()

        def listo(valor: Any) -> None:
            resultado[0] = valor
            bucle.quit()

        self._view.page().runJavaScript(codigo, listo)
        QTimer.singleShot(espera_ms, bucle.quit)
        bucle.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        return resultado[0]

    def _esperar_pagina(self, maximo_ms: int = 20000) -> bool:
        reloj = QElapsedTimer()
        reloj.start()
        while not self.js("!!window.__ingro", 1000):
            if reloj.elapsed() > maximo_ms:
                return False
            pausa = QEventLoop()
            QTimer.singleShot(100, pausa.quit)
            pausa.exec()
        return True

    def marcar_guardado(self) -> None:
        self._actualizar_titulo()

    def hay_cambios(self) -> bool:
        return self._view.title().startswith("•")

    def guardar_en(self, ruta: str) -> None:
        texto = self.js("window.__ingro.texto()")
        if not texto:
            raise OSError("La página no contestó. Probá de nuevo.")
        fd, temporal = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(ruta)), prefix=".tmp_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(texto)
            os.replace(temporal, ruta)  # si algo falla a mitad de camino, el archivo anterior queda intacto
        except BaseException:
            os.unlink(temporal)
            raise
        self.ruta = ruta
        self.js(f"window.__ingro.guardado({json.dumps(os.path.basename(ruta))})")
        self.marcar_guardado()

    def abrir_desde(self, ruta: str) -> list[str]:
        try:
            texto = Path(ruta).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ArchivoDatosInvalido(f"No se pudo leer el archivo: {exc}") from exc
        if not self._esperar_pagina():
            raise ArchivoDatosInvalido("La página no terminó de cargar.")
        error = self.js(f"window.__ingro.abrir({json.dumps(texto)}, {json.dumps(os.path.basename(ruta))})")
        if error:
            raise ArchivoDatosInvalido(str(error))
        self.ruta = ruta
        self.marcar_guardado()
        return []

    def _nombre_propuesto(self) -> str:
        return self.js("window.__ingro.nombre()") or super()._nombre_propuesto()


class VentanaEntrepisos(QMainWindow):
    def __init__(self, direccion: str):
        super().__init__()
        self.setWindowTitle("INGROMA — Entrepisos")
        icono = AQUI.parent / "shared" / "ingro_brand" / "assets" / "icon-black.webp"
        if icono.is_file():
            self.setWindowIcon(QIcon(str(icono)))
        self.view = QWebEngineView()
        self._ajustes = QSettings("INGROMA", "Entrepisos")
        self._obra = leer_identificacion()
        self._antes_de_cargar()
        self.view.page().printRequested.connect(self._guardar_informe)
        self.view.page().profile().downloadRequested.connect(self._guardar_planilla)

        self.gestor = GestorPagina(self.view)
        menu = self.menuBar().addMenu("&Archivo")
        self.gestor.instalar(self, menu)
        instalar_exportar_en_menu(self, menu, self._memoria, "memoria_entrepiso")
        menu.addSeparator()
        menu.addAction("Salir", self.close)

        centro = QWidget()
        col = QVBoxLayout(centro)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(barra_marca("Entrepisos", "Losas SHAP y steel deck — CIRSOC 201"))
        col.addWidget(self.view, 1)
        self.setCentralWidget(centro)
        self.resize(1280, 900)
        self.view.load(QUrl(direccion))

    def _antes_de_cargar(self) -> None:
        """Marca de escritorio y datos recordados, disponibles antes de que corra la página."""
        recordado = {CLAVE_OBRA: json.dumps(self._obra, ensure_ascii=False)}
        precios = str(self._ajustes.value("precios", "") or "")
        if precios:
            recordado[CLAVE_PRECIOS] = precios
        script = QWebEngineScript()
        script.setName("ingro-escritorio")
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setSourceCode(
            "window.__INGRO_ESCRITORIO__ = true;"
            f"for (const [k, v] of Object.entries({json.dumps(recordado)})) window.localStorage.setItem(k, v);")
        self.view.page().scripts().insert(script)

    def _recordar(self) -> None:
        """Deja la lista de precios y los datos de la obra para la próxima sesión (y para las demás herramientas)."""
        leido = self.gestor.js(
            f"JSON.stringify([{json.dumps(CLAVE_OBRA)}, {json.dumps(CLAVE_PRECIOS)}].map((k) => window.localStorage.getItem(k)))")
        if not leido:
            return
        obra, precios = json.loads(leido)
        if precios:
            self._ajustes.setValue("precios", precios)
        datos = json.loads(obra) if obra else {}
        if datos and datos != self._obra:
            self._obra = datos
            guardar_identificacion(datos)

    def closeEvent(self, evento) -> None:
        if not self.gestor.confirmar_cierre(self):
            evento.ignore()
            return
        self._recordar()
        super().closeEvent(evento)

    def _memoria(self):
        """La memoria la arma la página (utils/memoria.ts) y el motor común la saca en PDF, Word o texto."""
        texto = self.gestor.js("window.__ingro ? window.__ingro.memoria() : null")
        if not texto:
            return None
        try:
            return memoria_desde_json(texto, svg_a_array, WWW)
        except ValueError as exc:
            QMessageBox.critical(self, "Memoria", str(exc))
            return None

    def _guardar_informe(self) -> None:
        """`window.print()` (informe de cálculo): QtWebEngine no lo resuelve solo; se guarda el informe como PDF."""
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar informe", "memoria_entrepiso.pdf", "PDF (*.pdf)")
        if ruta:
            # Con el diseño por defecto Qt usa márgenes 0 e ignora el @page del CSS: el texto quedaba pegado al borde.
            hoja = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                               QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
            self.view.page().printToPdf(ruta, hoja)

    def _guardar_planilla(self, descarga) -> None:
        """«Bajar planilla» de precios (CSV): QtWebEngine no guarda descargas solo, se pregunta dónde."""
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar planilla de precios", descarga.downloadFileName(), "Planilla CSV (*.csv)")
        if not ruta:
            descarga.cancel()
            return
        destino = Path(ruta)
        descarga.setDownloadDirectory(str(destino.parent))
        descarga.setDownloadFileName(destino.name)
        descarga.accept()
