"""
Interfaz de escritorio (Tkinter) para el cálculo de BASES COMBINADAS (N
columnas alineadas). Hermana más simple de `fundar.ui.app.FundarApp` (zapata
aislada): misma convención de unidades y misma delegación en `controlador`,
sin el dibujo en planta/corte "en vivo" ni la vista 3D interactiva de esa
pestaña — pero sí exporta la memoria en texto plano
(`reporte.memoria_texto_combinada`) y el informe PDF completo, con esquemas
de planta/cortes/3D y los diagramas de la viga longitudinal
(`reporte.memoria_pdf_combinada`, ver `fundar/reporte/esquemas.py`).

Organización en pestañas:
  Geometría y datos — base + cantidad de columnas (2 u 8) + N bloques de
                       columna (bx, by, pos_x, pos_y, tronco opcional),
                       materiales y suelo.
  Cargas             — hipótesis por tipo de acción, una fila por hipótesis
                       con las cargas de cada columna una al lado de la otra.
  Resultado          — verificaciones (servicio/última), armaduras
                       adoptadas y exportación de la memoria en texto y PDF.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import simpledialog, ttk, filedialog, messagebox

from . import controlador as ctrl
from . import dialogos
from .app import ACENTO, BG, HEADER, MUTED, OK, MAL
from ..reporte.memoria import memoria_pdf_combinada, memoria_docx_combinada

_N_COLUMNAS_MIN = ctrl.MIN_COLUMNAS
_N_COLUMNAS_MAX = 8

_CAMPOS_BASE = [
    ("L", "L (largo, eje x) [m]"), ("B", "B (ancho, eje y) [m]"),
    ("h", "h (canto) [m]"), ("Df", "Df (profundidad) [m]"),
    ("recub", "Recubrimiento [m]"),
]
_CAMPOS_MATERIALES = [
    ("fc", "f'c [kg/cm²]"), ("fy", "fy [kg/cm²]"),
    ("db", "Ø barra flexión [m]"), ("d_agg", "Tamaño máx. agregado [m]"),
]
_CAMPOS_SUELO = [
    ("gamma_suelo", "γ suelo [t/m³]"), ("q_adm", "q_adm [t/m²] (modo directo)"),
    ("cohesion", "Cohesión c [t/m²] (modo cálculo)"), ("phi", "φ [°] (modo cálculo)"),
    ("delta", "δ fricción base-suelo [°]"),
]
_CAMPOS_COLUMNA = [
    ("bx", "bx [m]"), ("by", "by [m]"), ("pos_x", "pos_x [m]"), ("pos_y", "pos_y [m]"),
]
_CAMPOS_TRONCO = [
    ("tronco_h", "h tronco sobre NTN [m]"),
    ("tronco_n_esquina", "n barras esquina"), ("tronco_n_cara_x", "n barras cara X (c/u)"),
    ("tronco_n_cara_y", "n barras cara Y (c/u)"),
    ("tronco_de_esq", "d_b esquina [m]"), ("tronco_de_cx", "d_b cara X [m]"),
    ("tronco_de_cy", "d_b cara Y [m]"),
    ("tronco_de", "d_b estribos [m]"),
    ("tronco_se", "sep. estribos [cm]"), ("tronco_recub", "recubrimiento [m]"),
    ("tronco_patilla", "long. patilla [cm]"),
]
_CLAVES_COLUMNA_BASE = (
    [clave for clave, _ in _CAMPOS_COLUMNA] + ["tipo_columna"]
    + [clave for clave, _ in _CAMPOS_TRONCO] + ["tronco_gancho"]
)
_COLS_HIP_BASE = ["tipo", "nombre"]
_ETQ_HIP_BASE = {"tipo": "Tipo", "nombre": "Nombre"}
_COLS_HIP_COLUMNA = ["Rx", "Ry", "Rz", "Mx", "My"]
_ETQ_HIP_COLUMNA = {"Rx": "Rx", "Ry": "Ry", "Rz": "Rz", "Mx": "Mx", "My": "My"}


def _cols_hip(n_columnas: int) -> list[str]:
    cols = list(_COLS_HIP_BASE)
    for i in range(1, n_columnas + 1):
        cols += [f"{c}_{i}" for c in _COLS_HIP_COLUMNA]
    return cols


def _etq_hip(n_columnas: int) -> dict[str, str]:
    etq = dict(_ETQ_HIP_BASE)
    for i in range(1, n_columnas + 1):
        for c in _COLS_HIP_COLUMNA:
            etq[f"{c}_{i}"] = f"{_ETQ_HIP_COLUMNA[c]} col.{i}"
    return etq


class FundarAppCombinada(ttk.Frame):
    """Panel de cálculo de una base combinada (N columnas)."""

    def __init__(self, master: tk.Misc | None = None) -> None:
        super().__init__(master)
        self._nombre_fundacion = "Fundación"
        self._meta_proyecto: dict = {}
        self._entries: dict[str, tk.StringVar] = {}
        self._hipotesis: list[dict] = []
        self._resultado = None
        self._n_columnas = _N_COLUMNAS_MIN
        self.pack(fill="both", expand=True)
        self._construir()
        self.cargar_datos(ctrl.campos_por_defecto_combinada(self._n_columnas),
                          ctrl.hipotesis_por_defecto_combinada(self._n_columnas))

    # ==== Ciclo de vida (misma interfaz que FundarApp) ==================
    def destroy(self) -> None:
        super().destroy()

    def set_meta_proyecto(self, meta: dict) -> None:
        self._meta_proyecto = dict(meta)

    # ==== Construcción de la UI =========================================
    def _construir(self) -> None:
        header = tk.Frame(self, bg=HEADER, height=44)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="Base combinada (N columnas)", bg=HEADER, fg="white",
                 font=("Segoe UI Semibold", 12)).pack(side="left", padx=14, pady=8)

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        tab_datos = ttk.Frame(notebook, padding=10)
        tab_cargas = ttk.Frame(notebook, padding=10)
        tab_result = ttk.Frame(notebook, padding=10)
        notebook.add(tab_datos, text="Geometría y datos")
        notebook.add(tab_cargas, text="Cargas")
        notebook.add(tab_result, text="Resultado")

        self._build_datos(tab_datos)
        self._build_cargas(tab_cargas)
        self._build_resultado(tab_result)

    def _fila_campos(self, padre, titulo, campos, sufijo="") -> None:
        marco = ttk.LabelFrame(padre, text=titulo, padding=8)
        marco.pack(fill="x", pady=4)
        for i, (clave, etiqueta) in enumerate(campos):
            ttk.Label(marco, text=etiqueta + ":").grid(row=i // 2, column=(i % 2) * 2,
                                                        sticky="w", padx=4, pady=2)
            var = tk.StringVar()
            self._entries[clave + sufijo] = var
            ttk.Entry(marco, textvariable=var, width=14).grid(
                row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=4, pady=2)

    def _build_datos(self, tab) -> None:
        canvas = tk.Canvas(tab, bg=BG, highlightthickness=0)
        vsb = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        cuerpo = ttk.Frame(canvas)
        cuerpo.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=cuerpo, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self._fila_campos(cuerpo, "Base (rectangular, une las columnas)", _CAMPOS_BASE)

        marco_n = ttk.LabelFrame(cuerpo, text="Cantidad de columnas", padding=8)
        marco_n.pack(fill="x", pady=4)
        ttk.Label(marco_n, text="N columnas:").grid(row=0, column=0, sticky="w", padx=4)
        self._n_columnas_var = tk.StringVar(value=str(self._n_columnas))
        ttk.Spinbox(marco_n, from_=_N_COLUMNAS_MIN, to=_N_COLUMNAS_MAX, width=4,
                   textvariable=self._n_columnas_var, state="readonly").grid(
            row=0, column=1, sticky="w", padx=4)
        ttk.Button(marco_n, text="Aplicar", command=self._aplicar_n_columnas).grid(
            row=0, column=2, sticky="w", padx=8)
        ttk.Label(marco_n, foreground=MUTED,
                 text="Cambia la cantidad de bloques de columna y de columnas "
                      "en la grilla de hipótesis (conserva los datos cargados).",
                 wraplength=420).grid(row=1, column=0, columnspan=3, sticky="w", padx=4, pady=(4, 0))

        self._marco_columnas = ttk.Frame(cuerpo)
        self._marco_columnas.pack(fill="x")
        self._reconstruir_bloques_columnas()

        self._fila_campos(cuerpo, "Materiales", _CAMPOS_MATERIALES)
        self._fila_campos(cuerpo, "Suelo", _CAMPOS_SUELO)

    def _purgar_columnas_sobrantes(self) -> None:
        """Elimina de `self._entries` los campos de columnas por encima de
        `self._n_columnas` (bx_5, pos_x_5, tipo_columna_5, tronco_*_5, ...).

        Sin esto, achicar N y luego volver a agrandarlo resucita datos
        "fantasma" de una columna ya descartada (geometría vieja, tal vez
        inválida contra una L cambiada mientras tanto) en vez de aplicar los
        valores por defecto de una columna nueva — `_aplicar_n_columnas` solo
        completa el default "si el campo está vacío", y sin purgar el campo
        nunca queda vacío."""
        for clave in list(self._entries):
            base, _, sufijo = clave.rpartition("_")
            if base in _CLAVES_COLUMNA_BASE and sufijo.isdigit() and int(sufijo) > self._n_columnas:
                del self._entries[clave]

    def _reconstruir_bloques_columnas(self) -> None:
        """(Re)crea los N bloques "Columna i" (datos + tronco) según
        `self._n_columnas`, conservando los valores ya cargados en
        `self._entries` para los índices que sigan existiendo."""
        self._purgar_columnas_sobrantes()
        for hijo in self._marco_columnas.winfo_children():
            hijo.destroy()
        for i in range(1, self._n_columnas + 1):
            sufijo = f"_{i}"
            marco_col = ttk.LabelFrame(self._marco_columnas, text=f"Columna {i}", padding=8)
            marco_col.pack(fill="x", pady=4)
            self._fila_campos(marco_col, "", _CAMPOS_COLUMNA, sufijo=sufijo)
            marco_tipo = ttk.Frame(marco_col)
            marco_tipo.pack(fill="x", pady=2)
            ttk.Label(marco_tipo, text="Tipo (punzonado):").grid(row=0, column=0, sticky="w", padx=4)
            clave_tipo = f"tipo_columna{sufijo}"
            valor_previo = self._entries.get(clave_tipo)
            self._entries[clave_tipo] = tk.StringVar(
                value=valor_previo.get() if valor_previo else "interior")
            ttk.Combobox(marco_tipo, textvariable=self._entries[clave_tipo],
                        values=["interior", "borde", "esquina"], width=12, state="readonly"
                        ).grid(row=0, column=1, sticky="w", padx=4)
            self._fila_tronco(self._marco_columnas, f"Tronco de columna {i}", sufijo=sufijo)

    def _fila_tronco(self, padre, titulo, sufijo) -> None:
        """Como `_fila_campos`, para los datos del tronco de columna (altura,
        armadura long./estribos) más el tilde de gancho en la espera —
        opcional: si no se carga h tronco, no se computa `Tronco` (ver
        `controlador.construir_tronco_combinada`). El peso propio del tronco
        y el gancho aumentan la capacidad al levantamiento (B.9)."""
        self._fila_campos(padre, titulo, _CAMPOS_TRONCO, sufijo=sufijo)
        marco = padre.winfo_children()[-1]
        fila_gancho = (len(_CAMPOS_TRONCO) + 1) // 2
        ttk.Label(marco, text="Gancho en espera (25.4.3):").grid(
            row=fila_gancho, column=0, sticky="w", padx=4, pady=2)
        clave = "tronco_gancho" + sufijo
        valor_previo = self._entries.get(clave)
        var = tk.BooleanVar(value=bool(valor_previo.get()) if valor_previo else False)
        self._entries[clave] = var
        ttk.Checkbutton(marco, variable=var).grid(
            row=fila_gancho, column=1, sticky="w", padx=4, pady=2)

    def _aplicar_n_columnas(self) -> None:
        try:
            n = int(self._n_columnas_var.get())
        except ValueError:
            return
        n = max(_N_COLUMNAS_MIN, min(_N_COLUMNAS_MAX, n))
        self._n_columnas_var.set(str(n))
        if n == self._n_columnas:
            return
        n_anterior = self._n_columnas
        campos_previos = self._leer_campos()
        self._n_columnas = n
        self._reconstruir_bloques_columnas()
        # `_reconstruir_bloques_columnas` crea StringVar nuevas (en blanco)
        # para TODOS los bloques, incluidas las columnas que ya existían;
        # se restauran acá los valores previamente cargados.
        self._precargar(campos_previos)
        # Completar valores por defecto para columnas nuevas (si se agregaron),
        # repartidas dentro de la L YA cargada (no se toca la geometría
        # existente: el usuario ajusta después bx/pos_x según necesite).
        if n > n_anterior:
            try:
                L_actual = float((campos_previos.get("L") or "0").replace(",", "."))
            except ValueError:
                L_actual = 0.0
            if L_actual <= 0:
                L_actual = 2.4 * n
            paso = L_actual / (n + 1)
            for i in range(n_anterior + 1, n + 1):
                pos_x = -L_actual / 2.0 + paso * i
                for clave, valor in (("bx", "0.4"), ("by", "0.4"),
                                     ("pos_x", f"{pos_x:g}"), ("pos_y", "0")):
                    var = self._entries.get(f"{clave}_{i}")
                    if var is not None and not var.get():
                        var.set(valor)
        self._reconstruir_tabla_hip()

    # ==== Cargas (grilla dinámica según N columnas) =====================
    def _build_cargas(self, tab) -> None:
        ttk.Label(tab, text="Hipótesis de carga (Ton, Ton·m; Rz(−)=compresión). "
                             "Se cargan las de cada columna en la misma fila.",
                 foreground=MUTED, wraplength=760).pack(anchor="w", pady=(0, 6))
        self._marco_tabla = ttk.Frame(tab)
        self._marco_tabla.pack(fill="both", expand=True)
        self._tabla = None
        self._reconstruir_tabla_hip()

        botones = ttk.Frame(tab)
        botones.pack(fill="x", pady=6)
        ttk.Button(botones, text="+ Agregar hipótesis", command=self._agregar_hip).pack(side="left")
        ttk.Button(botones, text="Quitar seleccionada", command=self._quitar_hip).pack(
            side="left", padx=6)

        opciones = ttk.LabelFrame(tab, text="Factores de combinación (A.4.3)", padding=8)
        opciones.pack(fill="x", pady=(10, 0))
        for i, (clave, etq, default) in enumerate((
            ("f1", "f1", "0.5"), ("f2", "f2", "0.2"),
            ("factor_viento", "Factor viento", "1.6"),
        )):
            ttk.Label(opciones, text=f"{etq}:").grid(row=0, column=i * 2, padx=4, sticky="w")
            var = tk.StringVar(value=default)
            self._entries[clave] = var
            ttk.Entry(opciones, textvariable=var, width=8).grid(
                row=0, column=i * 2 + 1, padx=4)

        # Elección global: correr o no las comprobaciones de los troncos
        # (Bloque C). Destildada, los troncos se siguen considerando para el
        # peso propio (vuelco y levantamiento B.9), el dibujo y el cómputo,
        # pero no se verifican estructuralmente.
        var_ver = tk.BooleanVar(value=True)
        self._entries["tronco_verificar"] = var_ver
        ttk.Checkbutton(
            opciones, text="Verificar troncos (Bloque C)", variable=var_ver,
        ).grid(row=1, column=0, columnspan=6, padx=4, pady=(6, 0), sticky="w")

    def _reconstruir_tabla_hip(self) -> None:
        """(Re)crea el Treeview de hipótesis con las columnas de cargas
        correspondientes a `self._n_columnas`, conservando las filas ya
        cargadas (rellena con "0" las claves de columnas nuevas)."""
        cols = _cols_hip(self._n_columnas)
        etq = _etq_hip(self._n_columnas)
        for fila in self._hipotesis:
            for clave in cols[2:]:
                fila.setdefault(clave, "0")

        for hijo in self._marco_tabla.winfo_children():
            hijo.destroy()
        self._marco_tabla.grid_rowconfigure(0, weight=1)
        self._marco_tabla.grid_columnconfigure(0, weight=1)
        self._tabla = ttk.Treeview(self._marco_tabla, columns=cols, show="headings", height=10)
        for c in cols:
            self._tabla.heading(c, text=etq[c])
            self._tabla.column(c, width=70, anchor="center")
        ys = ttk.Scrollbar(self._marco_tabla, orient="vertical", command=self._tabla.yview)
        xs = ttk.Scrollbar(self._marco_tabla, orient="horizontal", command=self._tabla.xview)
        self._tabla.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self._tabla.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self._refrescar_tabla()

    def _build_resultado(self, tab) -> None:
        botones = ttk.Frame(tab)
        botones.pack(fill="x")
        ttk.Button(botones, text="Calcular", command=self._calcular).pack(side="left")
        ttk.Button(botones, text="Exportar memoria (texto)…",
                  command=self._exportar_texto).pack(side="left", padx=6)
        ttk.Button(botones, text="Exportar informe (PDF)…",
                  command=self._exportar_pdf).pack(side="left", padx=6)
        ttk.Button(botones, text="Exportar informe (Word)…",
                  command=self._exportar_docx).pack(side="left", padx=6)
        self._estado_var = tk.StringVar(value="Sin calcular.")
        ttk.Label(botones, textvariable=self._estado_var).pack(side="left", padx=12)

        self._texto = tk.Text(tab, wrap="word", height=28, font=("Consolas", 9))
        ys = ttk.Scrollbar(tab, orient="vertical", command=self._texto.yview)
        self._texto.configure(yscrollcommand=ys.set)
        self._texto.pack(side="left", fill="both", expand=True, pady=(8, 0))
        ys.pack(side="left", fill="y", pady=(8, 0))
        self._texto.tag_configure("ok", foreground=OK)
        self._texto.tag_configure("mal", foreground=MAL)
        self._texto.tag_configure("titulo", font=("Segoe UI Semibold", 10))

    # ==== Hipótesis (grilla) ============================================
    def _agregar_hip(self) -> None:
        fila = {"tipo": "D", "nombre": f"H{len(self._hipotesis)+1}"}
        for clave in _cols_hip(self._n_columnas)[2:]:
            fila[clave] = "0"
        self._hipotesis.append(fila)
        self._refrescar_tabla()

    def _quitar_hip(self) -> None:
        sel = self._tabla.selection()
        if not sel:
            return
        idx = self._tabla.index(sel[0])
        del self._hipotesis[idx]
        self._refrescar_tabla()

    def _refrescar_tabla(self) -> None:
        cols = _cols_hip(self._n_columnas)
        self._tabla.delete(*self._tabla.get_children())
        for fila in self._hipotesis:
            self._tabla.insert("", "end", values=[fila.get(c, "") for c in cols])
        self._tabla.bind("<Double-1>", self._editar_celda)

    def _editar_celda(self, event) -> None:
        cols = _cols_hip(self._n_columnas)
        etq = _etq_hip(self._n_columnas)
        item = self._tabla.identify_row(event.y)
        col = self._tabla.identify_column(event.x)
        if not item or not col:
            return
        idx_fila = self._tabla.index(item)
        idx_col = int(col.replace("#", "")) - 1
        clave = cols[idx_col]
        actual = self._hipotesis[idx_fila].get(clave, "")
        nuevo = simpledialog.askstring(
            "Editar", f"{etq[clave]}:", initialvalue=actual, parent=self)
        if nuevo is not None:
            self._hipotesis[idx_fila][clave] = nuevo
            self._refrescar_tabla()

    # ==== Datos <-> UI ===================================================
    def _precargar(self, campos: dict) -> None:
        for clave, var in self._entries.items():
            var.set(str(campos.get(clave, var.get())))

    def _leer_campos(self) -> dict:
        campos = {clave: var.get() for clave, var in self._entries.items()}
        campos["n_columnas"] = str(self._n_columnas)
        return campos

    def obtener_datos(self) -> dict:
        return {"campos": self._leer_campos(), "hipotesis": list(self._hipotesis)}

    def cargar_datos(self, campos: dict, hipotesis: list[dict],
                     nombre_fundacion: str | None = None) -> None:
        if nombre_fundacion is not None:
            self._nombre_fundacion = nombre_fundacion
        campos = campos or ctrl.campos_por_defecto_combinada(self._n_columnas)
        n = ctrl.n_columnas_combinada(campos)
        if n != self._n_columnas:
            self._n_columnas = n
            self._n_columnas_var.set(str(n))
            self._reconstruir_bloques_columnas()
        self._precargar(campos)
        self._hipotesis = [dict(h) for h in
                           (hipotesis or ctrl.hipotesis_por_defecto_combinada(self._n_columnas))]
        self._reconstruir_tabla_hip()
        self._resultado = None
        self._estado_var.set("Sin calcular.")
        self._texto.delete("1.0", "end")

    # ==== Cálculo ========================================================
    def _calcular(self) -> None:
        try:
            rc, _combos = ctrl.calcular_desde_hipotesis_combinada(
                self._leer_campos(), self._hipotesis)
        except ctrl.EntradaInvalida as exc:
            messagebox.showerror("Datos incompletos", str(exc), parent=self)
            return
        except Exception as exc:
            messagebox.showerror("Error de cálculo", str(exc), parent=self)
            return
        self._resultado = rc
        self._mostrar_resultado(rc)

    def _mostrar_resultado(self, rc) -> None:
        self._texto.delete("1.0", "end")
        estado_txt = "VERIFICA" if rc.verifica else "NO VERIFICA"
        self._estado_var.set(f"{estado_txt} — {rc.titulo}")
        self._texto.insert("end", f"=== {rc.titulo} — {estado_txt} ===\n\n", "titulo")
        for grupo, titulo in ((rc.verif_servicio, "Bloque A — Servicio (geotécnicas)"),
                              (rc.verif_ultima, "Bloque B — Última (estructurales)")):
            self._texto.insert("end", f"\n--- {titulo} ---\n", "titulo")
            for v in grupo:
                tag = "ok" if v.estado.value == "VERIFICA" else "mal"
                self._texto.insert("end", v.resumen() + "\n\n", tag)
        a = rc.armaduras
        self._texto.insert("end", "\n--- Armaduras adoptadas ---\n", "titulo")
        for i, As_y in enumerate(a["As_y"]):
            self._texto.insert(
                "end",
                f"Transversal columna {i+1}: As = {As_y:.0f} mm² "
                f"(franja tributaria {a['trib'][i]:.2f} m); "
                f"espera columna {i+1}: {a['espera'][i]:.0f} mm²\n",
            )
        self._texto.insert(
            "end",
            f"Longitudinal superior (hogging): As = {a['As_x_top']:.0f} mm² "
            f"({a['n_barras_top']} Ø, s={a['separacion_top']*1000:.0f} mm)\n"
            f"Longitudinal inferior (sagging): As = {a['As_x_bot']:.0f} mm² "
            f"({a['n_barras_bot']} Ø, s={a['separacion_bot']*1000:.0f} mm)\n"
        )

    def _exportar_texto(self) -> None:
        if self._resultado is None:
            messagebox.showinfo("Memoria", "Calculá primero la base combinada.", parent=self)
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Texto", "*.txt")],
            initialfile=f"memoria_{self._nombre_fundacion}.txt")
        if not ruta:
            return
        rc = self._resultado
        lineas = [f"=== {rc.titulo} — {'VERIFICA' if rc.verifica else 'NO VERIFICA'} ===", ""]
        for v in rc.verificaciones:
            lineas.append(v.resumen())
            lineas.append("")
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas))
            messagebox.showinfo("Memoria", f"Memoria guardada en:\n{ruta}", parent=self)
        except Exception as exc:
            messagebox.showerror("Memoria", f"No se pudo guardar:\n{exc}", parent=self)

    def _exportar_pdf(self) -> None:
        if self._resultado is None:
            messagebox.showinfo("Informe", "Calculá primero la base combinada.", parent=self)
            return
        nombre_archivo = (self._nombre_fundacion or "base_combinada").replace(" ", "_")
        ruta = filedialog.asksaveasfilename(
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialfile=f"memoria_{nombre_archivo}.pdf")
        if not ruta:
            return
        meta = {**self._meta_proyecto, "fundacion": self._nombre_fundacion}
        try:
            memoria_pdf_combinada(self._resultado, ruta, meta)
            messagebox.showinfo("PDF", f"Memoria guardada en:\n{ruta}", parent=self)
        except Exception as exc:
            messagebox.showerror("PDF", f"No se pudo generar el PDF:\n{exc}", parent=self)

    def _exportar_docx(self) -> None:
        if self._resultado is None:
            messagebox.showinfo("Informe", "Calculá primero la base combinada.", parent=self)
            return
        nombre_archivo = (self._nombre_fundacion or "base_combinada").replace(" ", "_")
        ruta = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word", "*.docx")],
            initialfile=f"memoria_{nombre_archivo}.docx")
        if not ruta:
            return
        meta = {**self._meta_proyecto, "fundacion": self._nombre_fundacion}
        dialogos.exportar_docx_con_autoinstall(
            lambda: memoria_docx_combinada(self._resultado, ruta, meta),
            exito=lambda: messagebox.showinfo(
                "Word", f"Memoria guardada en:\n{ruta}", parent=self),
            parent=self,
        )
