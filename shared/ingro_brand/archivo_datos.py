"""Menú «Guardar datos / Abrir datos» para una ventana con varias pantallas de cálculo.

Usa `estado_widgets` para capturar/restaurar los campos de cada página y agrega las acciones
al menú Archivo de la ventana. La lógica (`guardar_en`, `abrir_desde`) no abre diálogos, así se
prueba sin interfaz; `instalar` conecta las acciones con los diálogos de archivo y de aviso.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox, QWidget

from ingro_brand.estado_widgets import (
    ArchivoDatosInvalido,
    aplicar_estado,
    capturar_estado,
    guardar_archivo,
    leer_archivo,
)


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

    def guardar_en(self, ruta: str) -> None:
        paginas = {nombre: capturar_estado(w) for nombre, w in self._paginas().items()}
        ident = self._identificacion.datos() if self._identificacion is not None else {}
        guardar_archivo(ruta, self.herramienta, paginas, ident)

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
        return avisos

    # -- interfaz ------------------------------------------------------------
    def instalar(self, ventana: QWidget, menu: QMenu) -> tuple[QAction, QAction]:
        guardar = QAction("Guardar datos…", ventana)
        guardar.setShortcut(QKeySequence.Save)
        guardar.triggered.connect(lambda: self._dialogo_guardar(ventana))
        abrir = QAction("Abrir datos…", ventana)
        abrir.setShortcut(QKeySequence.Open)
        abrir.triggered.connect(lambda: self._dialogo_abrir(ventana))
        menu.addAction(abrir)
        menu.addAction(guardar)
        menu.addSeparator()
        return guardar, abrir

    def _filtro(self) -> str:
        return f"Datos de {self.herramienta} (*{self.extension})"

    def _dialogo_guardar(self, ventana: QWidget) -> None:
        ruta, _ = QFileDialog.getSaveFileName(
            ventana, "Guardar datos", f"{self.herramienta.lower()}{self.extension}", self._filtro())
        if not ruta:
            return
        try:
            self.guardar_en(ruta)
        except OSError as exc:
            QMessageBox.critical(ventana, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(ventana, "Datos guardados", f"Guardados en:\n{ruta}")

    def _dialogo_abrir(self, ventana: QWidget) -> None:
        ruta, _ = QFileDialog.getOpenFileName(ventana, "Abrir datos", "", self._filtro())
        if not ruta:
            return
        try:
            avisos = self.abrir_desde(ruta)
        except ArchivoDatosInvalido as exc:
            QMessageBox.critical(ventana, "No se pudo abrir", str(exc))
            return
        if avisos:
            QMessageBox.warning(
                ventana, "Datos abiertos con avisos",
                "Se restauró lo posible. Revisá:\n\n" + "\n".join(f"• {a}" for a in avisos[:15]))
