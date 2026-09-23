"""
Render de la memoria de calculo en la interfaz.

La memoria llega como lista de segmentos (etiqueta, texto). Las lineas de
ecuacion (etiquetas de `MATH_ESTILO`) se dibujan como notacion matematica real
(fracciones, super/subindices) en un Canvas embebido (`gui.mathtext`); el resto
se inserta como texto con su tag de color. Se extrae de `gui.app` para separar
la presentacion de la memoria de la logica de la ventana.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from gui import mathtext


# Fondo del panel de memoria (comparte color con los Canvas de formulas).
MEM_BG = "#fbfcfe"

# Etiquetas cuyo contenido es una ecuacion matematica: se dibujan en un Canvas
# con fracciones / superindices / subindices reales.  (color, negrita).
MATH_ESTILO = {
    "formula": ("#7a869a", False),
    "calculo": ("#3a4a58", False),
    "resultado": ("#0b6e4f", True),
}


def texto(parent):
    """Panel de memoria (Text con scroll) con los estilos ya configurados."""
    cont = ttk.Frame(parent)
    cont.pack(fill="both", expand=True)
    t = tk.Text(cont, wrap="none", font=("Consolas", 10),
                background=MEM_BG, foreground="#26323d",
                padx=14, pady=12, spacing1=1, spacing3=1,
                borderwidth=0, highlightthickness=0, cursor="arrow")
    ys = ttk.Scrollbar(cont, orient="vertical", command=t.yview)
    xs = ttk.Scrollbar(cont, orient="horizontal", command=t.xview)
    t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    ys.pack(side="right", fill="y")
    xs.pack(side="bottom", fill="x")
    t.pack(fill="both", expand=True)
    configurar_tags(t)
    return t


def configurar_tags(t):
    """Estilos visuales de la memoria (colores, fuentes, resaltados)."""
    base = ("Consolas", 10)
    t.tag_configure("bar", foreground="#c3d0dd")
    t.tag_configure("titulo", font=("Segoe UI", 12, "bold"),
                    foreground="#0d3b66", justify="center", spacing3=4)
    t.tag_configure("secbar", foreground="#8fb0cf")
    t.tag_configure("seccion", font=("Segoe UI", 10, "bold"),
                    foreground="#ffffff", background="#1a4d7a",
                    spacing1=3, spacing3=3)
    t.tag_configure("dato", font=base, foreground="#33424f")
    t.tag_configure("sub", font=("Segoe UI", 10, "bold"),
                    foreground="#12507e", spacing1=2)
    t.tag_configure("formula", font=("Consolas", 10, "italic"),
                    foreground="#7a869a")
    t.tag_configure("calculo", font=base, foreground="#3a4a58")
    t.tag_configure("resultado", font=("Consolas", 10, "bold"),
                    foreground="#0b6e4f")
    t.tag_configure("nota", font=("Segoe UI", 9, "italic"),
                    foreground="#9a7b2e")
    t.tag_configure("ok", font=("Segoe UI", 10, "bold"),
                    foreground="#1b7a3d", background="#e4f5e9",
                    spacing1=2, spacing3=2)
    t.tag_configure("nok", font=("Segoe UI", 10, "bold"),
                    foreground="#b03030", background="#fbe7e7",
                    spacing1=2, spacing3=2)


def render_memoria(widget, segmentos):
    """Vuelca la memoria por segmentos en `widget`, cada uno con su estilo.

    Las lineas de ecuacion se dibujan como notacion matematica real
    (fracciones / superindices / subindices) en un Canvas embebido; el resto
    se inserta como texto con su tag de color.
    """
    widget.config(state="normal")
    widget.delete("1.0", "end")
    for tag, texto_seg in segmentos:
        estilo = MATH_ESTILO.get(tag)
        if estilo and texto_seg.strip():
            color, bold = estilo
            # Sangria: el marcado trae espacios de indent al principio.
            sangria = len(texto_seg) - len(texto_seg.lstrip(" "))
            widget.insert("end", " " * sangria)
            cv = mathtext.render(widget, texto_seg.strip(), color=color,
                                 bold=bold, size=13, bg=MEM_BG)
            widget.window_create("end", window=cv, pady=1)
            widget.insert("end", "\n")
        else:
            widget.insert("end", texto_seg + "\n", tag)
    widget.config(state="disabled")
