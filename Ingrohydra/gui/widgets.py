"""
Widgets reutilizables de la interfaz (fabricas de controles Tkinter).

Funciones libres (sin estado) que arman los controles comunes del panel de
datos: campos etiquetados, combos, combo buscable y la tabla de bajantes. Se
extraen de `gui.app` para mantener la ventana principal enfocada en la logica
de calculo y no en la construccion de controles.
"""

from __future__ import annotations

import tkinter as tk
import unicodedata
from tkinter import ttk


def sin_acentos(s: str) -> str:
    """Minusculas y sin tildes, para buscar sin distinguir acentos."""
    n = unicodedata.normalize("NFD", s)
    return "".join(c for c in n if unicodedata.category(c) != "Mn").lower()


def campo(parent, etiqueta, valor, return_entry=False):
    """Fila 'etiqueta: [entry]'. Devuelve la var (o (var, entry))."""
    fila = ttk.Frame(parent); fila.pack(fill="x", pady=2)
    ttk.Label(fila, text=etiqueta, width=24).pack(side="left")
    var = tk.StringVar(value=valor)
    entry = ttk.Entry(fila, textvariable=var, width=14)
    entry.pack(side="right")
    return (var, entry) if return_entry else var


def combo(parent, etiqueta, valores, valor):
    """Fila 'etiqueta: [combo readonly]'. Devuelve la var."""
    fila = ttk.Frame(parent); fila.pack(fill="x", pady=2)
    ttk.Label(fila, text=etiqueta, width=24).pack(side="left")
    var = tk.StringVar(value=valor)
    ttk.Combobox(fila, textvariable=var, values=valores, width=18,
                 state="readonly").pack(side="right")
    return var


def combo_buscable(parent, etiqueta, valores, valor):
    """Combo editable con busqueda: al escribir filtra las opciones por
    subcadena (sin distinguir mayusculas ni acentos) y despliega la lista.

    Devuelve (var, combo). Pensado para listas largas como la de localidades.
    """
    fila = ttk.Frame(parent); fila.pack(fill="x", pady=2)
    ttk.Label(fila, text=etiqueta, width=24).pack(side="left")
    var = tk.StringVar(value=valor)
    combo_w = ttk.Combobox(fila, textvariable=var, values=list(valores),
                           width=18)
    combo_w.pack(side="right")
    todas = list(valores)

    def filtrar(event):
        # Las teclas de navegacion no deben re-filtrar (dejan usar la lista).
        if event.keysym in ("Up", "Down", "Return", "Escape", "Tab",
                             "Left", "Right"):
            return
        t = sin_acentos(var.get().strip())
        combo_w["values"] = ([v for v in todas if t in sin_acentos(v)]
                             if t else todas)
        try:                       # abrir el desplegable con lo filtrado
            combo_w.tk.call("ttk::combobox::Post", combo_w)
        except tk.TclError:
            pass

    # Al elegir una opcion, restaurar la lista completa para la proxima vez.
    combo_w.bind("<KeyRelease>", filtrar)
    combo_w.bind("<<ComboboxSelected>>",
                 lambda e: combo_w.configure(values=todas))
    return var, combo_w


def tabla_bajantes(parent):
    """Treeview de bajantes por tramo (una fila por bajada)."""
    cont = ttk.Frame(parent)
    cols = ("tramo", "aporte", "bajante", "cap", "ef", "verif")
    titulos = {"tramo": "Tramo", "aporte": "Aporte [l/s]",
               "bajante": "Bajante", "cap": "Capacidad [l/s]",
               "ef": "Eficiencia", "verif": "Verifica"}
    anchos = {"tramo": 70, "aporte": 90, "bajante": 80, "cap": 110,
              "ef": 80, "verif": 80}
    tv = ttk.Treeview(cont, columns=cols, show="headings", height=7)
    for c in cols:
        tv.heading(c, text=titulos[c])
        tv.column(c, width=anchos[c],
                  anchor="center" if c != "tramo" else "w")
    tv.tag_configure("ok", foreground="#1b7a3d")
    tv.tag_configure("nok", foreground="#b03030")
    ys = ttk.Scrollbar(cont, orient="vertical", command=tv.yview)
    tv.configure(yscrollcommand=ys.set)
    ys.pack(side="right", fill="y")
    tv.pack(fill="both", expand=True)
    return tv
