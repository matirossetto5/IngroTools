"""
Diálogos de la interfaz para el estudio paramétrico de correas
(`estudio_correas.py` + `excel_estudio.py`) y para la lista de perfiles de
stock (`predefinidos.leer_stock_texto`/`guardar_stock_texto`).

El estudio toma las cargas de una correa de referencia por ubicación
(`predefinidos.referencias_de_proyecto`): del proyecto abierto o de un
proyecto predefinido. Corre en segundo plano (`ui_progreso.DialogoProgreso`)
y muestra el resultado en una tabla antes de exportarlo a Excel.
"""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .estudio_correas import (
    ParametrosEstudio, FilaEstudio, ejecutar_estudio, parsear_lista_numeros,
    parsear_lista_perfiles, STOCK_POR_DEFECTO_TEXTO,
)
from .excel_estudio import escribir_estudio
from .predefinidos import (
    listar_predefinidos, cargar_predefinido, referencias_de_proyecto,
    leer_stock_texto, guardar_stock_texto,
)
from .proyecto import Proyecto
from .ui_progreso import DialogoProgreso

logger = logging.getLogger(__name__)

ORIGEN_PROYECTO = "Proyecto abierto"


def _texto_stock() -> str:
    return leer_stock_texto() or STOCK_POR_DEFECTO_TEXTO


class DialogoStock(tk.Toplevel):
    """Edita la lista de perfiles de stock del estudio (una designación por
    línea, p.ej. C180x60x20x1,60 o Z240x80x72x25x2,00). Se valida antes de
    guardar."""

    def __init__(self, master):
        super().__init__(master)
        self.title("Perfiles de stock del estudio")
        self.geometry("420x520")
        self.transient(master)
        self.grab_set()
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Una designación por línea: C h×b×c×t o Z h×b1×b2×c×t [mm]. "
                            "Las líneas que empiezan con # se ignoran.",
                  foreground="#666", wraplength=390, justify="left").pack(anchor="w")
        self.txt = tk.Text(frm, wrap="none", height=24)
        self.txt.pack(fill="both", expand=True, pady=6)
        self.txt.insert("1.0", _texto_stock())
        botones = ttk.Frame(frm)
        botones.pack(fill="x")
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Guardar", command=self._guardar).pack(side="right", padx=6)
        ttk.Button(botones, text="Restaurar lista original",
                   command=self._restaurar).pack(side="left")

    def _restaurar(self):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", STOCK_POR_DEFECTO_TEXTO)

    def _guardar(self):
        texto = self.txt.get("1.0", "end")
        try:
            perfiles = parsear_lista_perfiles(texto)
            if not perfiles:
                raise ValueError("La lista está vacía.")
        except ValueError as exc:
            messagebox.showerror("Lista inválida", str(exc), parent=self)
            return
        guardar_stock_texto(texto)
        messagebox.showinfo("Perfiles de stock", f"Lista guardada ({len(perfiles)} perfiles).", parent=self)
        self.destroy()


