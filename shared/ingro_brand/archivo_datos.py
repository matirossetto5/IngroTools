"""Archivo de datos de una ventana con varias pantallas de cálculo: abrir, guardar, guardar como y aviso al cerrar.

Usa `estado_widgets` para capturar/restaurar los campos de cada página y agrega las acciones al menú Archivo. La
lógica (`guardar_en`, `abrir_desde`, `hay_cambios`) no abre diálogos, así se prueba sin interfaz; `instalar` conecta las
acciones con los diálogos de archivo, y la ventana llama a `confirmar_cierre` en su `closeEvent`.

«Cambios sin guardar» es una comparación, no una bandera: los datos de ahora contra los que había al abrir el programa,
o los del último archivo guardado o abierto. Tocar un campo y volverlo a dejar como estaba no cuenta como cambio.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any, Protocol

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox, QWidget

from ingro_brand.cierre import archivo_inicial, puede_cerrarse
from ingro_brand.estado_widgets import (
    ArchivoDatosInvalido,
    aplicar_estado,
    capturar_estado,
    guardar_archivo,
    leer_archivo,
)

_MS_TITULO = 1500  # cada cuánto se actualiza el asterisco del título


class _Identificacion(Protocol):
    def datos(self) -> dict[str, str]: ...
    def establecer(self, datos: dict[str, str]) -> None: ...


class GestorDatos:
    """`paginas()` devuelve {nombre de la pantalla: widget}; `identificacion` (opcional) es
    la barra Obra/Comitente/Profesional compartida por todas las pantallas."""

    def __init__(
        self, herramienta: str, paginas: Callable[[], dict[str, QWidget]],
        identificacion: _Identificacion | None = None, extension: str = ".json",
    ):
        self.herramienta = herramienta
        self._paginas = paginas
        self._identificacion = identificacion
        self.extension = extension
        self.ruta: str | None = None  # archivo abierto o guardado (Ctrl+S vuelve a escribir ahí)
        self._referencia = self._foto()
        self._ventana: QWidget | None = None
        self._titulo = herramienta

    # -- cambios sin guardar ---------------------------------------------------
    def _foto(self) -> tuple[dict[str, Any], dict[str, str]]:
        paginas = {nombre: capturar_estado(w) for nombre, w in self._paginas().items()}
        return paginas, (self._identificacion.datos() if self._identificacion is not None else {})

    def marcar_guardado(self) -> None:
        self._referencia = self._foto()
        self._actualizar_titulo()

    def hay_cambios(self) -> bool:
        """¿Hay datos que se perderían al cerrar? La identificación de la obra se recuerda sola entre sesiones: solo
        cuenta si ya hay un archivo (que quedaría con los datos viejos)."""
        paginas, ident = self._foto()
        return paginas != self._referencia[0] or (self.ruta is not None and ident != self._referencia[1])

    # -- archivo ---------------------------------------------------------------
    def guardar_en(self, ruta: str) -> None:
        paginas, ident = self._foto()
        guardar_archivo(ruta, self.herramienta, paginas, ident)
        self.ruta = ruta
        self.marcar_guardado()

    def abrir_desde(self, ruta: str) -> list[str]:
        """Restaura los datos del archivo; devuelve los avisos (vacío = todo restaurado)."""
        datos = leer_archivo(ruta, self.herramienta)
        avisos: list[str] = []
        actuales = self._paginas()
        for nombre, estado in datos["paginas"].items():
            if nombre not in actuales:
                avisos.append(f"La pantalla «{nombre}» ya no existe: se omite.")
                continue
            avisos += [f"{nombre}: {a}" for a in aplicar_estado(actuales[nombre], estado)]
        if self._identificacion is not None:
            self._identificacion.establecer(datos.get("identificacion") or {})
        self.ruta = ruta
        self.marcar_guardado()
        return avisos

    # -- interfaz ------------------------------------------------------------
    def instalar(self, ventana: QWidget, menu: QMenu) -> tuple[QAction, QAction]:
        """Agrega Abrir / Guardar / Guardar como al menú y mantiene el título de la ventana (archivo y asterisco)."""
        self._ventana, self._titulo = ventana, ventana.windowTitle() or self.herramienta

        def accion(texto: str, atajo: QKeySequence.StandardKey, hacer: Callable[[], object]) -> QAction:
            a = QAction(texto, ventana)
            a.setShortcut(QKeySequence(atajo))
            a.triggered.connect(lambda _=False: hacer())
            menu.addAction(a)
            return a

        abrir = accion("Abrir datos…", QKeySequence.StandardKey.Open, lambda: self._dialogo_abrir(ventana))
        guardar = accion("Guardar datos", QKeySequence.StandardKey.Save, lambda: self.guardar(ventana))
        accion("Guardar datos como…", QKeySequence.StandardKey.SaveAs, lambda: self.guardar_como(ventana))
        menu.addSeparator()
        self.marcar_guardado()
        reloj = QTimer(ventana)
        reloj.setInterval(_MS_TITULO)
        reloj.timeout.connect(self._actualizar_titulo)
        reloj.start()
        inicial = archivo_inicial()
        if inicial is not None:
            QTimer.singleShot(0, ventana, lambda: self._abrir(ventana, inicial))
        return guardar, abrir

    def _actualizar_titulo(self) -> None:
        if self._ventana is None:
            return
        archivo = f" — {os.path.basename(self.ruta)}" if self.ruta else ""
        self._ventana.setWindowTitle(f"{self._titulo}{archivo}[*]")
        self._ventana.setWindowModified(self.hay_cambios())

    def confirmar_cierre(self, ventana: QWidget) -> bool:
        """Para `closeEvent`: True si se puede cerrar (sin cambios, guardados, o el usuario eligió no guardarlos)."""
        archivo = f" en «{os.path.basename(self.ruta)}»" if self.ruta else ""
        return puede_cerrarse(ventana, self.hay_cambios(), lambda: self.guardar(ventana),
                              f"Hay datos de {self.herramienta} sin guardar{archivo}.")

    def guardar(self, ventana: QWidget) -> bool:
        """Guarda en el archivo abierto; si todavía no hay uno, pregunta dónde. Devuelve si quedó guardado."""
        return self._escribir(ventana, self.ruta) if self.ruta else self.guardar_como(ventana)

    def guardar_como(self, ventana: QWidget) -> bool:
        ruta, _ = QFileDialog.getSaveFileName(
            ventana, "Guardar datos", self.ruta or self._nombre_propuesto(), self._filtro())
        if not ruta:
            return False
        if not os.path.splitext(ruta)[1]:
            ruta += self.extension
        return self._escribir(ventana, ruta)

    def _nombre_propuesto(self) -> str:
        return f"{self.herramienta.lower()}{self.extension}"

    def _escribir(self, ventana: QWidget, ruta: str) -> bool:
        try:
            self.guardar_en(ruta)
        except OSError as exc:
            QMessageBox.critical(ventana, "No se pudo guardar", str(exc))
            return False
        estado = getattr(ventana, "statusBar", None)
        if estado is not None:
            estado().showMessage(f"Datos guardados en {os.path.normpath(ruta)}", 6000)
        return True

    def _filtro(self) -> str:
        return f"Datos de {self.herramienta} (*{self.extension})"

    def _dialogo_abrir(self, ventana: QWidget) -> None:
        if not self.confirmar_cierre(ventana):
            return
        ruta, _ = QFileDialog.getOpenFileName(ventana, "Abrir datos", "", self._filtro())
        if ruta:
            self._abrir(ventana, ruta)

    def _abrir(self, ventana: QWidget, ruta: str) -> None:
        try:
            avisos = self.abrir_desde(ruta)
        except ArchivoDatosInvalido as exc:
            QMessageBox.critical(ventana, "No se pudo abrir", str(exc))
            return
        if avisos:
            QMessageBox.warning(
                ventana, "Datos abiertos con avisos",
                "Se restauró lo posible. Revisá:\n\n" + "\n".join(f"• {a}" for a in avisos[:15]))
