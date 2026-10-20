"""
Ventana de progreso para cálculos largos de la interfaz (propuestas que
recorren el catálogo, estudio de correas): corre la tarea en un hilo aparte
para no congelar Tkinter, con barra de avance y botón Cancelar.
"""

from __future__ import annotations

import logging
import queue
import threading
import tkinter as tk
from tkinter import ttk

logger = logging.getLogger(__name__)


class _Cancelado(Exception):
    """La tarea se canceló desde `DialogoProgreso`."""


class DialogoProgreso(tk.Toplevel):
    """Ventana modal con barra de avance que corre `tarea(progreso)` en un
    hilo aparte, para no congelar la interfaz mientras recorre el catálogo.
    `tarea` recibe `progreso(hechos, total, texto)` y debe llamarla
    periódicamente: si el usuario presionó Cancelar, esa llamada lanza
    `_Cancelado` y la tarea termina ahí. Al terminar, en el hilo de la
    interfaz, se llama `al_terminar(resultado)` o `al_fallar(excepción)`
    (o `al_cancelar()`, si se pasó, cuando se canceló). El hilo de trabajo no toca ningún
    widget: solo deja mensajes en una cola que la ventana lee con `after`."""

    def __init__(self, master, titulo: str, tarea, al_terminar, al_fallar, al_cancelar=None):
        super().__init__(master)
        self.title(titulo)
        self.resizable(False, False)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self._cancelar)
        self._al_terminar, self._al_fallar, self._al_cancelar = al_terminar, al_fallar, al_cancelar
        self._cola: queue.Queue = queue.Queue()
        self._cancelar_evento = threading.Event()

        frm = ttk.Frame(self, padding=14)
        frm.pack(fill="both", expand=True)
        self.v_texto = tk.StringVar(value="Iniciando...")
        ttk.Label(frm, textvariable=self.v_texto, width=55).pack(anchor="w")
        self.barra = ttk.Progressbar(frm, length=380, mode="determinate")
        self.barra.pack(fill="x", pady=8)
        self.btn_cancelar = ttk.Button(frm, text="Cancelar", command=self._cancelar)
        self.btn_cancelar.pack(anchor="e")
        self.grab_set()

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

        threading.Thread(target=correr, daemon=True).start()
        self.after(100, self._leer_cola)

    def _cancelar(self):
        self._cancelar_evento.set()
        self.btn_cancelar.configure(state="disabled")
        self.v_texto.set("Cancelando...")

    def _leer_cola(self):
        try:
            while True:
                msg = self._cola.get_nowait()
                if msg[0] == "progreso":
                    _, hechos, total, texto = msg
                    self.barra.configure(maximum=max(total, 1), value=hechos)
                    if not self._cancelar_evento.is_set():
                        self.v_texto.set(f"{hechos} de {total}  {texto}".rstrip())
                    continue
                self.grab_release()
                self.destroy()
                if msg[0] == "ok":
                    self._al_terminar(msg[1])
                elif msg[0] == "error":
                    self._al_fallar(msg[1])
                elif self._al_cancelar is not None:
                    self._al_cancelar()
                return
        except queue.Empty:
            pass
        self.after(100, self._leer_cola)