class DialogoEstudio(tk.Toplevel):
    """Parámetros del estudio, ejecución en segundo plano, tabla de
    resultados y exportación a Excel."""

    def __init__(self, master, proyecto: Proyecto):
        super().__init__(master)
        self.proyecto = proyecto
        self.title("Estudio de correas — solución más liviana por m²")
        self.geometry("980x640")
        self.transient(master)
        self._filas: list[FilaEstudio] = []
        self._parametros: ParametrosEstudio | None = None
        self._referencias: list[dict] = []
        self._titulo = ""

        d = ParametrosEstudio(stock=[])
        f = ttk.Frame(self, padding=10)
        f.pack(fill="x")

        ttk.Label(f, text="Cargas de:").grid(row=0, column=0, sticky="w")
        self.v_origen = tk.StringVar(value=ORIGEN_PROYECTO)
        ttk.Combobox(f, textvariable=self.v_origen, state="readonly", width=46,
                     values=[ORIGEN_PROYECTO] + listar_predefinidos()).grid(
            row=0, column=1, columnspan=3, sticky="w", pady=2)
        ttk.Label(f, text="(una correa de referencia por ubicación: la primera de cada tipo)",
                  foreground="#666").grid(row=0, column=4, sticky="w", padx=6)

        self.v_luces = tk.StringVar(value=" ".join(f"{v:g}" for v in d.luces_m))
        self.v_seps = tk.StringVar(value=" ".join(f"{v:g}" for v in d.separaciones_m))
        self.v_max_tillas = tk.IntVar(value=d.max_tillas)
        self.v_c = tk.BooleanVar(value="C" in d.tipos)
        self.v_z = tk.BooleanVar(value="Z" in d.tipos)
        ttk.Label(f, text="Luces entre pórticos [m]:").grid(row=1, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v_luces, width=30).grid(row=1, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Separaciones entre correas [m]:").grid(row=2, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v_seps, width=30).grid(row=2, column=1, sticky="w", pady=2)
        ttk.Label(f, text="(separadas por espacios o ';')", foreground="#666").grid(
            row=1, column=2, sticky="w", padx=6)
        ttk.Label(f, text="Tipos:").grid(row=3, column=0, sticky="w")
        tipos = ttk.Frame(f)
        tipos.grid(row=3, column=1, sticky="w")
        ttk.Checkbutton(tipos, text="C (simplemente apoyada)", variable=self.v_c).pack(side="left")
        ttk.Checkbutton(tipos, text="Z (continua con empalme)", variable=self.v_z).pack(side="left", padx=8)
        ttk.Label(f, text="Máximo de tillas por luz:").grid(row=4, column=0, sticky="w")
        ttk.Spinbox(f, from_=0, to=12, textvariable=self.v_max_tillas, width=6).grid(
            row=4, column=1, sticky="w", pady=2)

        botones = ttk.Frame(f)
        botones.grid(row=5, column=0, columnspan=5, sticky="w", pady=(8, 0))
        ttk.Button(botones, text="Perfiles de stock...", command=lambda: DialogoStock(self)).pack(side="left")
        ttk.Button(botones, text="Ejecutar estudio", command=self._ejecutar).pack(side="left", padx=6)
        self.btn_excel = ttk.Button(botones, text="Exportar a Excel...", command=self._exportar,
                                    state="disabled")
        self.btn_excel.pack(side="left")

        cols = ("ubicacion", "tipo", "luz", "sep", "perfil", "tillas", "kg_m2", "ratio", "gobernante")
        titulos = ["Ubicación", "Tipo", "Luz [m]", "Sep. [m]", "Sección adoptada", "Tillas",
                   "Total [kg/m²]", "Ratio", "Verificación gobernante / observaciones"]
        anchos = [110, 45, 60, 60, 170, 50, 90, 60, 300]
        self.tree = ttk.Treeview(self, columns=cols, show="headings")
        for c, t, a in zip(cols, titulos, anchos):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=a, anchor="w" if c in ("ubicacion", "perfil", "gobernante") else "center")
        self.tree.tag_configure("mejor", font=("", 9, "bold"))
        self.tree.tag_configure("sin", foreground="#B00020")
        self.tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.v_estado = tk.StringVar(value="Elegí los parámetros y presioná Ejecutar estudio.")
        ttk.Label(self, textvariable=self.v_estado, anchor="w", relief="sunken",
                  padding=(6, 2)).pack(side="bottom", fill="x")

    def _leer_parametros(self) -> tuple[ParametrosEstudio, list[dict], str]:
        tipos = [t for t, v in (("C", self.v_c), ("Z", self.v_z)) if v.get()]
        if not tipos:
            raise ValueError("Elegí al menos un tipo de perfil (C y/o Z).")
        stock = parsear_lista_perfiles(_texto_stock())
        if not any(s.tipo in tipos for s in stock):
            raise ValueError("La lista de perfiles de stock no tiene perfiles del tipo elegido.")
        try:
            max_tillas = int(self.v_max_tillas.get())
        except (tk.TclError, ValueError):
            raise ValueError("Máximo de tillas: tiene que ser un número entero.") from None
        p = ParametrosEstudio(
            luces_m=parsear_lista_numeros(self.v_luces.get()),
            separaciones_m=parsear_lista_numeros(self.v_seps.get()),
            tipos=tipos, stock=stock, max_tillas=max(0, max_tillas),
        )
        origen = self.v_origen.get()
        if origen == ORIGEN_PROYECTO:
            refs, titulo = referencias_de_proyecto(self.proyecto), self.proyecto.nombre_proyecto
        else:
            refs, titulo = referencias_de_proyecto(cargar_predefinido(origen)), origen
        if not refs:
            raise ValueError("El proyecto elegido no tiene correas: agregá al menos una "
                             "(sus cargas son la base del estudio).")
        return p, refs, titulo

    def _ejecutar(self):
        try:
            p, refs, titulo = self._leer_parametros()
        except (ValueError, KeyError) as exc:
            messagebox.showerror("Parámetros inválidos", str(exc), parent=self)
            return
        por_ubicacion = {r["ubicacion"]: r["caso"] for r in refs}

        def al_terminar(filas):
            self._filas, self._parametros, self._referencias, self._titulo = filas, p, refs, titulo
            self._mostrar(filas)
            self.btn_excel.configure(state="normal")

        def al_fallar(exc):
            messagebox.showerror("Error en el estudio", str(exc), parent=self)
            self.v_estado.set(f"Error: {exc}")

        self.v_estado.set("Calculando...")
        DialogoProgreso(self, "Estudio de correas",
                        lambda progreso: ejecutar_estudio(por_ubicacion, p, progreso),
                        al_terminar, al_fallar,
                        al_cancelar=lambda: self.v_estado.set("Estudio cancelado."))

    def _mostrar(self, filas: list[FilaEstudio]):
        for item in self.tree.get_children():
            self.tree.delete(item)
        # La opción más liviana de cada (ubicación, luz) entre C y Z, en negrita.
        mejor: dict[tuple, FilaEstudio] = {}
        for f in filas:
            if f.tiene_solucion:
                clave = (f.ubicacion, f.luz_m)
                if clave not in mejor or f.total_kg_m2 < mejor[clave].total_kg_m2:
                    mejor[clave] = f
        for f in filas:
            if f.tiene_solucion:
                tags = ("mejor",) if mejor.get((f.ubicacion, f.luz_m)) is f else ()
                valores = (f.ubicacion, f.tipo, f"{f.luz_m:g}", f"{f.separacion_m:g}", f.perfil.nombre,
                           f.n_tillas, f"{f.total_kg_m2:.2f}", f"{f.ratio:.3f}", f.gobernante)
            else:
                tags = ("sin",)
                valores = (f.ubicacion, f.tipo, f"{f.luz_m:g}", f"{f.separacion_m:g}", "—", "—", "—", "—",
                           f.observaciones)
            self.tree.insert("", "end", values=valores, tags=tags)
        n_sin = sum(1 for f in filas if not f.tiene_solucion)
        self.v_estado.set(f"{len(filas)} casos — {len(filas) - n_sin} con solución"
                          + (f", {n_sin} sin perfil que verifique" if n_sin else "")
                          + ". En negrita: la opción más liviana de cada ubicación y luz.")

    def _exportar(self):
        if not self._filas or self._parametros is None:
            return
        ruta = filedialog.asksaveasfilename(
            parent=self, defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
            initialfile=f"Estudio de correas - {self._titulo}.xlsx")
        if not ruta:
            return
        try:
            escribir_estudio(ruta, self._filas, self._parametros, self._referencias, self._titulo)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error exportando el estudio")
            messagebox.showerror("Error al exportar", str(exc), parent=self)
            return
        self.v_estado.set(f"Estudio exportado: {ruta}")
        messagebox.showinfo("Estudio exportado", f"Excel generado en:\n{ruta}", parent=self)
