"""
Interfaz de escritorio — Proyectos y Fundaciones.

Dos pantallas:
  - `PantallaInicio`: lista los proyectos guardados (uno por archivo .json en
    `fundar.core.proyecto.carpeta_por_defecto()`), permite crear uno nuevo o
    abrir uno existente (de esa carpeta o de cualquier otra).
  - `VentanaProyecto`: dentro de un proyecto, una sidebar con sus fundaciones
    (agregar/duplicar/renombrar/eliminar) y, a la derecha, una única
    instancia embebida de `fundar.ui.app.FundarApp` que se repuebla con los
    datos de la fundación seleccionada.

Ejecutar:  python run_ui.py
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from ..core.proyecto import (
    Fundacion, Grilla, Proyecto, TipoFundacion, cargar, carpeta_por_defecto,
    etiqueta_eje_x, etiqueta_eje_y, guardar, listar_proyectos,
)
from ..reporte.memoria import memoria_pdf_proyecto, memoria_docx_proyecto
from . import controlador as ctrl
from . import dialogos
from .app import ACENTO, BG, HEADER, MUTED, FundarApp, aplicar_icono_ventana
from .app_combinada import FundarAppCombinada


def _sanear_nombre_archivo(nombre: str) -> str:
    limpio = "".join(c if c.isalnum() or c in " -_" else "_" for c in nombre).strip()
    return limpio.replace(" ", "_") or "proyecto"


class _DialogoProyecto(tk.Toplevel):
    """Formulario modal para los datos de portada de un proyecto (nombre
    opcional, cliente, obra, profesional, matrícula, logo)."""

    def __init__(self, master, titulo: str, valores: dict | None = None,
                 pedir_nombre: bool = True) -> None:
        super().__init__(master)
        self.title(titulo)
        self.configure(bg=BG)
        self.resultado: dict | None = None
        self.resizable(False, False)
        self.transient(master)

        valores = valores or {}
        campos = []
        if pedir_nombre:
            campos.append(("nombre", "Nombre del proyecto"))
        campos += [
            ("cliente", "Cliente"),
            ("obra", "Obra"),
            ("ingeniero", "Ingeniero / profesional"),
            ("matricula", "Matrícula"),
        ]
        frm = ttk.Frame(self, padding=16)
        frm.pack(fill="both", expand=True)
        self._vars: dict[str, tk.StringVar] = {}
        for i, (clave, etiqueta) in enumerate(campos):
            ttk.Label(frm, text=f"{etiqueta}:").grid(row=i, column=0, sticky="w", pady=4)
            v = tk.StringVar(value=valores.get(clave, ""))
            ttk.Entry(frm, textvariable=v, width=36).grid(
                row=i, column=1, columnspan=2, pady=4, padx=(8, 0))
            self._vars[clave] = v

        fila_logo = len(campos)
        ttk.Label(frm, text="Logo (opcional):").grid(row=fila_logo, column=0, sticky="w", pady=4)
        self._logo = tk.StringVar(value=valores.get("logo_path", ""))
        ttk.Entry(frm, textvariable=self._logo, width=24, state="readonly").grid(
            row=fila_logo, column=1, sticky="w", padx=(8, 4))
        ttk.Button(frm, text="Elegir…", command=self._elegir_logo).grid(row=fila_logo, column=2)

        botones = ttk.Frame(frm)
        botones.grid(row=fila_logo + 1, column=0, columnspan=3, pady=(16, 0), sticky="e")
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(botones, text="Aceptar", command=self._aceptar).pack(side="right")
        self.bind("<Return>", lambda ev: self._aceptar())
        self.bind("<Escape>", lambda ev: self.destroy())

        self.update_idletasks()
        self.grab_set()
        self.wait_window()

    def _elegir_logo(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Elegir logo", parent=self,
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg"), ("Todos", "*.*")])
        if ruta:
            self._logo.set(ruta)

    def _aceptar(self) -> None:
        datos = {clave: v.get().strip() for clave, v in self._vars.items()}
        datos["logo_path"] = self._logo.get().strip()
        if "nombre" in datos and not datos["nombre"]:
            messagebox.showerror("Proyecto", "El nombre del proyecto no puede estar vacío.",
                                 parent=self)
            return
        self.resultado = datos
        self.destroy()


class _DialogoTipoFundacion(tk.Toplevel):
    """Selector modal del tipo de fundación a agregar."""

    def __init__(self, master) -> None:
        super().__init__(master)
        self.title("Tipo de fundación")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master)
        self.resultado: TipoFundacion | None = None

        frm = ttk.Frame(self, padding=16)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Elegí el tipo de fundación a calcular:",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))
        self._var = tk.StringVar(value=TipoFundacion.ZAPATA_AISLADA.value)
        for tipo in TipoFundacion:
            texto = tipo.etiqueta if tipo.implementado else f"{tipo.etiqueta} (en desarrollo)"
            ttk.Radiobutton(frm, text=texto, value=tipo.value, variable=self._var).pack(
                anchor="w", pady=2)

        botones = ttk.Frame(frm)
        botones.pack(fill="x", pady=(16, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(botones, text="Aceptar", command=self._aceptar).pack(side="right")
        self.bind("<Return>", lambda ev: self._aceptar())
        self.bind("<Escape>", lambda ev: self.destroy())

        self.update_idletasks()
        self.grab_set()
        self.wait_window()

    def _aceptar(self) -> None:
        self.resultado = TipoFundacion(self._var.get())
        self.destroy()


def _parsear_separaciones(texto: str) -> list[float]:
    """Convierte "4, 5, 4" (coma, punto y coma o espacios) en [4.0, 5.0, 4.0].
    Ignora tokens no numéricos y valores <= 0."""
    tokens = texto.replace(";", " ").replace(",", " ").split()
    seps: list[float] = []
    for t in tokens:
        try:
            v = float(t)
        except ValueError:
            continue
        if v > 0:
            seps.append(v)
    return seps


def _fmt_separaciones(seps: list[float]) -> str:
    return ", ".join(f"{s:g}" for s in seps)


class PanelGrilla(ttk.Frame):
    """Editor del plano de replanteo (grilla de ejes) del proyecto.

    Se embebe en la ventana de proyecto igual que los paneles de fundación.
    Permite ingresar las separaciones entre ejes (X e Y) y, haciendo clic en
    cada intersección, asignarle una de las fundaciones del proyecto. Muestra
    el dibujo del plano y el cómputo (cantidad de cada fundación). La `Grilla`
    se modifica in situ (es la misma instancia de `proyecto.grilla`)."""

    def __init__(self, master, grilla: Grilla, get_nombres) -> None:
        super().__init__(master, padding=10)
        self._grilla = grilla
        self._get_nombres = get_nombres          # () -> list[str] (fundaciones)
        self._xs: list[float] = []
        self._ys: list[float] = []
        # Vista actual (límites de zoom/paneo) como (x0, x1, y0, y1), o None
        # para "ajustar" automáticamente al plano completo.
        self._vista: tuple[float, float, float, float] | None = None
        self._pan: dict | None = None            # estado de arrastre (paneo)
        self._construir()

    # ---- interfaz mínima común a los paneles (no-op acá) ---------------
    def set_meta_proyecto(self, meta: dict) -> None:
        pass

    def _construir(self) -> None:
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        ttk.Label(self, text="Plano de fundaciones",
                  font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(self, style="Muted.TLabel", text=(
            "Ingresá las separaciones entre ejes (en metros, separadas por comas). "
            "Los ejes se rotulan A, B, C… en X y 1, 2, 3… en Y. Hacé clic en una "
            "intersección para asignarle una fundación.")).pack(anchor="w", pady=(0, 8))

        ctr = ttk.Frame(self)
        ctr.pack(fill="x", pady=(0, 6))
        ttk.Label(ctr, text="Separaciones X (ejes A, B, C…):").grid(
            row=0, column=0, sticky="w", pady=3)
        self._var_x = tk.StringVar(value=_fmt_separaciones(self._grilla.sep_x))
        ttk.Entry(ctr, textvariable=self._var_x, width=42).grid(
            row=0, column=1, sticky="w", padx=(8, 0), pady=3)
        ttk.Label(ctr, text="Separaciones Y (ejes 1, 2, 3…):").grid(
            row=1, column=0, sticky="w", pady=3)
        self._var_y = tk.StringVar(value=_fmt_separaciones(self._grilla.sep_y))
        ttk.Entry(ctr, textvariable=self._var_y, width=42).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=3)
        ttk.Button(ctr, text="Actualizar grilla", command=self._actualizar_ejes).grid(
            row=0, column=2, rowspan=2, padx=(12, 0))

        # Barra de zoom / escala del plano.
        barra_zoom = ttk.Frame(self)
        barra_zoom.pack(fill="x", pady=(2, 0))
        ttk.Label(barra_zoom, text="Vista:", style="Muted.TLabel").pack(side="left")
        ttk.Button(barra_zoom, text="Acercar  +", width=10,
                   command=lambda: self._zoom(0.8)).pack(side="left", padx=(6, 2))
        ttk.Button(barra_zoom, text="Alejar  −", width=10,
                   command=lambda: self._zoom(1.25)).pack(side="left", padx=2)
        ttk.Button(barra_zoom, text="Ajustar", width=10,
                   command=self._ajustar_vista).pack(side="left", padx=2)
        ttk.Label(barra_zoom, style="Muted.TLabel", text=(
            "  (rueda del mouse para acercar/alejar, arrastrar para desplazar)")
        ).pack(side="left", padx=(6, 0))

        self._fig = Figure(figsize=(7.4, 5.0), dpi=100, facecolor="white")
        self._ax = self._fig.add_subplot(111)
        self._canvas = FigureCanvasTkAgg(self._fig, master=self)
        self._canvas.get_tk_widget().pack(fill="both", expand=True, pady=(4, 4))
        # Clic (sin arrastre) asigna fundación; arrastrar desplaza (paneo);
        # la rueda acerca/aleja centrado en el cursor.
        self._canvas.mpl_connect("button_press_event", self._on_press)
        self._canvas.mpl_connect("motion_notify_event", self._on_motion)
        self._canvas.mpl_connect("button_release_event", self._on_release)
        self._canvas.mpl_connect("scroll_event", self._on_scroll)

        self._lbl_conteo = ttk.Label(self, style="Muted.TLabel", text="")
        self._lbl_conteo.pack(anchor="w", pady=(2, 0))

        self._redibujar()

    # ---- edición de ejes ----------------------------------------------
    def _actualizar_ejes(self) -> None:
        self._grilla.sep_x = _parsear_separaciones(self._var_x.get())
        self._grilla.sep_y = _parsear_separaciones(self._var_y.get())
        self._var_x.set(_fmt_separaciones(self._grilla.sep_x))
        self._var_y.set(_fmt_separaciones(self._grilla.sep_y))
        self._grilla.podar()   # descarta nudos de ejes que ya no existen
        self._vista = None     # cambió la geometría: reajustar la vista
        self._redibujar()

    def refrescar(self) -> None:
        """Re-lee separaciones y fundaciones y redibuja (al mostrar el panel,
        p. ej. tras agregar/renombrar/eliminar fundaciones)."""
        self._var_x.set(_fmt_separaciones(self._grilla.sep_x))
        self._var_y.set(_fmt_separaciones(self._grilla.sep_y))
        self._redibujar()

    # ---- dibujo / interacción -----------------------------------------
    def _redibujar(self, ajustar_layout: bool = True) -> None:
        from ..reporte.grilla import dibujar_grilla

        nombres = self._get_nombres()
        self._xs = self._grilla.posiciones_x()
        self._ys = self._grilla.posiciones_y()
        # Le pasamos la vista actual (zoom/paneo) para que los rótulos de eje,
        # las cotas y los marcadores se anclen a los bordes visibles y no
        # crezcan/achiquen con el zoom. Si `self._vista` es None encuadra el
        # plano completo (ajuste automático).
        dibujar_grilla(self._ax, self._grilla, nombres, con_leyenda=True,
                       vista=self._vista)
        # `tight_layout` solo hace falta cuando cambia la geometría o la
        # ventana; en zoom/paneo se evita porque es costoso y no aporta.
        if ajustar_layout:
            self._fig.tight_layout()
        self._canvas.draw_idle()
        self._actualizar_conteo(nombres)

    # ---- zoom / paneo / escala ----------------------------------------
    def _ajustar_vista(self) -> None:
        """Vuelve a encuadrar el plano completo (deshace zoom/paneo)."""
        self._vista = None
        self._redibujar()

    def _zoom(self, factor: float, cx: float | None = None,
              cy: float | None = None) -> None:
        """Escala la vista por `factor` (<1 acerca, >1 aleja) alrededor de
        (cx, cy) en coordenadas de datos; si no se dan, usa el centro. Redibuja
        para que rótulos y cotas se reajusten al nuevo encuadre."""
        x0, x1 = self._ax.get_xlim()
        y0, y1 = self._ax.get_ylim()
        if cx is None:
            cx = (x0 + x1) / 2
        if cy is None:
            cy = (y0 + y1) / 2
        self._vista = (cx - (cx - x0) * factor, cx + (x1 - cx) * factor,
                       cy - (cy - y0) * factor, cy + (y1 - cy) * factor)
        self._redibujar(ajustar_layout=False)

    def _on_scroll(self, event) -> None:
        if event.inaxes is not self._ax or event.xdata is None:
            return
        factor = 0.83 if event.button == "up" else 1.2   # up = acercar
        self._zoom(factor, event.xdata, event.ydata)

    def _actualizar_conteo(self, nombres) -> None:
        conteo = self._grilla.conteo(set(nombres))
        if not conteo:
            self._lbl_conteo.configure(text="Cómputo: (todavía no hay fundaciones asignadas)")
            return
        partes = [f"{n} ×{c}" for n, c in conteo.items()]
        total = sum(conteo.values())
        self._lbl_conteo.configure(
            text="Cómputo:  " + "    ".join(partes) + f"    —    Total: {total}")

    def _nudo_mas_cercano(self, xd: float, yd: float):
        """Índice (i, j) del nudo más cercano al punto (xd, yd) en coordenadas
        de datos, o None si el clic quedó lejos de todo nudo."""
        if not self._xs or not self._ys:
            return None
        i = min(range(len(self._xs)), key=lambda k: abs(self._xs[k] - xd))
        j = min(range(len(self._ys)), key=lambda k: abs(self._ys[k] - yd))
        # Tolerancia: la mitad de la menor separación (o un valor base si hay
        # un solo eje en algún sentido).
        seps = [s for s in (self._grilla.sep_x + self._grilla.sep_y) if s > 0]
        tol = (min(seps) / 2) if seps else 1.0
        if abs(self._xs[i] - xd) <= tol and abs(self._ys[j] - yd) <= tol:
            return i, j
        return None

    def _on_press(self, event) -> None:
        """Inicio de un posible clic o arrastre: registra el punto de partida
        (en píxeles y en datos) y el nudo bajo el cursor."""
        if event.inaxes is not self._ax or event.xdata is None:
            self._pan = None
            return
        self._pan = {
            "x_px": event.x, "y_px": event.y,
            "xlim": self._ax.get_xlim(), "ylim": self._ax.get_ylim(),
            "movido": False, "boton": event.button,
            "nudo": self._nudo_mas_cercano(event.xdata, event.ydata),
            "gui": event,
        }

    def _on_motion(self, event) -> None:
        """Arrastre: desplaza la vista (paneo) una vez superado un umbral
        mínimo de movimiento, para no confundirlo con un clic."""
        if self._pan is None or event.x is None or event.y is None:
            return
        dx_px = event.x - self._pan["x_px"]
        dy_px = event.y - self._pan["y_px"]
        if not self._pan["movido"]:
            if abs(dx_px) < 3 and abs(dy_px) < 3:
                return
            self._pan["movido"] = True
        bbox = self._ax.get_window_extent()
        if not bbox.width or not bbox.height:
            return
        x0, x1 = self._pan["xlim"]
        y0, y1 = self._pan["ylim"]
        x_por_px = (x1 - x0) / bbox.width
        y_por_px = (y1 - y0) / bbox.height
        self._vista = (x0 - dx_px * x_por_px, x1 - dx_px * x_por_px,
                       y0 - dy_px * y_por_px, y1 - dy_px * y_por_px)
        # Redibujar (sin relayout) para que rótulos y cotas queden anclados a
        # los bordes de la vista mientras se desplaza el plano.
        self._redibujar(ajustar_layout=False)

    def _on_release(self, event) -> None:
        """Fin del gesto: si no hubo arrastre, se trata como clic (asigna
        fundación); si hubo, ya se paneó y no se hace nada más."""
        pan = self._pan
        self._pan = None
        if pan is None or pan["movido"]:
            return
        if pan["boton"] != 1 or pan["nudo"] is None:
            return
        self._menu_asignar(pan["nudo"], pan["gui"])

    def _menu_asignar(self, nudo, event) -> None:
        i, j = nudo
        nombres = self._get_nombres()
        etiqueta = f"{etiqueta_eje_x(i)}-{etiqueta_eje_y(j)}"
        actual = self._grilla.asignada(i, j)
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label=f"Eje {etiqueta}", state="disabled")
        menu.add_separator()
        if not nombres:
            menu.add_command(label="(el proyecto no tiene fundaciones)", state="disabled")
        for nombre in nombres:
            marca = "✓ " if nombre == actual else "   "
            menu.add_command(label=marca + nombre,
                             command=lambda n=nombre: self._asignar(i, j, n))
        menu.add_separator()
        menu.add_command(label="Quitar asignación",
                         command=lambda: self._asignar(i, j, None))
        # Posicionar el menú donde ocurrió el clic (event.guiEvent trae el
        # evento tk con x_root/y_root; si no, se usa el puntero).
        try:
            x_root = event.guiEvent.x_root
            y_root = event.guiEvent.y_root
        except AttributeError:
            x_root = self.winfo_pointerx()
            y_root = self.winfo_pointery()
        menu.tk_popup(int(x_root), int(y_root))

    def _asignar(self, i, j, nombre) -> None:
        self._grilla.asignar(i, j, nombre)
        self._redibujar()


class PantallaInicio(tk.Tk):
    """Pantalla de entrada: lista/crea/abre proyectos."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Ingroma Fundar — Proyectos")
        self.geometry("640x440")
        self.minsize(520, 360)
        self.configure(bg=BG)
        aplicar_icono_ventana(self)
        self._rutas: list[str] = []
        self._construir()
        self._refrescar()

    def _construir(self) -> None:
        menubar = tk.Menu(self)
        archivo = tk.Menu(menubar, tearoff=False)
        archivo.add_command(label="Nuevo proyecto", command=self._nuevo)
        archivo.add_command(label="Abrir proyecto…", command=self._abrir_dialogo)
        archivo.add_command(label="Abrir seleccionado", command=self._abrir_seleccion)
        archivo.add_separator()
        archivo.add_command(label="Salir", command=self.destroy)
        menubar.add_cascade(label="Archivo", menu=archivo)
        self.config(menu=menubar)

        h = tk.Frame(self, bg=HEADER, height=58)
        h.pack(side="top", fill="x")
        h.pack_propagate(False)
        tk.Label(h, text="Ingroma Fundar", bg=HEADER, fg="white",
                 font=("Segoe UI Semibold", 16)).pack(side="left", padx=(18, 8), pady=8)
        tk.Label(h, text="Proyectos de fundaciones", bg=HEADER, fg="#9fb3c8",
                 font=("Segoe UI", 10)).pack(side="left", pady=(14, 8))

        cuerpo = ttk.Frame(self, padding=16)
        cuerpo.pack(fill="both", expand=True)
        ttk.Label(cuerpo, text="Proyectos guardados", font=("Segoe UI", 11, "bold")).pack(
            anchor="w")
        marco_lista = ttk.Frame(cuerpo)
        marco_lista.pack(fill="both", expand=True, pady=(6, 12))
        self._lista = tk.Listbox(marco_lista, font=("Segoe UI", 10), activestyle="none")
        ys = ttk.Scrollbar(marco_lista, orient="vertical", command=self._lista.yview)
        self._lista.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self._lista.pack(side="left", fill="both", expand=True)
        self._lista.bind("<Double-Button-1>", self._abrir_seleccion)

        botones = ttk.Frame(cuerpo)
        botones.pack(fill="x")
        ttk.Button(botones, text="Nuevo proyecto", command=self._nuevo).pack(side="left")
        ttk.Button(botones, text="Abrir proyecto…", command=self._abrir_dialogo).pack(
            side="left", padx=6)
        ttk.Button(botones, text="Abrir seleccionado", command=self._abrir_seleccion).pack(
            side="left")
        ttk.Label(cuerpo, style="Muted.TLabel",
                  text=f"Carpeta: {carpeta_por_defecto()}").pack(anchor="w", pady=(10, 0))

    def _refrescar(self) -> None:
        self._lista.delete(0, "end")
        self._rutas = listar_proyectos()
        for ruta in self._rutas:
            self._lista.insert("end", os.path.splitext(os.path.basename(ruta))[0])
        if not self._rutas:
            self._lista.insert("end", "  (todavía no hay proyectos guardados)")

    def _nuevo(self) -> None:
        dlg = _DialogoProyecto(self, "Nuevo proyecto", pedir_nombre=True)
        if not dlg.resultado:
            return
        d = dlg.resultado
        proy = Proyecto(nombre=d["nombre"], cliente=d["cliente"], obra=d["obra"],
                        ingeniero=d["ingeniero"], matricula=d["matricula"],
                        logo_path=d["logo_path"])
        ruta = filedialog.asksaveasfilename(
            title="Guardar proyecto como…", parent=self,
            initialdir=carpeta_por_defecto(),
            initialfile=_sanear_nombre_archivo(d["nombre"]) + ".json",
            defaultextension=".json",
            filetypes=[("Proyecto Ingroma Fundar", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            guardar(proy, ruta)
        except Exception as exc:
            messagebox.showerror("Proyecto", f"No se pudo crear el proyecto:\n{exc}")
            return
        self._abrir_proyecto(proy, ruta)

    def _abrir_dialogo(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Abrir proyecto", initialdir=carpeta_por_defecto(),
            filetypes=[("Proyecto Ingroma Fundar", "*.json"), ("Todos", "*.*")])
        if ruta:
            self._abrir_ruta(ruta)

    def _abrir_seleccion(self, _ev=None) -> None:
        sel = self._lista.curselection()
        if not sel or sel[0] >= len(self._rutas):
            return
        self._abrir_ruta(self._rutas[sel[0]])

    def _abrir_ruta(self, ruta: str) -> None:
        try:
            proy = cargar(ruta)
        except Exception as exc:
            messagebox.showerror("Proyecto", f"No se pudo abrir el proyecto:\n{exc}")
            return
        self._abrir_proyecto(proy, ruta)

    def _abrir_proyecto(self, proy: Proyecto, ruta: str) -> None:
        self.destroy()
        VentanaProyecto(proy, ruta).mainloop()


class VentanaProyecto(tk.Tk):
    """Ventana de un proyecto abierto: sidebar de fundaciones + editor."""

    def __init__(self, proyecto: Proyecto, ruta: str) -> None:
        super().__init__()
        self.proyecto = proyecto
        self.ruta = ruta
        self._idx_actual: int | None = None
        self.title(f"Ingroma Fundar — {proyecto.nombre}")
        self.geometry("1320x880")
        self.minsize(1150, 760)
        self.configure(bg=BG)
        aplicar_icono_ventana(self)
        if not self.proyecto.fundaciones:
            self.proyecto.fundaciones.append(Fundacion(
                nombre="Fundación 1", campos=ctrl.campos_por_defecto(),
                hipotesis=ctrl.hipotesis_por_defecto()))
        self._construir()
        self._refrescar_lista()
        self._seleccionar(0)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)

    # ==== Construcción ==================================================
    def _construir(self) -> None:
        menubar = tk.Menu(self)
        archivo = tk.Menu(menubar, tearoff=False)
        archivo.add_command(label="Guardar", command=self._guardar, accelerator="Ctrl+S")
        archivo.add_command(label="Guardar como…", command=self._guardar_como)
        archivo.add_separator()
        archivo.add_command(label="Datos del proyecto…", command=self._editar_datos)
        archivo.add_command(label="Exportar informe del proyecto (PDF)",
                             command=self._exportar_proyecto_pdf)
        archivo.add_command(label="Exportar informe del proyecto (Word)",
                             command=self._exportar_proyecto_docx)
        archivo.add_separator()
        archivo.add_command(label="Volver a proyectos", command=self._volver)
        archivo.add_command(label="Salir", command=self._cerrar)
        menubar.add_cascade(label="Archivo", menu=archivo)
        self.config(menu=menubar)
        self.bind("<Control-s>", lambda ev: self._guardar())

        barra = tk.Frame(self, bg=HEADER, height=54)
        barra.pack(side="top", fill="x")
        barra.pack_propagate(False)
        tk.Label(barra, text=self.proyecto.nombre, bg=HEADER, fg="white",
                 font=("Segoe UI Semibold", 13)).pack(side="left", padx=16)

        cuerpo = ttk.Frame(self)
        cuerpo.pack(fill="both", expand=True)
        lateral = ttk.Frame(cuerpo, width=230, padding=(8, 10))
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        ttk.Label(lateral, text="Fundaciones", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        marco_lista = ttk.Frame(lateral)
        marco_lista.pack(fill="both", expand=True, pady=(6, 8))
        self._lista = tk.Listbox(marco_lista, activestyle="none", exportselection=False,
                                 font=("Segoe UI", 10))
        ys = ttk.Scrollbar(marco_lista, orient="vertical", command=self._lista.yview)
        self._lista.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self._lista.pack(side="left", fill="both", expand=True)
        self._lista.bind("<<ListboxSelect>>", self._on_seleccion)
        fila1 = ttk.Frame(lateral); fila1.pack(fill="x")
        ttk.Button(fila1, text="+ Agregar", command=self._agregar).pack(side="left")
        ttk.Button(fila1, text="Duplicar", command=self._duplicar).pack(side="left", padx=4)
        fila2 = ttk.Frame(lateral); fila2.pack(fill="x", pady=(4, 0))
        ttk.Button(fila2, text="Renombrar", command=self._renombrar).pack(side="left")
        ttk.Button(fila2, text="Eliminar", command=self._eliminar).pack(side="left", padx=4)

        ttk.Separator(lateral, orient="horizontal").pack(fill="x", pady=(12, 8))
        ttk.Label(lateral, text="Proyecto", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Button(lateral, text="Plano de fundaciones", command=self._mostrar_grilla).pack(
            fill="x", pady=(6, 0))

        self._contenedor = ttk.Frame(cuerpo)
        self._contenedor.pack(side="left", fill="both", expand=True)
        self._paneles: dict[TipoFundacion, tk.Widget] = {}
        self._tipo_panel_actual: TipoFundacion | None = None
        self.panel = None
        self._panel_grilla: PanelGrilla | None = None
        self._mostrando_grilla = False

    def _meta(self) -> dict:
        p = self.proyecto
        return {"proyecto": p.nombre, "cliente": p.cliente, "obra": p.obra,
                "ingeniero": p.ingeniero, "matricula": p.matricula, "logo_path": p.logo_path}

    # ==== Paneles (uno por tipo de fundación, creados bajo demanda) =====
    def _panel_en_desarrollo(self, tipo: TipoFundacion) -> ttk.Frame:
        """Placeholder para tipos sin motor de cálculo todavía (p. ej. muro
        de contención): satisface la misma interfaz mínima que los paneles
        reales (obtener_datos/cargar_datos/set_meta_proyecto) sin hacer nada."""
        frame = ttk.Frame(self._contenedor, padding=40)
        ttk.Label(frame, text=f"{tipo.etiqueta}: todavía en desarrollo.\n"
                              "Este tipo de fundación no tiene motor de cálculo.",
                 font=("Segoe UI", 12), justify="center").pack(expand=True)
        frame.obtener_datos = lambda: {"campos": {}, "hipotesis": []}
        frame.cargar_datos = lambda campos, hipotesis, nombre_fundacion=None: None
        frame.set_meta_proyecto = lambda meta: None
        return frame

    def _panel_para(self, tipo: TipoFundacion) -> tk.Widget:
        if tipo not in self._paneles:
            if tipo is TipoFundacion.ZAPATA_AISLADA:
                panel = FundarApp(master=self._contenedor)
            elif tipo is TipoFundacion.BASE_COMBINADA:
                panel = FundarAppCombinada(master=self._contenedor)
            else:
                panel = self._panel_en_desarrollo(tipo)
            panel.set_meta_proyecto(self._meta())
            self._paneles[tipo] = panel
        return self._paneles[tipo]

    def _mostrar_panel(self, tipo: TipoFundacion) -> None:
        if self._mostrando_grilla and self._panel_grilla is not None:
            self._panel_grilla.pack_forget()
            self._mostrando_grilla = False
        if self._tipo_panel_actual is not None and self._tipo_panel_actual != tipo:
            self._paneles[self._tipo_panel_actual].pack_forget()
        panel = self._panel_para(tipo)
        panel.pack(fill="both", expand=True)
        self._tipo_panel_actual = tipo
        self.panel = panel

    # ==== Plano de fundaciones (grilla del proyecto) ====================
    def _nombres_fundaciones(self) -> list[str]:
        return [f.nombre for f in self.proyecto.fundaciones]

    def _mostrar_grilla(self) -> None:
        """Muestra el editor del plano de replanteo (grilla) del proyecto,
        ocultando el panel de la fundación actual."""
        self._sincronizar_actual()
        if self._tipo_panel_actual is not None:
            self._paneles[self._tipo_panel_actual].pack_forget()
        if self._panel_grilla is None:
            self._panel_grilla = PanelGrilla(
                self._contenedor, self.proyecto.grilla, self._nombres_fundaciones)
        else:
            self._panel_grilla.refrescar()
        self._panel_grilla.pack(fill="both", expand=True)
        self._mostrando_grilla = True
        self._lista.selection_clear(0, "end")

    # ==== Fundaciones ====================================================
    def _refrescar_lista(self) -> None:
        self._lista.delete(0, "end")
        for f in self.proyecto.fundaciones:
            sufijo = "" if f.tipo is TipoFundacion.ZAPATA_AISLADA else f"  [{f.tipo.etiqueta}]"
            self._lista.insert("end", f.nombre + sufijo)

    def _sincronizar_actual(self) -> None:
        """Vuelca al `Fundacion` en memoria los datos que el panel tiene
        cargados de la fundación actualmente seleccionada."""
        if self._idx_actual is None or self._idx_actual >= len(self.proyecto.fundaciones):
            return
        if self.panel is None:
            return
        datos = self.panel.obtener_datos()
        f = self.proyecto.fundaciones[self._idx_actual]
        f.campos, f.hipotesis = datos["campos"], datos["hipotesis"]

    def _seleccionar(self, idx: int) -> None:
        self._sincronizar_actual()
        self._idx_actual = idx
        self._lista.selection_clear(0, "end")
        self._lista.selection_set(idx)
        self._lista.see(idx)
        f = self.proyecto.fundaciones[idx]
        self._mostrar_panel(f.tipo)
        self.panel.cargar_datos(f.campos, f.hipotesis, nombre_fundacion=f.nombre)

    def _on_seleccion(self, _ev=None) -> None:
        sel = self._lista.curselection()
        if sel and (self._mostrando_grilla or sel[0] != self._idx_actual):
            self._seleccionar(sel[0])

    def _elegir_tipo_fundacion(self) -> TipoFundacion | None:
        dlg = _DialogoTipoFundacion(self)
        return dlg.resultado

    def _campos_e_hipotesis_por_defecto(self, tipo: TipoFundacion) -> tuple[dict, list[dict]]:
        if tipo is TipoFundacion.ZAPATA_AISLADA:
            return ctrl.campos_por_defecto(), ctrl.hipotesis_por_defecto()
        if tipo is TipoFundacion.BASE_COMBINADA:
            return ctrl.campos_por_defecto_combinada(), ctrl.hipotesis_por_defecto_combinada()
        return {}, []

    def _agregar(self) -> None:
        self._sincronizar_actual()
        tipo = self._elegir_tipo_fundacion()
        if tipo is None:
            return
        n = len(self.proyecto.fundaciones) + 1
        campos, hipotesis = self._campos_e_hipotesis_por_defecto(tipo)
        self.proyecto.fundaciones.append(Fundacion(
            nombre=f"Fundación {n}", tipo=tipo, campos=campos, hipotesis=hipotesis))
        self._refrescar_lista()
        self._seleccionar(len(self.proyecto.fundaciones) - 1)

    def _duplicar(self) -> None:
        if self._idx_actual is None:
            return
        self._sincronizar_actual()
        f = self.proyecto.fundaciones[self._idx_actual]
        copia = Fundacion(nombre=f"{f.nombre} (copia)", tipo=f.tipo, campos=dict(f.campos),
                          hipotesis=[dict(h) for h in f.hipotesis])
        self.proyecto.fundaciones.insert(self._idx_actual + 1, copia)
        self._refrescar_lista()
        self._seleccionar(self._idx_actual + 1)

    def _renombrar(self) -> None:
        if self._idx_actual is None:
            return
        f = self.proyecto.fundaciones[self._idx_actual]
        nuevo = simpledialog.askstring("Renombrar fundación", "Nombre:",
                                       initialvalue=f.nombre, parent=self)
        if nuevo and nuevo.strip():
            viejo = f.nombre
            f.nombre = nuevo.strip()
            self.proyecto.grilla.renombrar_fundacion(viejo, f.nombre)
            self.panel._nombre_fundacion = f.nombre
            self._refrescar_lista()
            self._lista.selection_set(self._idx_actual)

    def _eliminar(self) -> None:
        if self._idx_actual is None:
            return
        if len(self.proyecto.fundaciones) <= 1:
            messagebox.showinfo("Fundaciones", "El proyecto debe tener al menos una fundación.")
            return
        if not messagebox.askyesno("Eliminar", "¿Eliminar la fundación seleccionada?"):
            return
        idx = self._idx_actual
        nombre_eliminado = self.proyecto.fundaciones[idx].nombre
        del self.proyecto.fundaciones[idx]
        # Si ninguna otra fundación conserva ese nombre, quitarlo del plano.
        if nombre_eliminado not in self._nombres_fundaciones():
            self.proyecto.grilla.quitar_fundacion(nombre_eliminado)
        self._idx_actual = None   # evita re-sincronizar sobre el índice ya borrado
        self._refrescar_lista()
        self._seleccionar(min(idx, len(self.proyecto.fundaciones) - 1))

    # ==== Proyecto: guardar / datos / exportar ==========================
    def _guardar(self) -> None:
        self._sincronizar_actual()
        try:
            guardar(self.proyecto, self.ruta)
            messagebox.showinfo("Proyecto", f"Proyecto guardado en:\n{self.ruta}")
        except Exception as exc:
            messagebox.showerror("Proyecto", f"No se pudo guardar:\n{exc}")

    def _guardar_como(self) -> None:
        self._sincronizar_actual()
        ruta = filedialog.asksaveasfilename(
            title="Guardar proyecto como…", parent=self,
            initialdir=os.path.dirname(self.ruta) or carpeta_por_defecto(),
            initialfile=_sanear_nombre_archivo(self.proyecto.nombre) + ".json",
            defaultextension=".json",
            filetypes=[("Proyecto Ingroma Fundar", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            guardar(self.proyecto, ruta)
        except Exception as exc:
            messagebox.showerror("Proyecto", f"No se pudo guardar:\n{exc}")
            return
        self.ruta = ruta
        messagebox.showinfo("Proyecto", f"Proyecto guardado en:\n{self.ruta}")

    def _editar_datos(self) -> None:
        p = self.proyecto
        dlg = _DialogoProyecto(self, "Datos del proyecto", pedir_nombre=False, valores={
            "cliente": p.cliente, "obra": p.obra, "ingeniero": p.ingeniero,
            "matricula": p.matricula, "logo_path": p.logo_path,
        })
        if not dlg.resultado:
            return
        d = dlg.resultado
        p.cliente, p.obra = d["cliente"], d["obra"]
        p.ingeniero, p.matricula = d["ingeniero"], d["matricula"]
        p.logo_path = d["logo_path"]
        for panel in self._paneles.values():
            panel.set_meta_proyecto(self._meta())

    def _recolectar_resultados_proyecto(self) -> tuple[dict, list[str]]:
        # El informe del proyecto (PDF y Word) todavía solo sabe armar el
        # informe de zapatas aisladas (esquemas/vista 3D propios de ese
        # tipo). Las bases combinadas se exportan desde su propio panel
        # («Exportar informe…») hasta que el informe del proyecto soporte
        # también ese tipo.
        self._sincronizar_actual()
        resultados, errores = {}, []
        for f in self.proyecto.fundaciones:
            if f.tipo is not TipoFundacion.ZAPATA_AISLADA:
                errores.append(f"{f.nombre}: {f.tipo.etiqueta} — exportar desde su propio panel")
                continue
            try:
                rz, _combos = ctrl.calcular_desde_hipotesis(f.campos, f.hipotesis)
                resultados[f.nombre] = rz
            except Exception as exc:
                errores.append(f"{f.nombre}: {exc}")
        return resultados, errores

    def _exportar_proyecto_pdf(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            messagebox.showerror(
                "Exportar", "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialfile=f"memoria_{_sanear_nombre_archivo(self.proyecto.nombre)}.pdf")
        if not ruta:
            return
        try:
            memoria_pdf_proyecto(self.proyecto, resultados, ruta)
            msg = f"Memoria del proyecto guardada en:\n{ruta}"
            if errores:
                msg += "\n\nNo se incluyeron (datos inválidos):\n" + "\n".join(errores)
            messagebox.showinfo("PDF", msg)
        except Exception as exc:
            messagebox.showerror("PDF", f"No se pudo generar el PDF:\n{exc}")

    def _exportar_proyecto_docx(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            messagebox.showerror(
                "Exportar", "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word", "*.docx")],
            initialfile=f"memoria_{_sanear_nombre_archivo(self.proyecto.nombre)}.docx")
        if not ruta:
            return
        def _exito() -> None:
            msg = f"Memoria del proyecto guardada en:\n{ruta}"
            if errores:
                msg += "\n\nNo se incluyeron (datos inválidos):\n" + "\n".join(errores)
            messagebox.showinfo("Word", msg)

        dialogos.exportar_docx_con_autoinstall(
            lambda: memoria_docx_proyecto(self.proyecto, resultados, ruta),
            exito=_exito,
        )

    # ==== Cierre =========================================================
    def _volver(self) -> None:
        self._sincronizar_actual()
        if messagebox.askyesno("Guardar", "¿Guardar los cambios antes de volver?"):
            self._guardar()
        self.destroy()
        PantallaInicio().mainloop()

    def _cerrar(self) -> None:
        self._sincronizar_actual()
        respuesta = messagebox.askyesnocancel("Salir", "¿Guardar los cambios antes de salir?")
        if respuesta is None:
            return
        if respuesta:
            self._guardar()
        self.destroy()


def main() -> None:
    PantallaInicio().mainloop()


if __name__ == "__main__":
    main()
