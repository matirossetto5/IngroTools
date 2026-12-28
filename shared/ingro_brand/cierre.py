"""Volver al tablero y no perder datos al cerrar: lo mismo en todas las herramientas de escritorio.

  - `boton_volver`        botón «← …» de la barra de marca
  - `boton_tablero`       «← Tablero», visible solo si la herramienta se abrió desde el tablero de IngroTools
  - `volver_al_tablero`   cierra la herramienta (pasando por la pregunta de guardar) y trae el tablero al frente
  - `preguntar_guardar`   el diálogo único «Guardar / No guardar / Cancelar»
  - `puede_cerrarse`      la regla común: sin cambios se cierra; si hay cambios, se pregunta
  - `archivo_inicial`     archivo que el tablero pidió abrir (doble clic en un archivo de la obra)

El tablero avisa que está del otro lado con la variable de entorno `INGRO_TABLERO` (su número de proceso y cómo volver a
abrirlo) y la herramienta le contesta con el código de salida `COD_VOLVER`: así sabe que tiene que mostrarse."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from enum import Enum

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget

VAR_TABLERO = "INGRO_TABLERO"
VAR_ABRIR = "INGRO_ABRIR"
COD_VOLVER = 76  # código de salida «cerrada para volver al tablero» (no es un error)


# ---------------------------------------------------------------------- tablero
def entorno_tablero(comando: list[str]) -> dict[str, str]:
    """Lo que el tablero agrega al entorno de cada herramienta. ``comando`` vuelve a abrir el tablero."""
    return {VAR_TABLERO: json.dumps({"pid": os.getpid(), "comando": comando})}


def tablero(entorno: Mapping[str, str] | None = None) -> dict | None:
    """Datos del tablero que abrió esta herramienta, o None si se abrió suelta."""
    texto = (os.environ if entorno is None else entorno).get(VAR_TABLERO, "")
    try:
        datos = json.loads(texto)
    except ValueError:
        return None
    return datos if isinstance(datos, dict) and isinstance(datos.get("pid"), int) else None


def archivo_inicial() -> str | None:
    """Archivo de datos con el que tiene que arrancar la herramienta. Se entrega una sola vez."""
    ruta = os.environ.pop(VAR_ABRIR, "")
    return ruta if ruta and os.path.isfile(ruta) else None


def _proceso_vivo(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        SYNCHRONIZE, WAIT_TIMEOUT = 0x00100000, 0x102
        kernel32 = ctypes.windll.kernel32
        asa = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not asa:
            return False
        vivo = kernel32.WaitForSingleObject(asa, 0) == WAIT_TIMEOUT
        kernel32.CloseHandle(asa)
        return vivo
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass  # existe pero es de otro usuario
    return True


def volver_al_tablero(ventana: QWidget) -> bool:
    """Cierra ``ventana`` y termina la herramienta para volver al tablero. False si el usuario canceló el cierre."""
    app = QApplication.instance()
    # Sin esto Qt encola su propia salida (código 0) al cerrarse la última ventana y pisa la de «volver».
    automatico = app.quitOnLastWindowClosed()
    app.setQuitOnLastWindowClosed(False)
    if not ventana.close() or not all(w.close() for w in app.topLevelWidgets() if w.isVisible()):
        app.setQuitOnLastWindowClosed(automatico)
        return False
    datos = tablero()
    if datos is not None:
        if sys.platform == "win32":  # permite que el tablero (otro proceso) se ponga al frente
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(datos["pid"])
        if not _proceso_vivo(datos["pid"]):
            _reabrir(datos.get("comando"))  # cerraron el tablero mientras tanto
    app.exit(COD_VOLVER)
    return True


def _reabrir(comando: object) -> None:
    from ingro_brand.obras import VAR_HERRAMIENTA, VAR_OBRA
    if not isinstance(comando, list) or not comando:
        return
    entorno = {k: v for k, v in os.environ.items() if k not in (VAR_TABLERO, VAR_ABRIR, VAR_OBRA, VAR_HERRAMIENTA)}
    try:
        subprocess.Popen([str(c) for c in comando], env=entorno)
    except OSError:
        pass  # se movió o se borró: la herramienta igual se cierra


def boton_volver(destino: str, hacer: Callable[[], object], ayuda: str) -> QPushButton:
    """Botón «← destino» de la barra de marca."""
    boton = QPushButton(f"←  {destino}")
    boton.setObjectName("volverButton")
    boton.setCursor(Qt.PointingHandCursor)
    boton.setToolTip(ayuda)
    boton.clicked.connect(lambda: hacer())
    return boton


def boton_tablero() -> QPushButton | None:
    """Botón «← Tablero», o None si la herramienta no se abrió desde el tablero."""
    if tablero() is None:
        return None
    boton = boton_volver("Tablero", lambda: volver_al_tablero(boton.window()),
                         "Cerrar esta herramienta y volver al tablero (si hay cambios sin guardar, pregunta antes)")
    return boton


# ------------------------------------------------------------- cambios sin guardar
class Respuesta(Enum):
    GUARDAR = "guardar"
    NO_GUARDAR = "no_guardar"
    CANCELAR = "cancelar"


def preguntar_guardar(ventana: QWidget | None, texto: str, detalle: str = "") -> Respuesta:
    """«Guardar / No guardar / Cancelar», igual en todas las herramientas. Esc y la X valen Cancelar."""
    caja = QMessageBox(QMessageBox.Icon.Question, "Cambios sin guardar", texto, parent=ventana)
    if detalle:
        caja.setInformativeText(detalle)
    guardar = caja.addButton("Guardar", QMessageBox.ButtonRole.AcceptRole)
    descartar = caja.addButton("No guardar", QMessageBox.ButtonRole.DestructiveRole)
    cancelar = caja.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    guardar.setObjectName("primaryButton")
    caja.setDefaultButton(guardar)
    caja.setEscapeButton(cancelar)
    caja.exec()
    elegido = caja.clickedButton()
    if elegido is guardar:
        return Respuesta.GUARDAR
    return Respuesta.NO_GUARDAR if elegido is descartar else Respuesta.CANCELAR


def puede_cerrarse(ventana: QWidget | None, hay_cambios: bool, guardar: Callable[[], bool], texto: str,
                   detalle: str = "¿Guardarlos antes de continuar?") -> bool:
    """True si se puede cerrar (o abrir otro archivo) sin perder nada sin aviso. ``guardar`` devuelve si se guardó:
    si falla o se cancela el diálogo de archivo, no se cierra."""
    if not hay_cambios:
        return True
    respuesta = preguntar_guardar(ventana, texto, detalle)
    if respuesta is Respuesta.GUARDAR:
        return guardar()
    return respuesta is Respuesta.NO_GUARDAR
