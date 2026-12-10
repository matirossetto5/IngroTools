"""Diálogo de progreso para cálculos largos (propuestas que recorren el catálogo, estudio, resumen): la tarea corre en
un hilo aparte, con barra de avance y botón Cancelar. El hilo no toca ningún widget: deja mensajes en una cola que el
diálogo lee con un temporizador."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

logger = logging.getLogger(__name__)


class _Cancelado(Exception):
    """La tarea se canceló desde `DialogoProgreso`."""


class DialogoProgreso(QDialog):
    """`tarea(progreso)` recibe `progreso(hechos, total, texto)` y debe llamarla periódicamente: si el usuario presionó
    Cancelar, esa llamada lanza `_Cancelado` y la tarea termina ahí. Al terminar, en el hilo de la interfaz, se llama
    `al_terminar(resultado)`, `al_fallar(excepción)` o `al_cancelar()`."""

    def __init__(self, parent: QWidget | None, titulo: str, tarea: Callable, al_terminar: Callable,
                 al_fallar: Callable, al_cancelar: Callable | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self._al_terminar, self._al_fallar, self._al_cancelar = al_terminar, al_fallar, al_cancelar
        self._cola: queue.Queue = queue.Queue()
        self._cancelar_evento = threading.Event()

        col = QVBoxLayout(self)
        self.texto = QLabel("Iniciando…")
        self.texto.setMinimumWidth(380)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.clicked.connect(self._cancelar)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(self.btn_cancelar)
        col.addWidget(self.texto)
        col.addWidget(self.barra)
        col.addLayout(fila)

        def progreso(hechos, total, texto=""):
            if self._cancelar_evento.is_set():
                raise _Cancelado()
            self._cola.put(("progreso", hechos, total, texto))

        def correr():
            try:
                self._cola.put(("ok", tarea(progreso)))
            except _Cancelado:
                self._cola.put(("cancelado",))
            except Exception as exc:  # noqa: BLE001 -- se informa en el hilo de la interfaz
                logger.exception("Error en tarea de segundo plano")
                self._cola.put(("error", exc))

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._leer_cola)
        threading.Thread(target=correr, daemon=True).start()
        self._timer.start(80)
        self.show()

    def reject(self) -> None:           # cerrar la ventana = cancelar
        self._cancelar()

    def _cancelar(self) -> None:
        self._cancelar_evento.set()
        self.btn_cancelar.setEnabled(False)
        self.texto.setText("Cancelando…")

    def _leer_cola(self) -> None:
        while True:
            try:
                msg = self._cola.get_nowait()
            except queue.Empty:
                return
            if msg[0] == "progreso":
                _, hechos, total, texto = msg
                self.barra.setRange(0, max(total, 1))
                self.barra.setValue(hechos)
                if not self._cancelar_evento.is_set():
                    self.texto.setText(f"{hechos} de {total}  {texto}".rstrip())
                continue
            self._timer.stop()
            self.done(0)
            self.deleteLater()
            if msg[0] == "ok":
                self._al_terminar(msg[1])
            elif msg[0] == "error":
                self._al_fallar(msg[1])
            elif self._al_cancelar is not None:
                self._al_cancelar()
            return
