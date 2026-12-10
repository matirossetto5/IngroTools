"""
Aplicación de escritorio — IngroCZ (reemplaza el flujo de Excel de
`io_excel.py` como interfaz principal, a pedido del usuario: "quiero que
no sea un Excel, sino una herramienta tipo software").

Interfaz gráfica de escritorio (Tkinter, incluido con Python — sin
dependencias nuevas) que reproduce exactamente los mismos 5 bloques de
entrada que tenía el Excel (Perfil, Geometría, Hipótesis, Opciones,
Configuración) más una pestaña de Resultado, llamando directamente a
`main.calcular_correa()` — el mismo motor de cálculo, sin fórmulas vivas
ni celdas: cada "Calcular" corre Python de punta a punta.

Persistencia: "Guardar caso" / "Abrir caso" en un archivo .json plano
(reemplaza al .xlsx como formato de guardado — no son fórmulas, son solo
los datos de entrada de las 5 hojas, serializados).

Cómo correrla:
    python app.py     (desde la raíz del proyecto)
"""

from __future__ import annotations

import json
import logging
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .dominio import (
    Acero, PerfilCZ, GeometriaPortico, TipoAccion,
    OpcionesCombinacion, ConfiguracionArmado, TipoArmado, perfil_con_espesor,
)
from .cargas import carga_correa_local, pasos_hipotesis, pasos_de_combinacion
from .materiales import CATALOGO_ACEROS, acero as acero_por_nombre
from .catalogo import CATALOGO_C, CATALOGO_Z, buscar_c, buscar_z
from .main import (
    calcular_correa, calcular_correa_dos_secciones, ReporteCorrea, calcular_correa_verificacion_empalmes,
)
from .seleccion_catalogo import proponer_perfil_catalogo, CandidatoCatalogo, ResultadoSeleccionCatalogo
from .proyecto import (
    TIPOS_CORREA, NOMBRES_TIPO_CORREA, CorreaProyecto, Proyecto,
    proyecto_nuevo, cargar_proyecto, guardar_proyecto,
    CORREA_LATERAL_POR_TIPO, TIPO_ELEMENTO_FLECHA_POR_TIPO,
)
from .ui_progreso import DialogoProgreso
from .ui_dibujos import (
    dibujar_seccion, dibujar_seccion_espalda_espalda, dibujar_seccion_tubo,
    dibujar_elevacion_correa, dibujar_pendiente,
    dibujar_carga_correa, dibujar_diagrama_momento, dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
)
from .entrada import (
    f_opt as _f_opt,
    solapes_automaticos as _solapes_automaticos,
    longitud_solape_de_geometria as _longitud_solape_de_geometria,
    SEPARACION_TORNILLOS_CM, CB_FIJO, opciones_combinacion_dict, configuracion_ltb_dict,
    FRACCION_EMPALME_Z_POR_LADO, longitud_empalme_z,
    entrada_comun as _entrada_comun,
    construir_entrada as _construir_entrada,
    caso_por_defecto_para_tipo as _caso_por_defecto_para_tipo,
    validar_entrada as _validar_entrada,
)

TIPOS_ELEMENTO_FLECHA = ["cubierta", "lateral", "entrepiso"]
TIPOS_ACCION = [t.value for t in TipoAccion]

# La traducción "caso dict -> dataclasses de entrada" (_caso_por_defecto,
# _f_opt, _solapes_automaticos, _armado_desde_perfil_dict,
# _longitud_solape_de_geometria, _entrada_comun, _construir_entrada) es
# lógica pura sin nada de Tkinter: vive en `entrada.py` para que
# `informe_pdf.py` (y cualquier otro consumidor) la use sin tener que
# importar esta GUI. Se re-exportan acá con los mismos nombres para no
# tocar el resto del archivo.


logger = logging.getLogger(__name__)

# Lo que puede fallar al leer el formulario mientras el usuario todavía tipea:
# número a medio escribir (ValueError), perfil de catálogo inexistente (KeyError)
# o una variable de Tk con texto no numérico (TclError). Otra excepción es un bug:
# se deja propagar para que se vea, en vez de tragarla en el redibujado en vivo.
_ERRORES_DE_FORMULARIO = (ValueError, KeyError, tk.TclError)


# ===========================================================================
#  Helpers de layout
# ===========================================================================
class _DoubleVar(tk.DoubleVar):
    """DoubleVar que acepta la COMA decimal (`6,5`) y, si el texto no es un número,
    nombra el campo en el error (el de Tk dice solo «expected floating-point
    number but got ""» y no dice qué campo)."""

    def __init__(self, master=None, value=None, name=None, etiqueta: str = ""):
        super().__init__(master, value, name)
        self.etiqueta = etiqueta

    def get(self) -> float:
        crudo = self._tk.globalgetvar(self._name)
        try:
            return float(str(crudo).strip().replace(",", "."))
        except ValueError:
            campo = f" «{self.etiqueta}»" if self.etiqueta else ""
            raise ValueError(
                f"El campo{campo} no es un número válido: {str(crudo)!r} (ej.: 6,5 o 6.5).") from None


class _IntVar(tk.IntVar):
    """IntVar que nombra el campo en el error."""

    def __init__(self, master=None, value=None, name=None, etiqueta: str = ""):
        super().__init__(master, value, name)
        self.etiqueta = etiqueta

    def get(self) -> int:
        crudo = self._tk.globalgetvar(self._name)
        try:
            return int(float(str(crudo).strip().replace(",", ".")))
        except ValueError:
            campo = f" «{self.etiqueta}»" if self.etiqueta else ""
            raise ValueError(
                f"El campo{campo} no es un número entero válido: {str(crudo)!r}.") from None


def _fila(parent, r, etiqueta, widget_factory, **kw):
    """Etiqueta en columna 0 + widget (armado por `widget_factory`) en
    columna 1, en la fila `r` de `parent` (grid). Devuelve el widget."""
    ttk.Label(parent, text=etiqueta).grid(row=r, column=0, sticky="w", padx=(8, 6), pady=3)
    w = widget_factory(parent)
    w.grid(row=r, column=1, sticky="we", padx=(0, 8), pady=3, **kw)
    return w


def _entry(var):
    return lambda parent: ttk.Entry(parent, textvariable=var, width=22)


def _combo(var, values, state="readonly"):
    return lambda parent: ttk.Combobox(parent, textvariable=var, values=values, state=state, width=20)


def _check(var, texto=""):
    return lambda parent: ttk.Checkbutton(parent, variable=var, text=texto)


# ===========================================================================
#  Diálogo modal: alta/edición de una hipótesis de carga
# ===========================================================================
class DialogoHipotesis(tk.Toplevel):
    def __init__(self, master, inicial: dict | None = None):
        super().__init__(master)
        self.title("Hipótesis de carga")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.resultado: dict | None = None

        inicial = inicial or {"tipo": "D", "nombre": "", "valor_ton": 0.0, "es_valor_lineal": False}
        self.v_tipo = tk.StringVar(value=inicial["tipo"])
        self.v_nombre = tk.StringVar(value=inicial["nombre"])
        self.v_valor = _DoubleVar(value=inicial["valor_ton"], etiqueta="Valor de la hipótesis")
        self.v_lineal = tk.BooleanVar(value=inicial["es_valor_lineal"])

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        _fila(frm, 0, "Tipo (D/L/Lr/W/E/S/R/H/F/T)", _combo(self.v_tipo, TIPOS_ACCION))
        _fila(frm, 1, "Nombre", _entry(self.v_nombre))
        _fila(frm, 2, "Valor [Ton/m² o Ton/m]", _entry(self.v_valor))
        _fila(frm, 3, "Es valor lineal (Ton/m, no Ton/m²)", _check(self.v_lineal))
        ttk.Label(frm, text="Signo: + hacia la cubierta, - succión/levantamiento.",
                  foreground="#666").grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 8))

        botones = ttk.Frame(frm)
        botones.grid(row=5, column=0, columnspan=2, sticky="e")
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(botones, text="Aceptar", command=self._aceptar).pack(side="right")

    def _aceptar(self):
        try:
            valor = float(self.v_valor.get())
        except (tk.TclError, ValueError) as exc:
            messagebox.showerror("Dato inválido", str(exc) or "El valor debe ser numérico.", parent=self)
            return
        nombre = self.v_nombre.get().strip()
        if not nombre:
            messagebox.showerror("Dato inválido", "El nombre no puede estar vacío.", parent=self)
            return
        self.resultado = {
            "tipo": self.v_tipo.get(), "nombre": nombre,
            "valor_ton": valor, "es_valor_lineal": bool(self.v_lineal.get()),
        }
        self.destroy()


# ===========================================================================
#  Diálogo modal: resultado de "Proponer sección de catálogo..."
# ===========================================================================
class DialogoPropuestaCatalogo(tk.Toplevel):
    """Muestra TODOS los candidatos del catálogo recorrido (ordenados por
    área/peso, ver `seleccion_catalogo.ResultadoSeleccionCatalogo`), con la
    propuesta (el más liviano que verifica) resaltada, y permite aplicar
    cualquier fila al perfil actual con doble clic o el botón "Usar este
    perfil" — no solo la propuesta, por si el usuario prefiere otro
    candidato que también verifica (p.ej. por disponibilidad de stock)."""

    def __init__(self, master, resultado: ResultadoSeleccionCatalogo, on_elegir):
        super().__init__(master)
        self.resultado = resultado
        self.on_elegir = on_elegir
        self.title(f"Propuesta de sección de catálogo — {resultado.tipo}")
        self.geometry("680x520")
        self.transient(master)

        propuesta = resultado.propuesta
        n_total = len(resultado.candidatos)
        n_verifica = sum(1 for c in resultado.candidatos if c.verifica)
        if propuesta is not None:
            texto_resumen = (
                f"Propuesta: {propuesta.nombre}  (área {propuesta.area:.2f} cm², "
                f"ratio {propuesta.reporte.ratio_max_global:.3f})\n"
                f"{n_verifica} de {n_total} perfiles {resultado.tipo} verifican — "
                "se muestra el de MENOR área (proxy de peso) entre los que verifican."
            )
        else:
            texto_resumen = (
                f"Ningún perfil {resultado.tipo} del catálogo verifica para esta correa "
                f"({n_total} evaluados) — probá con Z, otro acero, u otra configuración."
            )
        ttk.Label(self, text=texto_resumen, wraplength=590, justify="left",
                  padding=10).pack(fill="x")

        cols = ("nombre", "area", "peso", "ratio", "estado")
        tree = ttk.Treeview(self, columns=cols, show="headings", height=18)
        titulos = ["Perfil", "Área [cm²]", "Peso [kg/m]", "Ratio", "Estado"]
        for c, t, w in zip(cols, titulos, [170, 80, 90, 70, 180]):
            tree.heading(c, text=t, command=lambda col=c: self._ordenar(col))
            tree.column(c, width=w, anchor="w")
        tree.pack(fill="both", expand=True, padx=10)

        self._por_item: dict[str, CandidatoCatalogo] = {}
        for c in resultado.candidatos:
            if c.reporte is not None:
                ratio_txt = f"{c.reporte.ratio_max_global:.3f}"
                estado = "VERIFICA" if c.verifica else "NO VERIFICA"
            else:
                ratio_txt = "—"
                estado = f"ERROR: {c.error}"
            tags = ["verifica" if c.verifica else "no_verifica"]
            if propuesta is not None and c is propuesta:
                tags.append("propuesta")
            item = tree.insert("", "end", tags=tags, values=(
                c.nombre, f"{c.area:.2f}", f"{c.peso_kg_m:.2f}", ratio_txt, estado))
            self._por_item[item] = c
            if "propuesta" in tags:
                tree.selection_set(item)
                tree.see(item)
        tree.tag_configure("verifica", foreground="#1a7f1a")
        tree.tag_configure("no_verifica", foreground="#c00000")
        tree.tag_configure("propuesta", background="#dff0d8")
        self.tree = tree
        self._orden_desc: dict[str, bool] = {}
        tree.bind("<Double-1>", lambda e: self._usar_seleccionado())

        botones = ttk.Frame(self, padding=10)
        botones.pack(fill="x")
        ttk.Button(botones, text="Cerrar", command=self.destroy).pack(side="right")
        ttk.Button(botones, text="Usar este perfil",
                   command=self._usar_seleccionado).pack(side="right", padx=(0, 6))

    def _ordenar(self, col: str):
        """Ordena por la columna clicada; clics sucesivos alternan asc/desc."""
        desc = not self._orden_desc.get(col, True)
        self._orden_desc = {col: desc}

        def clave(item):
            v = self.tree.set(item, col)
            try:
                return (0, float(v))
            except ValueError:
                return (1, v.lower())  # texto, y "—" al final entre los numéricos

        items = sorted(self.tree.get_children(""), key=clave, reverse=desc)
        for i, item in enumerate(items):
            self.tree.move(item, "", i)

    def _usar_seleccionado(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Elegí un perfil", "Seleccioná una fila de la lista.", parent=self)
            return
        candidato = self._por_item[sel[0]]
        if not candidato.verifica:
            if not messagebox.askyesno(
                "Perfil que no verifica",
                f"{candidato.nombre} NO verifica para esta correa. ¿Usarlo igual?",
                parent=self,
            ):
                return
        self.on_elegir(candidato)
        self.destroy()


# ===========================================================================
#  EDITOR DE UNA CORREA — las pestañas Perfil/Geometría/Hipótesis/Opciones/
#  Configuración/Resultado, para el caso de UNA correa del proyecto.
# ===========================================================================
# Nivel con que se cargó la acción de viento W (factor de carga en las combinaciones últimas).
_ETIQUETA_VIENTO = {
    "1.6": "1,6 — W de servicio (CIRSOC 102-2005)",
    "1.5": "1,5 — W de servicio (admisible, nota (*) de A.4.3)",
    "1": "1,0 — W último (CIRSOC 102-25 / Ingrowind)",
}


class EditorCorreaFrame(ttk.Frame):
    """Reproduce las mismas pestañas de entrada que antes tenía la
    ventana principal, ahora embebidas en un Frame para poder editar
    UNA correa dentro de un `Proyecto` (Bloque 1). No conoce archivos
    ni proyectos: solo edita el dict `caso` recibido y lo devuelve
    con `obtener_caso()`."""

    def __init__(self, master, caso: dict, tipo_correa: str = "cubierta"):
        super().__init__(master)
        self.caso = caso
        self.tipo_correa = tipo_correa

        self._construir_barra_superior()
        self._construir_banner_tipo()
        self._construir_notebook()
        self._cargar_caso_en_widgets()
        self._registrar_traces_banner()
        self._actualizar_banner_tipo()

        self.status = tk.StringVar(value="Listo.")
        ttk.Label(self, textvariable=self.status, anchor="w",
                  relief="sunken", padding=(6, 2)).pack(side="bottom", fill="x")

    def _construir_barra_superior(self):
        barra = ttk.Frame(self, padding=(8, 8))
        barra.pack(side="top", fill="x")
        ttk.Button(barra, text="Calcular", command=self._calcular).pack(side="left")
        ttk.Label(barra, text="  Cargá los datos en las pestañas y presioná Calcular para ver el Resultado.",
                  foreground="#666").pack(side="left")

    def _construir_banner_tipo(self):
        """Franja SIEMPRE visible (no vive dentro de ninguna pestaña, así se ve
        sin importar en qué pestaña esté parado el usuario) con qué se está
        calculando en criollo: tipo de correa (cubierta/lateral/frente-posterior/
        entrepiso, definido al crear la correa en el proyecto) y armado de la
        sección (perfil simple, dos perfiles espalda con espalda, o tubo de dos
        C enfrentadas, ver `dominio.TipoArmado`). Si el usuario tocó
        'Correa lateral' (Geometría) o el límite de flecha (Configuración) de
        forma que ya no coincide con el tipo de correa del proyecto, se avisa
        acá en vez de fallar en silencio con el supuesto equivocado."""
        banner = ttk.Frame(self, padding=(8, 4))
        banner.pack(side="top", fill="x")
        self.v_banner_tipo = tk.StringVar()
        self.v_banner_armado = tk.StringVar()
        self.v_banner_aviso = tk.StringVar()
        ttk.Label(banner, textvariable=self.v_banner_tipo, font=("", 10, "bold")).pack(side="left")
        ttk.Label(banner, text="   ·   ", foreground="#999").pack(side="left")
        ttk.Label(banner, textvariable=self.v_banner_armado, font=("", 10, "bold")).pack(side="left")
        ttk.Label(banner, textvariable=self.v_banner_aviso, foreground="#B45309",
                  wraplength=520, justify="left").pack(side="left", padx=(14, 0))

    def _registrar_traces_banner(self):
        for var in (self.v_p_armado_tipo, self.v_g_correa_lateral, self.v_c_tipo_flecha):
            var.trace_add("write", self._actualizar_banner_tipo)

    def _actualizar_banner_tipo(self, *_args):
        self.v_banner_tipo.set(f"Tipo de correa: {NOMBRES_TIPO_CORREA.get(self.tipo_correa, self.tipo_correa).upper()}")
        nombres_armado = {"simple": "SIMPLE", "espalda_espalda": "ESPALDA CON ESPALDA",
                          "tubo": "TUBO (dos C enfrentadas)"}
        armado = self.v_p_armado_tipo.get()
        self.v_banner_armado.set(f"Armado: {nombres_armado.get(armado, armado.upper())}")

        avisos = []
        lateral_esperado = CORREA_LATERAL_POR_TIPO.get(self.tipo_correa, False)
        if bool(self.v_g_correa_lateral.get()) != lateral_esperado:
            avisos.append(
                "⚠ 'Correa lateral' (Geometría) no coincide con el tipo de correa del proyecto."
            )
        flecha_esperada = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(self.tipo_correa, "cubierta")
        if self.v_c_tipo_flecha.get() != flecha_esperada:
            avisos.append(
                f"⚠ El límite de flecha (Configuración) está en «{self.v_c_tipo_flecha.get()}»; "
                f"para este tipo de correa se esperaría «{flecha_esperada}»."
            )
        self.v_banner_aviso.set("   ".join(avisos))

    def obtener_caso(self) -> dict:
        return self._volcar_widgets_en_caso()

    def _construir_notebook(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self.tab_perfil_geo = self._crear_tab_scrollable("Perfil y geometría")
        self.tab_cargas = self._crear_tab_scrollable("Cargas")
        self.tab_cfg = self._crear_tab_scrollable("Configuración")
        self.tab_res = self._crear_tab_scrollable("Resultado")
        self.tab_diag = self._crear_tab_scrollable("Diagramas")

        self._armar_tab_perfil_geometria()
        self._armar_tab_cargas()
        self._armar_tab_configuracion()
        self._armar_tab_resultado()
        self._armar_tab_diagramas()

    def _crear_tab_scrollable(self, texto: str) -> ttk.Frame:
        """Crea una pestaña nueva del notebook con scroll VERTICAL (rueda del
        mouse + scrollbar) — necesario porque varias pestañas (Cargas,
        Configuración, Diagramas) ya no entran completas en la ventana. Cada
        `_armar_tab_*` sigue armando su contenido exactamente igual, solo
        cambia el contenedor raíz: el `Frame` devuelto acá (no el que se
        agrega directamente al notebook, que solo hospeda el `Canvas`).
        `self.nb.select(...)` debe usar el atributo `.tab_exterior` del frame
        devuelto (ver `_calcular`), no el frame en sí, porque el que está
        agregado al notebook es el exterior."""
        exterior = ttk.Frame(self.nb)
        self.nb.add(exterior, text=texto)

        canvas = tk.Canvas(exterior, highlightthickness=0)
        scrollbar = ttk.Scrollbar(exterior, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        interior = ttk.Frame(canvas, padding=10)
        interior.tab_exterior = exterior
        ventana_id = canvas.create_window((0, 0), window=interior, anchor="nw")

        interior.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(ventana_id, width=e.width))

        def _rueda_mouse(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _rueda_mouse))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        return interior

    # -- Tab Perfil + Geometría (fusionadas, con esquemas) -------------------
    def _armar_tab_perfil_geometria(self):
        contenedor = self.tab_perfil_geo
        contenedor.columnconfigure(0, weight=0)
        contenedor.columnconfigure(1, weight=1)
        contenedor.rowconfigure(0, weight=1)

        entrada = ttk.Frame(contenedor)
        entrada.grid(row=0, column=0, sticky="ns")
        col_perfil = ttk.Frame(entrada)
        col_perfil.pack(fill="x")
        col_geo = ttk.Frame(entrada)
        col_geo.pack(fill="x", pady=(12, 0))

        self._armar_bloque_perfil(col_perfil)
        self._armar_bloque_geometria(col_geo)
        self._armar_esquemas(contenedor)

        # Redibuja los esquemas cada vez que cambia cualquier dato de perfil
        # o geometría (perfil, acero, geometría del pórtico) — se registra
        # acá porque recién ahora existen TODAS las variables involucradas.
        for var in (
            self.v_p_modo, self.v_p_tipo_cat, self.v_p_nombre_cat, self.v_p_tipo_man,
            self.v_p_H, self.v_p_B, self.v_p_B2, self.v_p_D, self.v_p_t, self.v_p_R,
            self.v_p_armado_tipo, self.v_p_armado_sep_mm,
            self.v_a_modo, self.v_a_nombre, self.v_a_Fy, self.v_a_Fu,
            self.v_g_sep_porticos, self.v_g_sep_correas, self.v_g_n_tillas,
            self.v_g_condicion, self.v_g_n_porticos, self.v_g_pendiente,
            self.v_g_longitud_solape, self.v_g_correa_lateral,
            self.v_g_t_intermedio_mm, self.v_g_usar_t_intermedio,
        ):
            var.trace_add("write", self._actualizar_esquemas)
        self._actualizar_esquemas()

    def _armar_bloque_perfil(self, f):
        self.v_p_modo = tk.StringVar()
        modo_frame = ttk.Frame(f)
        modo_frame.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Radiobutton(modo_frame, text="Catálogo", variable=self.v_p_modo, value="catalogo",
                         command=self._on_perfil_modo).pack(side="left")
        ttk.Radiobutton(modo_frame, text="Manual", variable=self.v_p_modo, value="manual",
                         command=self._on_perfil_modo).pack(side="left", padx=(12, 0))

        # -- bloque catálogo --
        self.frame_cat = ttk.LabelFrame(f, text="Perfil de catálogo (PENTA-KA)", padding=8)
        self.frame_cat.grid(row=1, column=0, columnspan=2, sticky="we", pady=4)
        self.v_p_tipo_cat = tk.StringVar(value="C")
        tf = ttk.Frame(self.frame_cat)
        tf.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(tf, text="C", variable=self.v_p_tipo_cat, value="C",
                         command=self._refrescar_lista_catalogo).pack(side="left")
        ttk.Radiobutton(tf, text="Z", variable=self.v_p_tipo_cat, value="Z",
                         command=self._refrescar_lista_catalogo).pack(side="left", padx=(8, 0))

        self.v_p_nombre_cat = tk.StringVar()
        ttk.Label(self.frame_cat, text="Perfil (escribí para filtrar)").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.combo_cat = ttk.Combobox(self.frame_cat, textvariable=self.v_p_nombre_cat, width=32)
        self.combo_cat.grid(row=2, column=0, sticky="we", pady=(0, 4))
        self.combo_cat.bind("<KeyRelease>", self._filtrar_catalogo)
        self._refrescar_lista_catalogo()

        ttk.Button(self.frame_cat, text="Proponer sección de catálogo...",
                   command=self._proponer_seccion_catalogo).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # -- bloque manual --
        self.frame_man = ttk.LabelFrame(f, text="Dimensiones manuales (mm, exteriores)", padding=8)
        self.frame_man.grid(row=2, column=0, columnspan=2, sticky="we", pady=4)
        self.v_p_tipo_man = tk.StringVar(value="C")
        self.v_p_H = _DoubleVar(value=180.0, etiqueta="Altura H (mm)")
        self.v_p_B = _DoubleVar(value=100.0, etiqueta="Ancho de ala B (mm)")
        self.v_p_B2 = tk.StringVar(value="")
        self.v_p_D = _DoubleVar(value=30.0, etiqueta="Labio D (mm)")
        self.v_p_t = _DoubleVar(value=2.5, etiqueta="Espesor t (mm)")
        self.v_p_R = _DoubleVar(value=2.5, etiqueta="Radio R (mm)")
        _fila(self.frame_man, 0, "Tipo (C/Z)", _combo(self.v_p_tipo_man, ["C", "Z"]))
        _fila(self.frame_man, 1, "H (altura alma) [mm]", _entry(self.v_p_H))
        _fila(self.frame_man, 2, "B (ancho ala sup.) [mm]", _entry(self.v_p_B))
        _fila(self.frame_man, 3, "B2 (ancho ala inf., vacío=B) [mm]", _entry(self.v_p_B2))
        _fila(self.frame_man, 4, "D (longitud labio) [mm]", _entry(self.v_p_D))
        _fila(self.frame_man, 5, "t (espesor) [mm]", _entry(self.v_p_t))
        _fila(self.frame_man, 6, "R (radio interior) [mm]", _entry(self.v_p_R))

        # -- acero --
        self.frame_acero = ttk.LabelFrame(f, text="Acero", padding=8)
        self.frame_acero.grid(row=3, column=0, columnspan=2, sticky="we", pady=4)
        self.v_a_modo = tk.StringVar(value="catalogo")
        af = ttk.Frame(self.frame_acero)
        af.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(af, text="Catálogo", variable=self.v_a_modo, value="catalogo",
                         command=self._on_acero_modo).pack(side="left")
        ttk.Radiobutton(af, text="Manual (Fy/Fu)", variable=self.v_a_modo, value="manual",
                         command=self._on_acero_modo).pack(side="left", padx=(12, 0))
        self.v_a_nombre = tk.StringVar(value="F-24")
        self.combo_acero = _combo(self.v_a_nombre, sorted(CATALOGO_ACEROS))(self.frame_acero)
        self.combo_acero.grid(row=1, column=0, sticky="w", pady=4)
        self.v_a_Fy = _DoubleVar(value=23.5, etiqueta="Fy")
        self.v_a_Fu = _DoubleVar(value=41.0, etiqueta="Fu")
        self.frame_acero_manual = ttk.Frame(self.frame_acero)
        self.frame_acero_manual.grid(row=2, column=0, sticky="w")
        _fila(self.frame_acero_manual, 0, "Fy [kN/cm²]", _entry(self.v_a_Fy))
        _fila(self.frame_acero_manual, 1, "Fu [kN/cm²]", _entry(self.v_a_Fu))

        # -- armado (perfil simple / sección compuesta espalda-con-espalda) --
        self.frame_armado = ttk.LabelFrame(f, text="Configuración de armado", padding=8)
        self.frame_armado.grid(row=4, column=0, columnspan=2, sticky="we", pady=4)
        self.v_p_armado_tipo = tk.StringVar(value="simple")
        self.combo_armado = _fila(
            self.frame_armado, 0, "Armado",
            _combo(self.v_p_armado_tipo, ["simple", "espalda_espalda", "tubo"]))
        self.combo_armado.bind("<<ComboboxSelected>>", lambda e: self._on_armado_tipo())
        self.v_p_armado_sep_mm = _DoubleVar(value=0.0, etiqueta="Separación entre almas (mm)")
        self.entry_armado_sep = _fila(
            self.frame_armado, 1, "Separación entre almas [mm]", _entry(self.v_p_armado_sep_mm))
        self.v_p_armado_nota = tk.StringVar()
        ttk.Label(self.frame_armado, textvariable=self.v_p_armado_nota,
                  foreground="#666", wraplength=320, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self._on_armado_tipo()

        self.v_p_modo.set("catalogo")
        self._on_perfil_modo()
        self._on_acero_modo()

    def _tipo_perfil_actual(self) -> str:
        """'C'/'Z' del perfil cargado, sin necesidad de armar el `PerfilCZ`
        completo (`_perfil_actual` puede fallar con datos a medio cargar) —
        usado para restringir el armado "tubo" a perfiles C (ver
        `dominio.TipoArmado.TUBO`/`geometria_seccion.reflejo_canal_b_tubo`:
        en un Z los labios no quedan del mismo lado, no cierra una celda)."""
        return self.v_p_tipo_cat.get() if self.v_p_modo.get() == "catalogo" else self.v_p_tipo_man.get()

    def _on_armado_tipo(self, *_):
        tipo_perfil = self._tipo_perfil_actual()
        es_tubo_valido = tipo_perfil == "C"
        valores = ["simple", "espalda_espalda", "tubo"] if es_tubo_valido else ["simple", "espalda_espalda"]
        if hasattr(self, "combo_armado"):
            self.combo_armado["values"] = valores
        if self.v_p_armado_tipo.get() == "tubo" and not es_tubo_valido:
            self.v_p_armado_tipo.set("simple")

        armado_tipo = self.v_p_armado_tipo.get()
        self.entry_armado_sep.configure(state="normal" if armado_tipo == "espalda_espalda" else "disabled")
        if armado_tipo == "espalda_espalda":
            nota = ("Espalda con espalda: dos perfiles idénticos al de arriba, unidos alma "
                    "con alma, formando una I. 0 mm = almas en contacto directo (caso típico).")
        elif armado_tipo == "tubo":
            nota = ("Tubo: dos perfiles C idénticos al de arriba, enfrentados por las alas, "
                    "formando una celda cerrada — solo disponible para perfiles C. Sin "
                    "separación configurable (unión directa ala con ala). Aproximación de "
                    "ingeniería sin validar aún contra AISI S100 B4 — ver advertencia en el "
                    "reporte de pandeo lateral-torsional.")
        else:
            nota = "Simple: un solo perfil, comportamiento original."
        self.v_p_armado_nota.set(nota)

    def _refrescar_lista_catalogo(self):
        entradas = CATALOGO_C if self.v_p_tipo_cat.get() == "C" else CATALOGO_Z
        self._nombres_catalogo_actual = [e.nombre for e in entradas]
        self.combo_cat["values"] = self._nombres_catalogo_actual
        # El nombre seleccionado puede quedar de un tipo de perfil anterior
        # (p.ej. "C 180x100x30x2.5" tras pasar a Z) — al cambiar C/Z hay que
        # resincronizarlo con la lista nueva, si no el combo sigue mostrando
        # un perfil que ya no corresponde al tipo elegido.
        if self.v_p_nombre_cat.get() not in self._nombres_catalogo_actual:
            self.v_p_nombre_cat.set(
                self._nombres_catalogo_actual[0] if self._nombres_catalogo_actual else "")

    def _filtrar_catalogo(self, event=None):
        if event is not None and event.keysym in ("Up", "Down", "Left", "Right", "Return"):
            return
        texto = self.v_p_nombre_cat.get().upper()
        filtrados = [n for n in self._nombres_catalogo_actual if texto in n.upper()]
        self.combo_cat["values"] = filtrados or self._nombres_catalogo_actual

    def _on_perfil_modo(self):
        if self.v_p_modo.get() == "catalogo":
            self.frame_cat.grid()
            self.frame_man.grid_remove()
        else:
            self.frame_cat.grid_remove()
            self.frame_man.grid()

    def _on_acero_modo(self):
        if self.v_a_modo.get() == "catalogo":
            self.combo_acero.grid()
            self.frame_acero_manual.grid_remove()
        else:
            self.combo_acero.grid_remove()
            self.frame_acero_manual.grid()

    # -- Bloque Geometría ------------------------------------------------------
    def _armar_bloque_geometria(self, f):
        self.v_g_sep_porticos = _DoubleVar(value=6.0, etiqueta="Luz entre pórticos (m)")
        self.v_g_sep_correas = _DoubleVar(value=1.5, etiqueta="Separación entre correas (m)")
        self.v_g_n_tillas = _IntVar(value=0, etiqueta="Cantidad de tillas")
        self.v_g_condicion = tk.StringVar(value="simple")
        # n_porticos = n_luces + 1 (cada pórtico es un apoyo; en Z continua
        # cada pórtico ES apoyo). El caso/JSON sigue guardando n_luces, la UI
        # ahora pide n_porticos y se convierte al volcar/cargar widgets.
        self.v_g_n_porticos = _IntVar(value=2, etiqueta="Cantidad de pórticos")
        self.v_g_pendiente = _DoubleVar(value=10.0, etiqueta="Pendiente de cubierta (°)")
        self.v_g_lu = tk.StringVar(value="—")

        _fila(f, 0, "Luz entre pórticos [m]", _entry(self.v_g_sep_porticos))
        _fila(f, 1, "Separación entre correas [m]", _entry(self.v_g_sep_correas))
        _fila(f, 2, "Cantidad de tillas", _entry(self.v_g_n_tillas))
        self.combo_cond = _fila(f, 3, "Condición de apoyo", _combo(self.v_g_condicion, ["simple", "continua"]))
        self.combo_cond.bind("<<ComboboxSelected>>", lambda e: self._on_condicion_apoyo())
        self.entry_n_porticos = _fila(f, 4, "Cantidad de pórticos", _entry(self.v_g_n_porticos))
        _fila(f, 5, "Pendiente del techo [grados]", _entry(self.v_g_pendiente))

        self.v_g_correa_lateral = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            f, text="Correa lateral (cerramiento de pared, sin proyección por pendiente)",
            variable=self.v_g_correa_lateral).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(f, text="Si está activo: el viento sigue yendo al eje fuerte, pero las cargas "
                          "gravitatorias (D, L, Lr, S, R) ya NO se proyectan con la pendiente "
                          "de arriba (no aplica a un paramento vertical).",
                  foreground="#666", wraplength=320, justify="left").grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(0, 6))

        fila_lu = ttk.Frame(f)
        fila_lu.grid(row=8, column=0, columnspan=2, sticky="w", pady=(6, 10))
        ttk.Label(fila_lu, text="Separación entre tillas (Lu, long. no arriostrada) = ").pack(side="left")
        ttk.Label(fila_lu, textvariable=self.v_g_lu, font=("", 9, "bold")).pack(side="left")

        # -- Solape (solo Z continua) — automático en TODOS los apoyos internos,
        # el usuario solo indica la longitud de empalme. --
        self.frame_solapes = ttk.LabelFrame(f, text="Solape (solo Z continua)", padding=8)
        self.frame_solapes.grid(row=9, column=0, columnspan=2, sticky="we")
        self.v_g_longitud_solape = _DoubleVar(value=0.0, etiqueta="Longitud de solape (m)")
        self.entry_longitud_solape = _fila(
            self.frame_solapes, 0, "Longitud de empalme [m]", _entry(self.v_g_longitud_solape))
        self.v_g_longitud_solape.trace_add("write", self._on_longitud_solape)
        ttk.Label(self.frame_solapes,
                  text="Correas Z: SIEMPRE continuas, empalme fijo = "
                       f"{FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz entre pórticos a cada "
                       f"lado del apoyo ({2 * FRACCION_EMPALME_Z_POR_LADO:.0%} en total, valor "
                       "mostrado), en todos los apoyos internos.",
                  foreground="#666", wraplength=320, justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        ttk.Label(self.frame_solapes,
                  text="Con longitud de empalme > 0 se verifican SIEMPRE los dos tramos: "
                       "el tramo con empalme (zona de solape, perfil a doble espesor) y el "
                       "tramo sin empalme (perfil simple), cada uno contra sus propias "
                       "solicitaciones — ya no es opcional. No se puede combinar con "
                       "\"vanos intermedios\" de abajo.",
                  foreground="#666", wraplength=320, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # -- Vanos intermedios (solo Z continua) — mismo perfil (H,B,D,R),
        # solo cambia el espesor respecto de los vanos EXTREMOS (1er y
        # último — siempre los más solicitados, ver `main.py`). --
        self.frame_dos_secciones = ttk.LabelFrame(
            f, text="Vanos intermedios (solo Z continua, opcional)", padding=8)
        self.frame_dos_secciones.grid(row=10, column=0, columnspan=2, sticky="we", pady=(8, 0))
        self.v_g_usar_t_intermedio = tk.BooleanVar(value=False)
        self.check_usar_t_intermedio = ttk.Checkbutton(
            self.frame_dos_secciones, text="Usar espesor distinto en los vanos intermedios",
            variable=self.v_g_usar_t_intermedio, command=self._on_usar_t_intermedio)
        self.check_usar_t_intermedio.grid(row=0, column=0, columnspan=2, sticky="w")
        self.v_g_t_intermedio_mm = _DoubleVar(value=2.5, etiqueta="Espesor de vanos intermedios (mm)")
        self.entry_t_intermedio = _fila(
            self.frame_dos_secciones, 1, "Espesor vanos intermedios, t [mm]",
            _entry(self.v_g_t_intermedio_mm))
        self.btn_proponer_t_intermedio = ttk.Button(
            self.frame_dos_secciones, text="Proponer espesor de vanos intermedios...",
            command=self._proponer_t_intermedio)
        self.btn_proponer_t_intermedio.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.v_g_advertencia_t_intermedio = tk.StringVar(value="")
        ttk.Label(self.frame_dos_secciones, textvariable=self.v_g_advertencia_t_intermedio,
                  foreground="#a15c00", wraplength=320, justify="left").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Label(self.frame_dos_secciones,
                  text="Mismo perfil (H, B, D, R) que el definido arriba, solo cambia el "
                       "espesor. Los vanos extremos (1° y último — siempre los más "
                       "solicitados) SIEMPRE usan el espesor del perfil de arriba: por la "
                       "disposición de los momentos flectores de una correa continua, los "
                       "vanos intermedios normalmente están MENOS solicitados y admiten un "
                       "espesor igual o menor — el botón de arriba busca el más delgado del "
                       "catálogo que todavía verifica.",
                  foreground="#666", wraplength=320, justify="left").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        self._on_condicion_apoyo()

    def _hay_empalme(self) -> bool:
        """True si hay solape configurado (longitud > 0) — a partir de acá
        `verificar_empalme` (con/sin empalme, ver `entrada.construir_entrada`)
        se activa SIEMPRE, ya no es una casilla manual."""
        try:
            return self.v_g_condicion.get() == "continua" and float(self.v_g_longitud_solape.get()) > 0
        except (tk.TclError, ValueError):
            return False

    def _on_condicion_apoyo(self):
        if self.v_g_condicion.get() == "simple":
            self.v_g_n_porticos.set(2)
            self.entry_n_porticos.configure(state="disabled")
            self.v_g_longitud_solape.set(0.0)
            self.entry_longitud_solape.configure(state="disabled")
            self.v_g_usar_t_intermedio.set(False)
            self.check_usar_t_intermedio.configure(state="disabled")
        else:
            if self.v_g_n_porticos.get() < 3:
                self.v_g_n_porticos.set(3)
            self.entry_n_porticos.configure(state="normal")
            self.entry_longitud_solape.configure(state="normal")
            self.check_usar_t_intermedio.configure(state="normal")
        self._on_usar_t_intermedio()
        self._on_longitud_solape()
        self._aplicar_reglas_z()

    def _aplicar_reglas_z(self):
        """Correas Z: condición 'continua' y longitud de empalme fijas (no
        editables), ver `entrada.geometria_efectiva`. Se llama desde los
        traces de perfil/geometría: solo hace `.set()` si el valor cambia,
        para no re-disparar los traces en bucle."""
        if not hasattr(self, "combo_cond") or not hasattr(self, "v_p_tipo_man"):
            return
        if self._tipo_perfil_actual() != "Z":
            self.combo_cond.configure(state="readonly")
            continua = self.v_g_condicion.get() == "continua"
            self.entry_longitud_solape.configure(state="normal" if continua else "disabled")
            return
        if self.v_g_condicion.get() != "continua":
            self.v_g_condicion.set("continua")
            self._on_condicion_apoyo()   # vuelve a entrar acá, ya con 'continua'
            return
        self.combo_cond.configure(state="disabled")
        try:
            longitud = round(longitud_empalme_z(float(self.v_g_sep_porticos.get())), 4)
            actual = float(self.v_g_longitud_solape.get())
        except (tk.TclError, ValueError):
            actual, longitud = None, None
        if longitud is not None and actual != longitud:
            self.v_g_longitud_solape.set(longitud)
        self.entry_longitud_solape.configure(state="disabled")

    def _on_usar_t_intermedio(self):
        activo = self.v_g_condicion.get() == "continua" and self.v_g_usar_t_intermedio.get()
        self.entry_t_intermedio.configure(state="normal" if activo else "disabled")

    def _on_longitud_solape(self, *_):
        """Con solape configurado, "verificar tramo de empalme" pasa a estar
        SIEMPRE activo (ver `_hay_empalme`) — mutuamente excluyente con
        "vanos intermedios" (`main.calcular_correa_verificacion_empalmes` vs.
        `calcular_correa_dos_secciones`, no se combinan en esta UI): si hay
        empalme, se desactiva y bloquea esa casilla en vez de dejar que el
        usuario llegue a una combinación inválida en `_calcular`."""
        if not hasattr(self, "check_usar_t_intermedio"):
            return
        if self._hay_empalme():
            self.v_g_usar_t_intermedio.set(False)
            self._on_usar_t_intermedio()
            self.check_usar_t_intermedio.configure(state="disabled")
        elif self.v_g_condicion.get() == "continua":
            self.check_usar_t_intermedio.configure(state="normal")

    # -- Esquemas (matplotlib) -------------------------------------------------
    def _armar_esquemas(self, contenedor):
        marco = ttk.Frame(contenedor)
        marco.grid(row=0, column=1, sticky="nsew", padx=(16, 0))

        self.fig_esquemas = Figure(figsize=(5.4, 8.6), dpi=90)
        self.ax_seccion = self.fig_esquemas.add_subplot(3, 1, 1)
        self.ax_elevacion = self.fig_esquemas.add_subplot(3, 1, 2)
        self.ax_pendiente = self.fig_esquemas.add_subplot(3, 1, 3)
        self.fig_esquemas.tight_layout(pad=2.5)

        self.canvas_esquemas = FigureCanvasTkAgg(self.fig_esquemas, master=marco)
        self.canvas_esquemas.get_tk_widget().pack(fill="both", expand=True)

    def _acero_actual(self) -> Acero:
        """El `Acero` armado a partir de los widgets de la pestaña (catálogo
        o Fy/Fu manual) — reusado por `_perfil_actual` y por la propuesta de
        sección de catálogo (`_proponer_seccion_catalogo`)."""
        if self.v_a_modo.get() == "catalogo":
            return acero_por_nombre(self.v_a_nombre.get())
        return Acero(Fy=float(self.v_a_Fy.get()), Fu=float(self.v_a_Fu.get()))

    def _perfil_actual(self) -> PerfilCZ:
        """Arma el `PerfilCZ` a partir de los widgets de la pestaña, para
        vista previa en los esquemas. Puede lanzar excepción si los campos
        están incompletos/inválidos mientras el usuario todavía está
        tipeando — el llamador la ignora y deja el último dibujo válido."""
        ac = self._acero_actual()
        if self.v_p_modo.get() == "catalogo":
            nombre = self.v_p_nombre_cat.get().strip()
            if nombre.upper().startswith("C"):
                return buscar_c(nombre).a_perfil_cz(ac)
            elif nombre.upper().startswith("Z"):
                return buscar_z(nombre).a_perfil_cz(ac)
            raise ValueError(f"nombre_catalogo {nombre!r} no empieza con 'C' ni 'Z'.")
        B2_mm = _f_opt(self.v_p_B2.get())
        return PerfilCZ(
            tipo=self.v_p_tipo_man.get(), H=float(self.v_p_H.get()) / 10.0,
            B=float(self.v_p_B.get()) / 10.0,
            B2=(B2_mm / 10.0 if B2_mm is not None else None),
            D=float(self.v_p_D.get()) / 10.0, t=float(self.v_p_t.get()) / 10.0,
            R=float(self.v_p_R.get()) / 10.0, acero=ac,
        )

    def _proponer_seccion_catalogo(self):
        """Corre `seleccion_catalogo.proponer_perfil_catalogo` sobre TODO el
        catálogo del tipo (C/Z) actualmente seleccionado, con la geometría,
        hipótesis de carga y configuración YA cargadas en las otras
        pestañas (no requiere haber elegido antes un perfil puntual, a
        diferencia de "Calcular") — abre `DialogoPropuestaCatalogo` con el
        resultado."""
        try:
            caso = self._volcar_widgets_en_caso()
            geo, hipotesis, opciones, config = _entrada_comun(caso)
            if not hipotesis:
                raise ValueError(
                    "Cargá al menos una hipótesis de carga (pestaña 'Cargas') "
                    "antes de proponer una sección.")
            ac = self._acero_actual()
            armado = self._armado_actual()
            _validar_entrada(armado, bool(geo.solapes), None)
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error", str(exc))
            return

        # Mismo tipo (C/Z) que el perfil cargado: la geometría del caso (Z
        # continua con empalme) depende de él, ver `entrada.geometria_efectiva`.
        tipo = self._tipo_perfil_actual()

        def al_terminar(resultado):
            self.status.set("Listo.")
            DialogoPropuestaCatalogo(self, resultado, on_elegir=self._aplicar_perfil_propuesto)

        def al_fallar(exc):
            self.status.set(f"Error: {exc}")
            messagebox.showerror("Error al proponer sección", str(exc))

        self.status.set(f"Recorriendo catálogo {tipo}...")
        DialogoProgreso(
            self, f"Proponiendo sección de catálogo {tipo}",
            lambda progreso: proponer_perfil_catalogo(
                tipo, geo, hipotesis, opciones, config, ac, armado=armado, progreso=progreso),
            al_terminar, al_fallar, al_cancelar=lambda: self.status.set("Propuesta cancelada."))

    def _aplicar_perfil_propuesto(self, candidato: CandidatoCatalogo):
        """Vuelca el perfil propuesto/elegido en los widgets de catálogo
        (modo Catálogo) — no cambia acero ni ninguna otra pestaña."""
        self.v_p_modo.set("catalogo")
        self._on_perfil_modo()
        tipo = candidato.nombre.strip()[:1].upper()
        if self.v_p_tipo_cat.get() != tipo:
            self.v_p_tipo_cat.set(tipo)
            self._refrescar_lista_catalogo()
        self.v_p_nombre_cat.set(candidato.nombre)
        self.status.set(f"Perfil aplicado: {candidato.nombre}")

    def _geo_actual(self) -> GeometriaPortico:
        """Ídem `_perfil_actual`, para `GeometriaPortico`."""
        n_porticos = int(self.v_g_n_porticos.get())
        n_luces = n_porticos - 1
        solapes = _solapes_automaticos(n_luces, float(self.v_g_longitud_solape.get()))
        return GeometriaPortico(
            separacion_porticos=float(self.v_g_sep_porticos.get()),
            separacion_correas=float(self.v_g_sep_correas.get()),
            n_tillas=int(self.v_g_n_tillas.get()), condicion_apoyo=self.v_g_condicion.get(),
            n_luces=n_luces, pendiente_grados=float(self.v_g_pendiente.get()),
            solapes=solapes, correa_lateral=bool(self.v_g_correa_lateral.get()),
        )

    def _armado_actual(self) -> ConfiguracionArmado:
        """Ídem `_perfil_actual`, para `ConfiguracionArmado` (pestaña Perfil,
        bloque "Configuración de armado")."""
        return ConfiguracionArmado(
            tipo=TipoArmado(self.v_p_armado_tipo.get()),
            separacion_almas=float(self.v_p_armado_sep_mm.get()) / 10.0,
        )

    def _actualizar_esquemas(self, *_):
        if not hasattr(self, "fig_esquemas") or not hasattr(self, "v_g_longitud_solape"):
            return
        self._on_armado_tipo()
        self._aplicar_reglas_z()
        try:
            perfil = self._perfil_actual()
        except _ERRORES_DE_FORMULARIO:
            logger.debug("Redibujado en vivo: perfil incompleto/inválido", exc_info=True)
            perfil = None
        try:
            geo = self._geo_actual()
        except _ERRORES_DE_FORMULARIO:
            logger.debug("Redibujado en vivo: geometría incompleta/inválida", exc_info=True)
            geo = None

        if perfil is not None:
            try:
                armado = self._armado_actual()
            except _ERRORES_DE_FORMULARIO:
                logger.debug("Redibujado en vivo: armado incompleto/inválido", exc_info=True)
                armado = ConfiguracionArmado()
            correa_lateral = bool(self.v_g_correa_lateral.get())
            if armado.tipo == TipoArmado.SIMPLE:
                dibujar_seccion(self.ax_seccion, perfil, correa_lateral=correa_lateral)
            elif armado.tipo == TipoArmado.TUBO:
                try:
                    dibujar_seccion_tubo(self.ax_seccion, perfil, correa_lateral=correa_lateral)
                except ValueError:
                    logger.debug("Redibujado en vivo: tubo inválido (perfil no-C)", exc_info=True)
            else:
                dibujar_seccion_espalda_espalda(
                    self.ax_seccion, perfil, armado.separacion_almas, correa_lateral=correa_lateral)
        if geo is not None:
            dibujar_elevacion_correa(self.ax_elevacion, geo)
            dibujar_pendiente(self.ax_pendiente, geo)
            self.v_g_lu.set(f"{geo.longitud_no_arriostrada:.3f} m")
        else:
            self.v_g_lu.set("—")
        self.fig_esquemas.tight_layout(pad=2.5)
        self.canvas_esquemas.draw_idle()
        self._actualizar_advertencia_t_intermedio(perfil)

    def _actualizar_advertencia_t_intermedio(self, perfil_extremo: PerfilCZ | None) -> None:
        """Avisa si el espesor cargado a mano para los vanos intermedios es
        MAYOR O IGUAL al de los vanos extremos: por la disposición de los
        momentos flectores en una correa continua (ver docstring del bloque
        "Vanos intermedios"), los intermedios normalmente están MENOS
        solicitados, así que un espesor igual o mayor ahí suele ser un error
        de carga de datos, no una decisión de diseño real. Es solo un aviso
        (no bloquea el cálculo): puede haber correas atípicas donde sí
        corresponda."""
        if not hasattr(self, "v_g_advertencia_t_intermedio"):
            return
        if not self.v_g_usar_t_intermedio.get() or perfil_extremo is None:
            self.v_g_advertencia_t_intermedio.set("")
            return
        try:
            t_intermedio_mm = float(self.v_g_t_intermedio_mm.get())
        except (tk.TclError, ValueError):
            self.v_g_advertencia_t_intermedio.set("")
            return
        t_extremo_mm = perfil_extremo.t * 10.0
        if t_intermedio_mm >= t_extremo_mm - 1e-6:
            self.v_g_advertencia_t_intermedio.set(
                "⚠ El espesor de los vanos intermedios ({:.2f} mm) no es menor que el de "
                "los vanos extremos ({:.2f} mm). Los intermedios suelen estar MENOS "
                "solicitados (momentos flectores menores) — revisá si corresponde un "
                "espesor más delgado.".format(t_intermedio_mm, t_extremo_mm))
        else:
            self.v_g_advertencia_t_intermedio.set("")

    # Espesores normalizados de chapa conformada en frío del catálogo
    # PENTA-KA (ver `catalogo.py`) — candidatos para la propuesta automática
    # de espesor de vanos intermedios, de más delgado a más grueso.
    _ESPESORES_CATALOGO_MM = (0.9, 1.25, 1.6, 2.0, 2.5, 3.2, 4.75)

    def _proponer_t_intermedio(self):
        """Busca, entre los espesores normalizados del catálogo MÁS
        DELGADOS que el del vano extremo, el más liviano que todavía
        verifica en los vanos intermedios (`calcular_correa_dos_secciones`)
        — mismo perfil (H, B, D, R) que el de arriba, ver docstring del
        bloque. Por la disposición de los momentos flectores de una correa
        continua, los vanos intermedios normalmente admiten un espesor
        menor; este botón evita que el usuario tenga que tantear a mano."""
        try:
            perfil_extremo = self._perfil_actual()
            caso = self._volcar_widgets_en_caso()
            geo, hipotesis, opciones, config = _entrada_comun(caso)
            if not hipotesis:
                raise ValueError(
                    "Cargá al menos una hipótesis de carga (pestaña 'Cargas') "
                    "antes de proponer un espesor.")
            if geo.n_luces <= 2:
                raise ValueError(
                    "Con 2 luces o menos no hay vanos intermedios (los dos únicos "
                    "tramos son extremos) — no hay nada que proponer acá.")
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error", str(exc))
            return

        t_extremo_mm = perfil_extremo.t * 10.0
        candidatos_mm = [t for t in self._ESPESORES_CATALOGO_MM if t < t_extremo_mm - 1e-6]

        def buscar(progreso):
            for i, t_mm in enumerate(candidatos_mm):  # de más delgado a más grueso
                progreso(i, len(candidatos_mm), f"t = {t_mm:g} mm")
                perfil_intermedio = perfil_con_espesor(perfil_extremo, t_mm / 10.0)
                try:
                    dos = calcular_correa_dos_secciones(
                        perfil_extremo, perfil_intermedio, geo, hipotesis, opciones, config)
                except (ValueError, ArithmeticError):
                    # Falla "esperada" de ese espesor candidato (dato inválido, matriz
                    # singular, división por cero). Cualquier otra excepción es un bug
                    # y se deja propagar en vez de esconderla.
                    logger.debug("Propuesta de t_intermedio: %.2f mm falló", t_mm, exc_info=True)
                    continue
                if dos.intermedio is not None and dos.intermedio.verifica_global:
                    return t_mm
            return None

        def al_fallar(exc):
            self.status.set(f"Error: {exc}")
            messagebox.showerror("Error al proponer espesor", str(exc))

        self.status.set("Buscando espesor de vanos intermedios...")
        DialogoProgreso(self, "Proponiendo espesor de vanos intermedios", buscar,
                        lambda elegido_mm: self._aplicar_t_intermedio(elegido_mm, t_extremo_mm),
                        al_fallar, al_cancelar=lambda: self.status.set("Propuesta cancelada."))

    def _aplicar_t_intermedio(self, elegido_mm: float | None, t_extremo_mm: float) -> None:
        self.status.set("Listo.")
        if elegido_mm is None:
            messagebox.showinfo(
                "Propuesta de espesor",
                "Ningún espesor de catálogo más delgado que el de los vanos extremos "
                f"({t_extremo_mm:.2f} mm) verifica en los vanos intermedios — dejá el "
                "mismo espesor que en los extremos (o revisá manualmente un valor "
                "intermedio no catalogado).")
            return

        self.v_g_usar_t_intermedio.set(True)
        self._on_usar_t_intermedio()
        self.v_g_t_intermedio_mm.set(elegido_mm)
        messagebox.showinfo(
            "Propuesta de espesor",
            f"Espesor propuesto para los vanos intermedios: {elegido_mm:.2f} mm "
            f"(vanos extremos: {t_extremo_mm:.2f} mm) — verifica todas las "
            "verificaciones normativas de esos vanos.")

    # -- Tab Cargas (Hipótesis + Opciones + combinación gobernante) -----------
    def _armar_tab_cargas(self):
        f = self.tab_cargas

        ttk.Label(f, text="Hipótesis de carga", font=("", 10, "bold")).pack(anchor="w")
        ttk.Label(f, text="Tipo: D/L/Lr/W/E/S/R/H/F/T. Valor en Ton/m² de superficie de cubierta, "
                          "medida sobre el faldón (o Ton/m si es_valor_lineal). Una carga dada en "
                          "proyección horizontal (Lr, nieve) cargada así queda del lado seguro "
                          "(1/cos θ). Signo: + hacia la cubierta, - succión/levantamiento.",
                  foreground="#666", wraplength=700, justify="left").pack(anchor="w", pady=(0, 8))

        cols = ("tipo", "nombre", "valor_ton", "es_valor_lineal")
        self.tree_hip = ttk.Treeview(f, columns=cols, show="headings", height=7)
        titulos = ["Tipo", "Nombre", "Valor [Ton]", "¿Lineal?"]
        anchos = [70, 260, 110, 80]
        for c, t, a in zip(cols, titulos, anchos):
            self.tree_hip.heading(c, text=t)
            self.tree_hip.column(c, width=a, anchor="center" if c != "nombre" else "w")
        self.tree_hip.pack(fill="both", expand=True)
        self.tree_hip.bind("<Double-1>", lambda e: self._editar_hipotesis())

        botones = ttk.Frame(f)
        botones.pack(fill="x", pady=8)
        ttk.Button(botones, text="Agregar", command=self._agregar_hipotesis).pack(side="left")
        ttk.Button(botones, text="Editar seleccionada", command=self._editar_hipotesis).pack(side="left", padx=6)
        ttk.Button(botones, text="Eliminar seleccionada", command=self._eliminar_hipotesis).pack(side="left")

        self._armar_bloque_opciones(f)
        self._armar_bloque_gobernantes(f)

    def _agregar_hipotesis(self):
        d = DialogoHipotesis(self)
        self.wait_window(d)
        if d.resultado:
            h = d.resultado
            self.tree_hip.insert("", "end", values=(h["tipo"], h["nombre"], h["valor_ton"],
                                                      "sí" if h["es_valor_lineal"] else "no"))

    def _editar_hipotesis(self):
        sel = self.tree_hip.selection()
        if not sel:
            return
        item = sel[0]
        tipo, nombre, valor, lineal = self.tree_hip.item(item, "values")
        d = DialogoHipotesis(self, inicial={
            "tipo": tipo, "nombre": nombre, "valor_ton": float(valor),
            "es_valor_lineal": str(lineal).strip().lower() in ("sí", "si", "true"),
        })
        self.wait_window(d)
        if d.resultado:
            h = d.resultado
            self.tree_hip.item(item, values=(h["tipo"], h["nombre"], h["valor_ton"],
                                              "sí" if h["es_valor_lineal"] else "no"))

    def _eliminar_hipotesis(self):
        for item in self.tree_hip.selection():
            self.tree_hip.delete(item)

    # -- Bloque Opciones de combinación (dentro de la pestaña Cargas) --------
    def _armar_bloque_opciones(self, contenedor):
        # f1, f2, industriales y sobrecarga alternada: fijos según CIRSOC 101 (ver
        # `entrada.py` "Parámetros FIJOS"). Solo el NIVEL de la carga de viento es
        # una elección: cambia el factor de W en las combinaciones últimas y en las
        # de servicio.
        f = ttk.LabelFrame(contenedor, text="Opciones de combinación (CIRSOC 101)", padding=8)
        f.pack(fill="x", pady=(14, 0))

        d = OpcionesCombinacion()
        filas = [
            ("f1 (sobrecarga L con W/E)", f"{d.f1:g}"),
            ("f2 (sobrecarga de cubierta Lr con W/E)", f"{d.f2:g}"),
            ("Combinaciones industriales", "sí" if d.incluir_industrial else "no"),
            ("Sobrecarga de uso L alternada por vanos (continuas)", "sí" if d.sobrecarga_alternada else "no"),
        ]
        for i, (etq, valor) in enumerate(filas):
            ttk.Label(f, text=etq + " (fijo):").grid(row=i, column=0, sticky="w", padx=(4, 8), pady=2)
            ttk.Label(f, text=valor, font=("", 9, "bold")).grid(row=i, column=1, sticky="w", pady=2)

        fila_w = len(filas)
        ttk.Label(f, text="Nivel de la carga de viento W cargada:").grid(
            row=fila_w, column=0, sticky="w", padx=(4, 8), pady=2)
        self.v_o_viento = tk.StringVar(value=_ETIQUETA_VIENTO[f"{d.factor_viento:g}"])
        ttk.Combobox(f, textvariable=self.v_o_viento, values=list(_ETIQUETA_VIENTO.values()),
                     state="readonly", width=52).grid(row=fila_w, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Define el factor de W en las combinaciones últimas (1,6 ó 1,5 ó 1,0) y en las de "
                          "servicio (1,0 con W de servicio; 0,6 con W último). Ingrowind entrega W a nivel "
                          "último.", foreground="#666", wraplength=620, justify="left").grid(
            row=fila_w + 1, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 2))

    def _factor_viento_actual(self) -> float:
        return float(self.v_o_viento.get().split(" ")[0].replace(",", "."))

    # -- Bloque "combinación gobernante" (se completa después de Calcular) --
    def _armar_bloque_gobernantes(self, contenedor):
        f = ttk.LabelFrame(contenedor, text="Combinación pésima (se completa al presionar Calcular)", padding=8)
        f.pack(fill="x", pady=(14, 0))

        self.v_gob_Mpos = tk.StringVar(value="—")
        self.v_gob_Mneg = tk.StringVar(value="—")
        self.v_gob_V = tk.StringVar(value="—")
        self.v_gob_flecha = tk.StringVar(value="—")
        filas = [
            ("M+ (ala superior comprimida) — plano ÚLTIMA", self.v_gob_Mpos),
            ("M− (ala inferior comprimida: succión, o apoyo interior de una continua) — plano ÚLTIMA", self.v_gob_Mneg),
            ("V (corte) — plano ÚLTIMA", self.v_gob_V),
            ("Flecha — plano SERVICIO", self.v_gob_flecha),
        ]
        for i, (etq, var) in enumerate(filas):
            ttk.Label(f, text=etq + ":").grid(row=i, column=0, sticky="w", padx=(4, 8), pady=2)
            ttk.Label(f, textvariable=var, font=("", 9, "bold")).grid(row=i, column=1, sticky="w", pady=2)

    def _mostrar_gobernantes(self, r: ReporteCorrea):
        def _fmt(valor, unidad, c):
            if c is None:
                return "— (sin combinaciones de este tipo)"
            return f'{c.nombre} → {valor:.4f} {unidad}'

        self.v_gob_Mpos.set(_fmt(r.M_pos_max, "kN·m", r.c_M_pos))
        self.v_gob_Mneg.set(_fmt(r.M_neg_min, "kN·m", r.c_M_neg))
        self.v_gob_V.set(_fmt(r.V_max_abs, "kN", r.c_V))
        self.v_gob_flecha.set(_fmt(r.flecha_max, "m", r.c_flecha))

    # -- Tab Configuración --------------------------------------------------
    def _armar_tab_configuracion(self):
        f = self.tab_cfg
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)

        def _ayuda(parent, r, texto, wrap=330):
            ttk.Label(parent, text=texto, foreground="#666", wraplength=wrap,
                      justify="left").grid(row=r, column=0, columnspan=2, sticky="w",
                                            padx=(8, 8), pady=(0, 8))

        # LTB: criterio fijo (no editable), ver `entrada.py` "Parámetros FIJOS".
        fg = ttk.LabelFrame(f, text="LTB ala SUPERIOR comprimida (M+) — fijo", padding=8)
        fg.grid(row=0, column=0, sticky="wen", pady=4)
        _ayuda(fg, 0, "Ala superior abulonada a la chapa de cubierta (art. C.3.1.4), tornillos "
                      f"cada {SEPARACION_TORNILLOS_CM:g} cm. Cb = {CB_FIJO:g}.")

        fs = ttk.LabelFrame(f, text="LTB ala INFERIOR comprimida (M−: succión, o apoyo interior de una continua)", padding=8)
        fs.grid(row=1, column=0, sticky="wen", pady=4)
        _ayuda(fs, 0, "Método general (art. C.3.1.2.1). Longitud no arriostrada Ly = Lt = "
                      f"separación entre tillas (de Perfil y geometría). Cb = {CB_FIJO:g} (criterio fijo).")
        self.v_c_Cb_calculado = tk.BooleanVar(value=False)
        ttk.Checkbutton(fs, text="Calcular Cb del diagrama de momentos (por segmento entre tillas)",
                        variable=self.v_c_Cb_calculado).grid(row=1, column=0, columnspan=2, sticky="w", padx=8)
        _ayuda(fs, 2, "Opcional, menos conservador: Cb = 12,5·Mmáx/(2,5·Mmáx+3·MA+4·MB+3·MC) en cada "
                      "segmento entre apoyos y tillas, y se verifica el segmento más exigido.")

        ff = ttk.LabelFrame(f, text="Servicio", padding=8)
        ff.grid(row=0, column=1, sticky="wen", pady=4, padx=(10, 0))
        self.v_c_tipo_flecha = tk.StringVar(value="cubierta")
        _fila(ff, 0, "Tipo de elemento (límite de flecha admisible)", _combo(self.v_c_tipo_flecha, TIPOS_ELEMENTO_FLECHA))
        _ayuda(ff, 1, "Define el límite L/xxx de flecha admisible: 'cubierta' y 'lateral' (pared) usan "
                      "L/150; 'entrepiso' usa L/300 (más exigente, es piso transitable). L = luz entre "
                      "pórticos.", wrap=330)

        fa = ttk.LabelFrame(f, text="Apoyo — aplastamiento C.3.4.1 / interacción C.3.5", padding=8)
        fa.grid(row=1, column=1, sticky="wen", pady=4, padx=(10, 0))
        self.v_c_apoyo_incluir = tk.BooleanVar(value=False)
        ttk.Checkbutton(fa, text="Incluir estas 2 verificaciones", variable=self.v_c_apoyo_incluir,
                         command=self._on_apoyo_incluir).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(fa, text="Verifica que el alma no colapse localmente bajo la reacción de apoyo. "
                           "Requiere el detalle constructivo real del apoyo (no se puede derivar de la "
                           "geometría de la correa) — si no se completa, estas 2 verificaciones se omiten.",
                  foreground="#666", wraplength=330, justify="left").grid(row=1, column=0, columnspan=2, sticky="w", padx=(8, 8), pady=(4, 4))
        self.v_c_apoyo_N = _DoubleVar(value=10.0, etiqueta="Longitud de apoyo N (cm)")
        self.v_c_apoyo_union = tk.StringVar(value="sin_unir")
        self.v_c_apoyo_caso = tk.StringVar(value="un_ala")
        self.v_c_apoyo_pos = tk.StringVar(value="interior")
        self.v_c_apoyo_theta = _DoubleVar(value=90.0, etiqueta="Ángulo θ del apoyo (°)")
        self.frame_apoyo_detalle = ttk.Frame(fa)
        self.frame_apoyo_detalle.grid(row=2, column=0, columnspan=2, sticky="we")
        _fila(self.frame_apoyo_detalle, 0, "Longitud real de apoyo, N [cm]", _entry(self.v_c_apoyo_N))
        _ayuda(self.frame_apoyo_detalle, 1, "Largo de la superficie de contacto entre la correa y el "
                                             "pórtico/tilla de apoyo, medido a lo largo de la correa.")
        _fila(self.frame_apoyo_detalle, 2, "Unión al apoyo", _combo(self.v_c_apoyo_union, ["unida", "sin_unir"]))
        _ayuda(self.frame_apoyo_detalle, 3, "'unida': el ala está atornillada al apoyo. 'sin_unir': "
                                             "apenas apoyada, sin fijación que la sujete al apoyo.")
        _fila(self.frame_apoyo_detalle, 4, "Caso de carga (Tablas C.3-3/C.3-4)", _combo(self.v_c_apoyo_caso, ["un_ala", "dos_alas"]))
        _ayuda(self.frame_apoyo_detalle, 5, "'un_ala': la distancia libre a la próxima carga/reacción de "
                                             "sentido contrario es mayor a 1,5×h (altura del alma). "
                                             "'dos_alas': esa distancia es menor o igual a 1,5×h.")
        _fila(self.frame_apoyo_detalle, 6, "Posición del apoyo en la correa", _combo(self.v_c_apoyo_pos, ["extrema", "interior"]))
        _ayuda(self.frame_apoyo_detalle, 7, "'extrema': apoyo a menos de 1,5×h del extremo de la barra "
                                             "(típicamente el primer/último apoyo). 'interior': cualquier "
                                             "otro apoyo intermedio.")
        _fila(self.frame_apoyo_detalle, 8, "Ángulo entre alma y superficie de apoyo, θ [grados]", _entry(self.v_c_apoyo_theta))
        _ayuda(self.frame_apoyo_detalle, 9, "90° = correa apoyada plana sobre la estructura (caso "
                                             "normal). Solo cambia si el alma no es perpendicular al "
                                             "apoyo.")
        self._on_apoyo_incluir()

        fe = ttk.LabelFrame(f, text="Avanzado (opcional)", padding=8)
        fe.grid(row=2, column=0, columnspan=2, sticky="we", pady=4)
        ttk.Label(fe, text="Solo para tramos SOLAPADOS (dos correas superpuestas sobre un pórtico): "
                           "permite indicar una rigidez a flexión (EI) distinta a la del tramo simple, "
                           "para el cálculo de flecha. Dejar vacío en el caso normal — con longitud de "
                           "empalme indicada, el EI del solape ya se autocalcula (perfil a doble "
                           "espesor); este campo solo hace falta para forzar otro criterio.",
                  foreground="#666", wraplength=700, justify="left").grid(row=0, column=0, columnspan=2, sticky="w", padx=(8, 8), pady=(0, 8))
        self.v_c_EI_solape = tk.StringVar(value="")
        self.v_c_EI_debil_solape = tk.StringVar(value="")
        _fila(fe, 1, "Rigidez a flexión en el solape, eje fuerte, EI [kN·m²] (vacío = usa el EI normal)", _entry(self.v_c_EI_solape))
        _fila(fe, 2, "Rigidez a flexión en el solape, eje débil, EI [kN·m²] (vacío = ídem, eje débil)", _entry(self.v_c_EI_debil_solape))

    def _on_apoyo_incluir(self):
        estado = "normal" if self.v_c_apoyo_incluir.get() else "disabled"
        for child in self.frame_apoyo_detalle.winfo_children():
            child.configure(state=estado)

    # -- Tab Resultado ------------------------------------------------------
    def _armar_tab_resultado(self):
        f = self.tab_res

        # Selector de sección (solo visible con dos secciones, ver
        # `_calcular`): permite ver por separado las verificaciones de los
        # vanos extremos y las de los vanos intermedios, cada una contra
        # SUS propias solicitaciones.
        self._reportes: dict[str, ReporteCorrea | None] = {
            "extremo": None, "intermedio": None, "con_empalme": None, "sin_empalme": None,
        }
        self.frame_seccion = ttk.Frame(f)
        self.frame_seccion.pack(fill="x", pady=(0, 6))
        ttk.Label(self.frame_seccion, text="Sección:").pack(side="left")
        self.v_r_seccion = tk.StringVar(value="Vanos extremos")
        self.combo_seccion = ttk.Combobox(self.frame_seccion, textvariable=self.v_r_seccion,
                                           state="readonly", width=20, values=["Vanos extremos"])
        self.combo_seccion.pack(side="left", padx=(6, 0))
        self.combo_seccion.bind("<<ComboboxSelected>>", lambda e: self._mostrar_reporte_seleccionado())
        self.frame_seccion.pack_forget()   # se muestra solo si hay dos secciones (ver _calcular)

        self.frame_resumen = resumen = ttk.LabelFrame(f, text="Resumen", padding=8)
        resumen.pack(fill="x")
        self.v_r_gobernante = tk.StringVar(value="—")
        self.v_r_articulo = tk.StringVar(value="—")
        self.v_r_ratio = tk.StringVar(value="—")
        self.v_r_verifica = tk.StringVar(value="—")
        for i, (etq, var) in enumerate([
            ("Verificación gobernante", self.v_r_gobernante), ("Artículo", self.v_r_articulo),
            ("Ratio máximo", self.v_r_ratio), ("Verifica", self.v_r_verifica),
        ]):
            ttk.Label(resumen, text=etq + ":").grid(row=0, column=2 * i, sticky="w", padx=(0, 4))
            ttk.Label(resumen, textvariable=var, font=("", 10, "bold")).grid(row=0, column=2 * i + 1, sticky="w", padx=(0, 16))

        self.v_r_advertencias = tk.StringVar(value="")
        self.label_advertencias = ttk.Label(
            f, textvariable=self.v_r_advertencias, foreground="#B06000",
            wraplength=760, justify="left")
        self.label_advertencias.pack(fill="x", pady=(4, 0))

        ttk.Label(f, text="Verificaciones normativas (CIRSOC 303, vinculantes)",
                  font=("", 10, "bold")).pack(anchor="w", pady=(10, 2))
        cols = ("nombre", "articulo", "plano", "demanda", "capacidad", "ratio", "verifica")
        self.tree_res = ttk.Treeview(f, columns=cols, show="headings", height=9)
        titulos = ["Nombre", "Artículo", "Plano", "Demanda", "Capacidad", "Ratio", "Verifica"]
        anchos = [230, 170, 80, 80, 80, 70, 80]
        for c, t, a in zip(cols, titulos, anchos):
            self.tree_res.heading(c, text=t)
            self.tree_res.column(c, width=a, anchor="center" if c not in ("nombre", "articulo") else "w")
        self.tree_res.tag_configure("ok", foreground="#1E7B1E")
        self.tree_res.tag_configure("no", foreground="#B00020")
        self.tree_res.pack(fill="both", expand=True)
        self.tree_res.bind("<<TreeviewSelect>>", self._mostrar_detalle)

        ttk.Label(f, text="Notas de la verificación seleccionada:").pack(anchor="w", pady=(8, 2))
        self.txt_notas = tk.Text(f, height=4, wrap="word", state="disabled")
        self.txt_notas.pack(fill="x")

        ttk.Label(f, text="Fórmula:").pack(anchor="w", pady=(8, 2))
        self.fig_formula = Figure(figsize=(7, 0.9), dpi=100)
        self.ax_formula = self.fig_formula.add_subplot(1, 1, 1)
        self.ax_formula.axis("off")
        self.canvas_formula = FigureCanvasTkAgg(self.fig_formula, master=f)
        self.canvas_formula.get_tk_widget().pack(fill="x")

        ttk.Label(f, text="Memoria de cálculo — términos intermedios:").pack(anchor="w", pady=(8, 2))
        cols_pasos = ("variable", "descripcion", "valor", "unidad", "origen")
        self.tree_pasos = ttk.Treeview(f, columns=cols_pasos, show="headings", height=6)
        titulos_pasos = ["Variable", "Descripción", "Valor", "Unidad", "Origen"]
        anchos_pasos = [70, 320, 90, 70, 260]
        for c, t, a in zip(cols_pasos, titulos_pasos, anchos_pasos):
            self.tree_pasos.heading(c, text=t)
            self.tree_pasos.column(c, width=a, anchor="center" if c in ("variable", "valor", "unidad") else "w")
        self.tree_pasos.pack(fill="x")

        self._notas_por_item: dict[str, str] = {}
        self._pasos_por_item: dict[str, list] = {}
        self._formula_por_item: dict[str, str] = {}

        # -- Análisis de cargas: desarrollo numérico completo, sin dejar
        # nada reducido al resultado final (PASO 1 = cada hipótesis de
        # carga convertida a q_fuerte/q_debil; PASO 2 = cada combinación
        # CIRSOC 101, término a término) — ver `cargas.py::pasos_hipotesis`
        # / `pasos_de_combinacion`.
        ttk.Label(f, text="Análisis de cargas — desarrollo completo (hipótesis y combinaciones)",
                  font=("", 10, "bold")).pack(anchor="w", pady=(14, 2))
        cols_carga = ("item", "tipo", "q_fuerte", "q_debil")
        self.tree_cargas = ttk.Treeview(f, columns=cols_carga, show="headings", height=10)
        titulos_carga = ["Hipótesis / Combinación", "Tipo", "q_fuerte [kN/m]", "q_débil [kN/m]"]
        anchos_carga = [340, 90, 110, 110]
        for c, t, a in zip(cols_carga, titulos_carga, anchos_carga):
            self.tree_cargas.heading(c, text=t)
            self.tree_cargas.column(c, width=a, anchor="center" if c != "item" else "w")
        self.tree_cargas.tag_configure("titulo", font=("", 9, "bold"))
        self.tree_cargas.pack(fill="both", expand=True)
        self.tree_cargas.bind("<<TreeviewSelect>>", self._mostrar_detalle_carga)

        ttk.Label(f, text="Desarrollo numérico del ítem seleccionado (nada queda sin mostrar):").pack(
            anchor="w", pady=(8, 2))
        self.tree_pasos_cargas = ttk.Treeview(f, columns=cols_pasos, show="headings", height=8)
        for c, t, a in zip(cols_pasos, titulos_pasos, anchos_pasos):
            self.tree_pasos_cargas.heading(c, text=t)
            self.tree_pasos_cargas.column(c, width=a, anchor="center" if c in ("variable", "valor", "unidad") else "w")
        self.tree_pasos_cargas.pack(fill="x")

        self._pasos_por_item_cargas: dict[str, list] = {}

    def _mostrar_detalle_carga(self, event=None):
        sel = self.tree_cargas.selection()
        key = sel[0] if sel else None
        for row in self.tree_pasos_cargas.get_children():
            self.tree_pasos_cargas.delete(row)
        pasos = self._pasos_por_item_cargas.get(key, []) if key else []
        for p in pasos:
            self.tree_pasos_cargas.insert("", "end", values=(
                p.variable, p.descripcion, f"{p.valor:.4f}", p.unidad, p.origen,
            ))

    def _poblar_analisis_cargas(self, r: ReporteCorrea):
        for item in self.tree_cargas.get_children():
            self.tree_cargas.delete(item)
        self._pasos_por_item_cargas.clear()

        self.tree_cargas.insert("", "end", tags=("titulo",),
                                 values=("— PASO 1: hipótesis de carga → q_fuerte/q_debil —", "", "", ""))
        for h in r.hipotesis:
            s = carga_correa_local(h, r.geo)
            item = self.tree_cargas.insert("", "end", values=(
                f"{h.tipo.value} — {h.nombre}", h.tipo.etiqueta,
                f"{s.q_fuerte:.4f}", f"{s.q_debil:.4f}",
            ))
            self._pasos_por_item_cargas[item] = pasos_hipotesis(h, r.geo)

        self.tree_cargas.insert("", "end", tags=("titulo",),
                                 values=("— PASO 2: combinaciones CIRSOC 101 —", "", "", ""))
        for c in r.combinaciones:
            item = self.tree_cargas.insert("", "end", values=(
                c.nombre, "Servicio" if c.es_servicio else "Última",
                f"{c.q_fuerte:.4f}", f"{c.q_debil:.4f}",
            ))
            self._pasos_por_item_cargas[item] = pasos_de_combinacion(c)

    def _mostrar_detalle(self, event=None):
        sel_res = self.tree_res.selection()
        key = ("res", sel_res[0]) if sel_res else None
        texto = self._notas_por_item.get(key, "") if key else ""
        self.txt_notas.configure(state="normal")
        self.txt_notas.delete("1.0", "end")
        self.txt_notas.insert("1.0", texto)
        self.txt_notas.configure(state="disabled")

        formula_tex = self._formula_por_item.get(key, "") if key else ""
        self.ax_formula.clear()
        self.ax_formula.axis("off")
        if formula_tex:
            self.ax_formula.text(0.5, 0.5, f"${formula_tex}$", fontsize=15, ha="center", va="center")
        self.canvas_formula.draw_idle()

        for row in self.tree_pasos.get_children():
            self.tree_pasos.delete(row)
        pasos = self._pasos_por_item.get(key, []) if key else []
        for p in pasos:
            self.tree_pasos.insert("", "end", values=(
                p.variable, p.descripcion, f"{p.valor:.4f}", p.unidad, p.origen,
            ))

    # -- Tab Diagramas (carga + M/V por combinación, se completa al Calcular) --
    def _armar_tab_diagramas(self):
        f = self.tab_diag
        self._resultados_combinaciones: list = []
        self._geo_reporte: GeometriaPortico | None = None
        self._reporte_actual: ReporteCorrea | None = None

        barra = ttk.Frame(f)
        barra.pack(fill="x", pady=(0, 8))
        ttk.Label(barra, text="Combinación:").pack(side="left")
        self.v_diag_combo = tk.StringVar()
        self.combo_diag = ttk.Combobox(barra, textvariable=self.v_diag_combo, state="readonly", width=55)
        self.combo_diag.pack(side="left", padx=(6, 0))
        self.combo_diag.bind("<<ComboboxSelected>>", lambda e: self._dibujar_diagrama_seleccionado())
        ttk.Label(barra, text="Plano:").pack(side="left", padx=(12, 0))
        self.v_diag_plano = tk.StringVar(value="fuerte")
        combo_plano = ttk.Combobox(barra, textvariable=self.v_diag_plano, state="readonly",
                                   width=8, values=["fuerte", "débil"])
        combo_plano.pack(side="left", padx=(6, 0))
        combo_plano.bind("<<ComboboxSelected>>", lambda e: self._dibujar_diagrama_seleccionado())
        ttk.Label(barra, text="  Calculá primero (pestaña Resultado) para poblar esta lista.",
                  foreground="#666").pack(side="left", padx=(10, 0))

        self.fig_diagramas = Figure(figsize=(8.6, 9.4), dpi=90)
        self.ax_diag_carga = self.fig_diagramas.add_subplot(4, 1, 1)
        self.ax_diag_M = self.fig_diagramas.add_subplot(4, 1, 2)
        self.ax_diag_V = self.fig_diagramas.add_subplot(4, 1, 3)
        self.ax_diag_flecha = self.fig_diagramas.add_subplot(4, 1, 4)
        self.fig_diagramas.tight_layout(pad=2.5)

        self.canvas_diagramas = FigureCanvasTkAgg(self.fig_diagramas, master=f)
        self.canvas_diagramas.get_tk_widget().pack(fill="both", expand=True)

    def _actualizar_lista_diagramas(self, r: ReporteCorrea):
        """Puebla el combo con TODAS las combinaciones resueltas (plano
        fuerte — el dominante; ver `EnvolventeCorrea`), etiquetadas
        ELU/Servicio + nombre, y dibuja la que gobierna el momento (o la
        primera disponible si no hay ninguna ÚLTIMA)."""
        self._resultados_combinaciones = list(r.envolvente.resultados)
        self._geo_reporte = r.geo
        self._reporte_actual = r

        etiquetas = [
            f"[{'ELU' if res.combinacion.es_ultima else 'Servicio'}] {res.combinacion.nombre}"
            for res in self._resultados_combinaciones
        ]
        self.combo_diag["values"] = etiquetas
        if not etiquetas:
            self.v_diag_combo.set("")
            return

        gobernante = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
        idx = next((i for i, res in enumerate(self._resultados_combinaciones) if res is gobernante), 0)
        self.combo_diag.current(idx)
        self._dibujar_diagrama_seleccionado()

    def _dibujar_diagrama_seleccionado(self):
        idx = self.combo_diag.current()
        if idx < 0 or not self._resultados_combinaciones or self._geo_reporte is None:
            return
        r = self._reporte_actual
        if self.v_diag_plano.get() == "débil" and r is not None:
            self._dibujar_diagrama_debil(r, idx)
            return
        res = self._resultados_combinaciones[idx]
        # El punto de "momento/corte de cálculo" solo se puede marcar sobre
        # la curva de la combinación que realmente lo generó (`c_M_pos` etc.,
        # ver `main._extremos_momento_ultima`) — en cualquier otra combinación
        # mostrada se cae al comportamiento original (marca el máximo local).
        x_pos = x_neg = x_v = None
        rangos = None
        if r is not None:
            rangos = r.rangos_x
            if res.combinacion is r.c_M_pos:
                x_pos = r.x_M_pos
            if res.combinacion is r.c_M_neg:
                x_neg = r.x_M_neg
            if res.combinacion is r.c_V:
                x_v = r.x_V
        dibujar_carga_correa(self.ax_diag_carga, self._geo_reporte, res.combinacion.q_fuerte,
                              res.resultado.reacciones, plano_label="fuerte",
                              q_por_luz=res.combinacion.q_por_luz("fuerte", self._geo_reporte.n_luces))
        dibujar_diagrama_momento(self.ax_diag_M, res.resultado.x, res.resultado.M, plano_label="fuerte",
                                  x_diseno_pos=x_pos, x_diseno_neg=x_neg, rangos_verificados=rangos)
        dibujar_diagrama_corte(self.ax_diag_V, res.resultado.x, res.resultado.V, plano_label="fuerte",
                                x_diseno=x_v, rangos_verificados=rangos)
        dibujar_diagrama_flecha(self.ax_diag_flecha, res.resultado.x, res.resultado.v_diag,
                                plano_label="fuerte",
                                flecha_admisible=r.v_flecha.capacidad if r is not None else None,
                                combinacion="servicio" if res.combinacion.es_servicio else
                                "combinación ÚLTIMA (la flecha se verifica en servicio)")
        self.fig_diagramas.tight_layout(pad=2.5)
        self.canvas_diagramas.draw_idle()

    def _dibujar_diagrama_debil(self, r: ReporteCorrea, idx: int):
        """Mismos 4 diagramas, plano DÉBIL (q_débil, Iy, tillas como apoyo —
        ver `viga_continua.construir_malla_correa`). Las listas de resultados
        de ambos planos tienen el mismo orden de combinaciones."""
        res = r.envolvente_debil.resultados[idx]
        dibujar_carga_correa(self.ax_diag_carga, r.geo, res.combinacion.q_debil,
                              res.resultado.reacciones, plano_label="débil", tillas_como_apoyo=True,
                              q_por_luz=res.combinacion.q_por_luz("debil", r.geo.n_luces))
        dibujar_diagrama_momento(self.ax_diag_M, res.resultado.x, res.resultado.M,
                                  plano_label="débil", rangos_verificados=r.rangos_x)
        dibujar_diagrama_corte(self.ax_diag_V, res.resultado.x, res.resultado.V,
                                plano_label="débil", rangos_verificados=r.rangos_x)
        dibujar_diagrama_flecha(self.ax_diag_flecha, res.resultado.x, res.resultado.v_diag,
                                plano_label="débil", flecha_admisible=r.v_flecha_debil.capacidad,
                                combinacion="servicio" if res.combinacion.es_servicio else
                                "combinación ÚLTIMA (la flecha se verifica en servicio)")
        self.fig_diagramas.tight_layout(pad=2.5)
        self.canvas_diagramas.draw_idle()

    # -- volcar resultado a la pestaña ---------------------------------------
    _ETIQUETAS_A_CLAVE = {
        "Vanos intermedios": "intermedio",
        "Tramo con empalme": "con_empalme",
        "Tramo sin empalme": "sin_empalme",
    }
    _ETIQUETA_CLAVE_A_MOSTRAR = {
        "extremo": "vanos extremos", "intermedio": "vanos intermedios",
        "con_empalme": "tramo con empalme", "sin_empalme": "tramo sin empalme",
    }

    def _mostrar_reporte_seleccionado(self):
        """Redibuja la pestaña Resultado con el `ReporteCorrea` de la
        sección elegida en `self.combo_seccion` (extremo/intermedio o
        con/sin empalme, ver `_calcular` — son dos modos de split
        mutuamente excluyentes en esta UI, nunca coexisten en
        `self._reportes` al mismo tiempo)."""
        clave = self._ETIQUETAS_A_CLAVE.get(self.v_r_seccion.get(), "extremo")
        r = self._reportes.get(clave)
        if r is not None:
            self._mostrar_reporte(r)

    def _mostrar_reporte(self, r: ReporteCorrea):
        self._mostrar_gobernantes(r)
        self._actualizar_lista_diagramas(r)
        self._poblar_analisis_cargas(r)
        self.v_r_gobernante.set(r.gobernante.nombre)
        self.v_r_articulo.set(r.gobernante.articulo)
        self.v_r_ratio.set(f"{r.ratio_max_global:.3f}")
        self.v_r_verifica.set("SÍ" if r.verifica_global else "NO")
        avisos = r.advertencias_limites
        self.v_r_advertencias.set("\n".join(f"⚠ {a}" for a in avisos) if avisos else "")

        for item in self.tree_res.get_children():
            self.tree_res.delete(item)
        self._notas_por_item.clear()
        self._pasos_por_item.clear()
        self._formula_por_item.clear()

        for v in r.verificaciones_normativas:
            tag = "ok" if v.verifica else "no"
            item = self.tree_res.insert("", "end", tags=(tag,), values=(
                v.nombre, v.articulo, v.plano, f"{v.demanda:.4f}", f"{v.capacidad:.4f}",
                f"{v.ratio:.4f}", "OK" if v.verifica else "NO VERIFICA",
            ))
            self._notas_por_item[("res", item)] = v.notas
            self._pasos_por_item[("res", item)] = v.pasos
            self._formula_por_item[("res", item)] = v.formula_tex

    # -- caso <-> widgets ---------------------------------------------------
    def _volcar_widgets_en_caso(self) -> dict:
        c = {"perfil": {}, "geometria": {}, "hipotesis": [], "opciones": {}, "configuracion": {}}
        c["perfil"] = {
            "modo": self.v_p_modo.get(), "nombre_catalogo": self.v_p_nombre_cat.get(),
            "tipo": self.v_p_tipo_man.get(), "H_mm": self.v_p_H.get(), "B_mm": self.v_p_B.get(),
            "B2_mm": self.v_p_B2.get(), "D_mm": self.v_p_D.get(), "t_mm": self.v_p_t.get(),
            "R_mm": self.v_p_R.get(),
            "acero_modo": self.v_a_modo.get(), "acero_nombre": self.v_a_nombre.get(),
            "Fy": self.v_a_Fy.get(), "Fu": self.v_a_Fu.get(),
            "armado_tipo": self.v_p_armado_tipo.get(),
            "armado_separacion_almas_mm": self.v_p_armado_sep_mm.get(),
        }
        c["geometria"] = {
            "separacion_porticos_m": self.v_g_sep_porticos.get(),
            "separacion_correas_m": self.v_g_sep_correas.get(),
            "n_tillas": self.v_g_n_tillas.get(), "condicion_apoyo": self.v_g_condicion.get(),
            "n_luces": self.v_g_n_porticos.get() - 1, "pendiente_grados": self.v_g_pendiente.get(),
            "longitud_solape_m": self.v_g_longitud_solape.get(),
            "usar_t_intermedio": bool(self.v_g_usar_t_intermedio.get()),
            "t_intermedio_mm": self.v_g_t_intermedio_mm.get(),
            "correa_lateral": bool(self.v_g_correa_lateral.get()),
        }
        for i in self.tree_hip.get_children():
            tipo, nombre, valor, lineal = self.tree_hip.item(i, "values")
            c["hipotesis"].append({
                "tipo": tipo, "nombre": nombre, "valor_ton": float(valor),
                "es_valor_lineal": str(lineal).strip().lower() in ("sí", "si", "true"),
            })
        c["opciones"] = opciones_combinacion_dict(self._factor_viento_actual())
        c["configuracion"] = {
            **configuracion_ltb_dict(),
            "tipo_elemento_flecha": self.v_c_tipo_flecha.get(),
            "ltb_Cb_calculado": bool(self.v_c_Cb_calculado.get()),
            "apoyo_incluir": bool(self.v_c_apoyo_incluir.get()), "apoyo_N_cm": self.v_c_apoyo_N.get(),
            "apoyo_union_apoyo": self.v_c_apoyo_union.get(), "apoyo_caso_carga": self.v_c_apoyo_caso.get(),
            "apoyo_posicion": self.v_c_apoyo_pos.get(), "apoyo_theta_grados": self.v_c_apoyo_theta.get(),
            "EI_solape_kNm2": self.v_c_EI_solape.get(), "EI_debil_solape_kNm2": self.v_c_EI_debil_solape.get(),
        }
        return c

    def _cargar_caso_en_widgets(self):
        c = self.caso
        p = c["perfil"]
        self.v_p_modo.set(p["modo"])
        self.v_p_nombre_cat.set(p["nombre_catalogo"])
        self.v_p_tipo_man.set(p["tipo"])
        self.v_p_H.set(p["H_mm"]); self.v_p_B.set(p["B_mm"]); self.v_p_B2.set(p["B2_mm"])
        self.v_p_D.set(p["D_mm"]); self.v_p_t.set(p["t_mm"]); self.v_p_R.set(p["R_mm"])
        self.v_a_modo.set(p["acero_modo"]); self.v_a_nombre.set(p["acero_nombre"])
        self.v_a_Fy.set(p["Fy"]); self.v_a_Fu.set(p["Fu"])
        self.v_p_armado_tipo.set(p.get("armado_tipo", "simple"))
        self.v_p_armado_sep_mm.set(p.get("armado_separacion_almas_mm", 0.0))
        self._on_armado_tipo()
        self._on_perfil_modo(); self._on_acero_modo()

        g = c["geometria"]
        self.v_g_sep_porticos.set(g["separacion_porticos_m"]); self.v_g_sep_correas.set(g["separacion_correas_m"])
        self.v_g_n_tillas.set(g["n_tillas"]); self.v_g_condicion.set(g["condicion_apoyo"])
        self.v_g_n_porticos.set(g["n_luces"] + 1); self.v_g_pendiente.set(g["pendiente_grados"])
        self.v_g_longitud_solape.set(_longitud_solape_de_geometria(g))
        self.v_g_usar_t_intermedio.set(bool(g.get("usar_t_intermedio", False)))
        self.v_g_t_intermedio_mm.set(g.get("t_intermedio_mm", 2.5))
        self.v_g_correa_lateral.set(bool(g.get("correa_lateral", False)))
        self._on_condicion_apoyo()
        self._actualizar_esquemas()

        for item in self.tree_hip.get_children():
            self.tree_hip.delete(item)
        for h in c["hipotesis"]:
            self.tree_hip.insert("", "end", values=(h["tipo"], h["nombre"], h["valor_ton"],
                                                      "sí" if h["es_valor_lineal"] else "no"))

        # Opciones de combinación y LTB: fijas, salvo el nivel de viento (se lee del caso).
        fw = (c.get("opciones") or {}).get("factor_viento", OpcionesCombinacion().factor_viento)
        self.v_o_viento.set(_ETIQUETA_VIENTO.get(f"{float(fw):g}", _ETIQUETA_VIENTO["1.6"]))
        cf = c["configuracion"]
        self.v_c_tipo_flecha.set(cf["tipo_elemento_flecha"])
        self.v_c_Cb_calculado.set(bool(cf.get("ltb_Cb_calculado", False)))
        self.v_c_apoyo_incluir.set(cf["apoyo_incluir"]); self.v_c_apoyo_N.set(cf["apoyo_N_cm"])
        self.v_c_apoyo_union.set(cf["apoyo_union_apoyo"]); self.v_c_apoyo_caso.set(cf["apoyo_caso_carga"])
        self.v_c_apoyo_pos.set(cf["apoyo_posicion"]); self.v_c_apoyo_theta.set(cf["apoyo_theta_grados"])
        self._on_apoyo_incluir()
        self.v_c_EI_solape.set(cf["EI_solape_kNm2"]); self.v_c_EI_debil_solape.set(cf["EI_debil_solape_kNm2"])

    # -- acciones -------------------------------------------------------------
    def _calcular(self):
        try:
            caso = self._volcar_widgets_en_caso()
            perfil, geo, hipotesis, opciones, config, perfil_intermedio, verificar_empalme, armado = \
                _construir_entrada(caso)
            if not hipotesis:
                raise ValueError("Cargá al menos una hipótesis de carga (pestaña 'Hipótesis de carga').")
            _validar_entrada(armado, verificar_empalme, perfil_intermedio)
            if verificar_empalme:
                emp = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
                reportes = {"con_empalme": emp.con_empalme, "sin_empalme": emp.sin_empalme}
                valores_combo = ["Tramo con empalme", "Tramo sin empalme"]
                primero = emp.con_empalme
            elif perfil_intermedio is None:
                reportes = {"extremo": calcular_correa(perfil, geo, hipotesis, opciones, config, armado=armado)}
                valores_combo = ["Vanos extremos"]
                primero = reportes["extremo"]
            else:
                dos = calcular_correa_dos_secciones(perfil, perfil_intermedio, geo, hipotesis,
                                                      opciones, config)
                reportes = {"extremo": dos.extremo}
                valores_combo = ["Vanos extremos"]
                if dos.intermedio is not None:
                    reportes["intermedio"] = dos.intermedio
                    valores_combo.append("Vanos intermedios")
                primero = dos.extremo
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al calcular", str(exc))
            self.status.set(f"Error: {exc}")
            return

        self._reportes = {"extremo": None, "intermedio": None, "con_empalme": None, "sin_empalme": None}
        self._reportes.update(reportes)
        if len(valores_combo) == 1:
            self.frame_seccion.pack_forget()
        else:
            self.frame_seccion.pack(fill="x", pady=(0, 6), before=self.frame_resumen)
        self.combo_seccion["values"] = valores_combo
        self.v_r_seccion.set(valores_combo[0])
        self._mostrar_reporte(primero)
        self.nb.select(self.tab_res.tab_exterior)

        peor = max(reportes.values(), key=lambda r: r.ratio_max_global)
        etiqueta_peor = ""
        if len(reportes) > 1:
            clave_peor = next(k for k, r in reportes.items() if r is peor)
            etiqueta_peor = f" ({self._ETIQUETA_CLAVE_A_MOSTRAR.get(clave_peor, clave_peor)})"
        self.status.set(
            f"Calculado. Gobernante: {peor.gobernante.nombre}{etiqueta_peor} "
            f"(ratio {peor.ratio_max_global:.3f}) — "
            + ("VERIFICA" if all(r.verifica_global for r in reportes.values()) else "NO VERIFICA"))


# ===========================================================================
#  Ventana de edición de UNA correa del proyecto (hospeda EditorCorreaFrame)
# ===========================================================================
class VentanaCorrea(tk.Toplevel):
    def __init__(self, master, correa: CorreaProyecto, on_guardar):
        super().__init__(master)
        self.correa = correa
        self.on_guardar = on_guardar
        self.title(f"IngroCZ — {correa.nombre} [{NOMBRES_TIPO_CORREA[correa.tipo_correa]}]")
        self.geometry("1080x760")
        self.minsize(900, 600)
        self.transient(master)

        self.editor = EditorCorreaFrame(self, correa.caso, tipo_correa=correa.tipo_correa)
        self.editor.pack(fill="both", expand=True)

        barra = ttk.Frame(self, padding=(8, 6))
        barra.pack(side="bottom", fill="x")
        ttk.Button(barra, text="Guardar y cerrar", command=self._guardar_y_cerrar).pack(side="right")
        ttk.Button(barra, text="Cerrar sin guardar", command=self.destroy).pack(side="right", padx=(0, 6))

        self.protocol("WM_DELETE_WINDOW", self._guardar_y_cerrar)

    def _guardar_y_cerrar(self):
        try:
            caso = self.editor.obtener_caso()
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al guardar", str(exc), parent=self)
            return
        self.on_guardar(caso)
        self.destroy()


# ===========================================================================
#  Diálogo modal: alta/edición de una correa (nombre + tipo) en el proyecto
# ===========================================================================
class DialogoCorrea(tk.Toplevel):
    def __init__(self, master, inicial: dict | None = None):
        super().__init__(master)
        self.title("Correa")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.resultado: dict | None = None

        inicial = inicial or {"nombre": "", "tipo_correa": "cubierta", "cantidad": 1}
        self.v_nombre = tk.StringVar(value=inicial["nombre"])
        self.v_tipo = tk.StringVar(value=inicial["tipo_correa"])
        self.v_cantidad = tk.StringVar(value=str(inicial.get("cantidad", 1)))

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        _fila(frm, 0, "Nombre", _entry(self.v_nombre))
        _fila(frm, 1, "Tipo de correa", _combo(self.v_tipo, TIPOS_CORREA))
        _fila(frm, 2, "Cantidad de líneas iguales en la obra", _entry(self.v_cantidad))

        botones = ttk.Frame(frm)
        botones.grid(row=3, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(botones, text="Aceptar", command=self._aceptar).pack(side="right")

    def _aceptar(self):
        nombre = self.v_nombre.get().strip()
        if not nombre:
            messagebox.showerror("Dato inválido", "El nombre no puede estar vacío.", parent=self)
            return
        try:
            cantidad = int(self.v_cantidad.get())
            if cantidad < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("Dato inválido", "La cantidad tiene que ser un entero ≥ 1.", parent=self)
            return
        self.resultado = {"nombre": nombre, "tipo_correa": self.v_tipo.get(), "cantidad": cantidad}
        self.destroy()


# ===========================================================================
#  VENTANA DE PROYECTO — lista de correas del proyecto; Archivo opera sobre
#  el proyecto completo (no sobre una correa suelta).
# ===========================================================================

def _bloquear_rueda_en_campos(raiz: tk.Misc) -> None:
    """La rueda del mouse no debe cambiar el valor de combos/spinboxes: se
    anula el binding de clase de Tk (el scroll de la página, enlazado a
    "all", sigue funcionando)."""
    for clase in ("TCombobox", "TSpinbox", "Spinbox"):
        raiz.bind_class(clase, "<MouseWheel>", lambda e: None)
        raiz.bind_class(clase, "<Button-4>", lambda e: None)
        raiz.bind_class(clase, "<Button-5>", lambda e: None)


class VentanaProyecto(tk.Tk):
    def __init__(self, proyecto: Proyecto, ruta_actual: str | None = None):
        super().__init__()
        _bloquear_rueda_en_campos(self)
        self.proyecto = proyecto
        self.ruta_actual = ruta_actual
        # Cambios del proyecto todavía no guardados en disco, y ventanas de
        # edición abiertas por id de correa (una sola por correa).
        self._modificado = False
        self._ventanas: dict[int, VentanaCorrea] = {}

        self.title("IngroCZ — Proyecto")
        self.geometry("720x480")
        self.minsize(560, 360)

        self._construir_menu()
        self._construir_cuerpo()
        self._refrescar_titulo()
        self._refrescar_lista()

        self.status = tk.StringVar(value="Listo.")
        ttk.Label(self, textvariable=self.status, anchor="w",
                  relief="sunken", padding=(6, 2)).pack(side="bottom", fill="x")
        self.protocol("WM_DELETE_WINDOW", self._salir)

    def _refrescar_titulo(self):
        ruta = f" — {self.ruta_actual}" if self.ruta_actual else ""
        marca = " *" if self._modificado else ""
        self.title(f"IngroCZ — Proyecto: {self.proyecto.nombre_proyecto}{ruta}{marca}")

    def _marcar_modificado(self, modificado: bool = True):
        self._modificado = modificado
        self._refrescar_titulo()

    def _volcar_editores_abiertos(self) -> bool:
        """Pasa al proyecto lo que haya en las ventanas de correa abiertas
        (igual que cerrarlas con la X, que guarda en el proyecto) y las
        cierra. False si alguna no se pudo volcar (dato inválido): queda
        abierta y la operación que la llamó se interrumpe."""
        for ventana in list(self._ventanas.values()):
            ventana._guardar_y_cerrar()
            if ventana.winfo_exists():
                return False
        return True

    def _confirmar_descartar(self) -> bool:
        """Antes de Salir/Nuevo/Abrir: vuelca las correas abiertas y, si hay
        cambios sin guardar, pregunta. True = se puede seguir."""
        if not self._volcar_editores_abiertos():
            return False
        if not self._modificado:
            return True
        resp = messagebox.askyesnocancel(
            "Cambios sin guardar",
            f"El proyecto «{self.proyecto.nombre_proyecto}» tiene cambios sin guardar.\n\n"
            "¿Guardarlos antes de continuar?", parent=self)
        if resp is None:
            return False
        if resp:
            return self._guardar_proyecto()
        return True

    def _salir(self):
        if self._confirmar_descartar():
            self.destroy()

    # -- menú -------------------------------------------------------------
    def _construir_menu(self):
        m = tk.Menu(self)
        archivo = tk.Menu(m, tearoff=0)
        archivo.add_command(label="Nuevo proyecto", command=self._nuevo_proyecto)
        archivo.add_command(label="Nuevo desde proyecto predefinido...", command=self._nuevo_desde_predefinido)
        archivo.add_command(label="Abrir proyecto...", command=self._abrir_proyecto)
        archivo.add_command(label="Guardar proyecto", command=self._guardar_proyecto)
        archivo.add_command(label="Guardar proyecto como...", command=self._guardar_proyecto_como)
        archivo.add_separator()
        archivo.add_command(label="Exportar informe (PDF)...", command=self._exportar_informe_pdf)
        archivo.add_command(label="Exportar informe (Word)...",
                            command=lambda: self._exportar_informe_pdf("docx"))
        archivo.add_separator()
        archivo.add_command(label="Salir", command=self._salir)
        m.add_cascade(label="Archivo", menu=archivo)

        herramientas = tk.Menu(m, tearoff=0)
        herramientas.add_command(label="Estudio de correas (más liviana por m²)...",
                                 command=self._abrir_estudio)
        herramientas.add_command(label="Perfiles de stock del estudio...", command=self._editar_stock)
        herramientas.add_separator()
        herramientas.add_command(label="Guardar como proyecto predefinido...",
                                 command=self._guardar_como_predefinido)
        m.add_cascade(label="Herramientas", menu=herramientas)
        self.config(menu=m)

    # -- cuerpo -------------------------------------------------------------
    def _construir_cuerpo(self):
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)

        ttk.Label(f, text="Correas del proyecto (doble clic para editar):",
                  font=("", 10, "bold")).pack(anchor="w", pady=(0, 6))

        cols = ("tipo", "nombre", "cantidad")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", height=12)
        for c, t, a in zip(cols, ["Tipo", "Nombre", "Cantidad"], [160, 300, 80]):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=a, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self._editar_correa())

        botones = ttk.Frame(f)
        botones.pack(fill="x", pady=8)
        ttk.Button(botones, text="Agregar correa", command=self._agregar_correa).pack(side="left")
        ttk.Button(botones, text="Editar", command=self._editar_correa).pack(side="left", padx=6)
        ttk.Button(botones, text="Duplicar", command=self._duplicar_correa).pack(side="left")
        ttk.Button(botones, text="Nombre / tipo / cantidad", command=self._renombrar_correa).pack(side="left", padx=6)
        ttk.Button(botones, text="Eliminar", command=self._eliminar_correa).pack(side="left")
        ttk.Button(botones, text="Resumen y cómputo...", command=self._resumen).pack(side="right")

    def _refrescar_lista(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for correa in self.proyecto.correas:
            self.tree.insert("", "end", iid=str(correa.id),
                              values=(NOMBRES_TIPO_CORREA[correa.tipo_correa], correa.nombre, correa.cantidad))

    def _correa_seleccionada(self) -> CorreaProyecto | None:
        sel = self.tree.selection()
        if not sel:
            return None
        id_ = int(sel[0])
        return next((c for c in self.proyecto.correas if c.id == id_), None)

    # -- acciones sobre correas -----------------------------------------------
    def _agregar_correa(self):
        d = DialogoCorrea(self)
        self.wait_window(d)
        if not d.resultado:
            return
        correa = CorreaProyecto(
            id=self.proyecto.siguiente_id(), tipo_correa=d.resultado["tipo_correa"],
            nombre=d.resultado["nombre"], caso=_caso_por_defecto_para_tipo(d.resultado["tipo_correa"]),
            cantidad=d.resultado["cantidad"],
        )
        self.proyecto.correas.append(correa)
        self._refrescar_lista()
        self._marcar_modificado()
        self.status.set(f"Correa agregada: {correa.nombre}")

    def _editar_correa(self):
        correa = self._correa_seleccionada()
        if correa is None:
            return
        abierta = self._ventanas.get(correa.id)
        if abierta is not None and abierta.winfo_exists():
            abierta.deiconify()
            abierta.lift()
            abierta.focus_force()
            return

        def _on_guardar(caso: dict):
            if json.dumps(caso, sort_keys=True) != json.dumps(correa.caso, sort_keys=True):
                self._marcar_modificado()
            correa.caso = caso
            self.status.set(f"Correa actualizada: {correa.nombre}")

        ventana = VentanaCorrea(self, correa, on_guardar=_on_guardar)
        self._ventanas[correa.id] = ventana

        def _al_destruir(event, id_=correa.id):
            if event.widget is ventana:
                self._ventanas.pop(id_, None)
        ventana.bind("<Destroy>", _al_destruir, add="+")

    def _duplicar_correa(self):
        correa = self._correa_seleccionada()
        if correa is None:
            return
        copia = CorreaProyecto(
            id=self.proyecto.siguiente_id(), tipo_correa=correa.tipo_correa,
            nombre=f"{correa.nombre} (copia)", caso=json.loads(json.dumps(correa.caso)),
            cantidad=correa.cantidad,
        )
        self.proyecto.correas.append(copia)
        self._refrescar_lista()
        self._marcar_modificado()
        self.status.set(f"Correa duplicada: {copia.nombre}")

    def _renombrar_correa(self):
        correa = self._correa_seleccionada()
        if correa is None:
            return
        tipo_anterior = correa.tipo_correa
        d = DialogoCorrea(self, inicial={"nombre": correa.nombre, "tipo_correa": correa.tipo_correa,
                                         "cantidad": correa.cantidad})
        self.wait_window(d)
        if not d.resultado:
            return
        correa.nombre = d.resultado["nombre"]
        correa.cantidad = d.resultado["cantidad"]
        nuevo_tipo = d.resultado["tipo_correa"]
        if nuevo_tipo != tipo_anterior and messagebox.askyesno(
            "Tipo de correa cambiado",
            f"Cambiaste el tipo de correa de «{NOMBRES_TIPO_CORREA[tipo_anterior]}» a "
            f"«{NOMBRES_TIPO_CORREA[nuevo_tipo]}».\n\n"
            "¿Actualizar también 'Correa lateral' (pestaña Geometría) y el límite de "
            "flecha admisible (pestaña Configuración) para que coincidan con el "
            "tipo nuevo?\n\n"
            "Elegí 'No' si esta correa ya tiene esos campos cargados a mano a "
            "propósito y no querés pisarlos.",
            parent=self,
        ):
            correa.caso["geometria"]["correa_lateral"] = CORREA_LATERAL_POR_TIPO.get(nuevo_tipo, False)
            correa.caso["configuracion"]["tipo_elemento_flecha"] = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(nuevo_tipo, "cubierta")
        correa.tipo_correa = nuevo_tipo
        abierta = self._ventanas.get(correa.id)
        if abierta is not None and abierta.winfo_exists():
            abierta.title(f"IngroCZ — {correa.nombre} [{NOMBRES_TIPO_CORREA[correa.tipo_correa]}]")
        self._refrescar_lista()
        self._marcar_modificado()

    def _eliminar_correa(self):
        correa = self._correa_seleccionada()
        if correa is None:
            return
        if not messagebox.askyesno("Eliminar correa", f"¿Eliminar la correa \"{correa.nombre}\"?", parent=self):
            return
        abierta = self._ventanas.pop(correa.id, None)
        if abierta is not None and abierta.winfo_exists():
            abierta.destroy()   # se elimina la correa: lo que tenga abierto se descarta
        self.proyecto.correas.remove(correa)
        self._refrescar_lista()
        self._marcar_modificado()

    # -- archivo (proyecto completo) ------------------------------------------
    def _nuevo_proyecto(self):
        if not self._confirmar_descartar():
            return
        nombre = simpledialog.askstring("Nuevo proyecto", "Nombre del proyecto:", parent=self)
        if not nombre:
            return
        self.proyecto = proyecto_nuevo(nombre)
        self.ruta_actual = None
        self._marcar_modificado(False)
        self._refrescar_lista()
        self.status.set("Proyecto nuevo.")

    def _nuevo_desde_predefinido(self):
        if not self._confirmar_descartar():
            return
        proyecto = _elegir_predefinido(self)
        if proyecto is None:
            return
        self.proyecto = proyecto
        self.ruta_actual = None
        self._marcar_modificado(True)   # todavía no tiene archivo propio
        self._refrescar_lista()
        self.status.set(f"Proyecto nuevo desde el predefinido «{proyecto.nombre_proyecto}».")

    def _resumen(self):
        from .resumen_proyecto import resumir_proyecto
        if not self._volcar_editores_abiertos():
            return
        if not self.proyecto.correas:
            messagebox.showinfo("Sin correas", "El proyecto no tiene correas.", parent=self)
            return

        def al_fallar(exc):
            messagebox.showerror("Error en el resumen", str(exc), parent=self)

        proyecto = self.proyecto
        DialogoProgreso(self, "Calculando correas del proyecto",
                        lambda progreso: resumir_proyecto(proyecto, progreso),
                        lambda filas: VentanaResumen(self, proyecto.nombre_proyecto, filas), al_fallar)

    # -- herramientas -------------------------------------------------------
    def _abrir_estudio(self):
        from .ui_estudio import DialogoEstudio
        if not self._volcar_editores_abiertos():
            return
        DialogoEstudio(self, self.proyecto)

    def _editar_stock(self):
        from .ui_estudio import DialogoStock
        DialogoStock(self)

    def _guardar_como_predefinido(self):
        from .predefinidos import existe_predefinido, guardar_como_predefinido
        if not self._volcar_editores_abiertos():
            return
        if not self.proyecto.correas:
            messagebox.showinfo("Sin correas", "El proyecto no tiene correas.", parent=self)
            return
        nombre = simpledialog.askstring(
            "Proyecto predefinido",
            "Nombre del predefinido (p.ej. «Nave – Mar del Plata, exp. C, chapa»):",
            initialvalue=self.proyecto.nombre_proyecto, parent=self)
        if not nombre:
            return
        if existe_predefinido(nombre) and not messagebox.askyesno(
                "Proyecto predefinido", f"Ya existe «{nombre}». ¿Reemplazarlo?", parent=self):
            return
        try:
            ruta = guardar_como_predefinido(self.proyecto, nombre)
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al guardar", str(exc), parent=self)
            return
        self.status.set(f"Predefinido guardado: {ruta}")

    def _abrir_proyecto(self):
        if not self._confirmar_descartar():
            return
        ruta = filedialog.askopenfilename(filetypes=[("Proyecto IngroCZ (JSON)", "*.json")])
        if not ruta:
            return
        try:
            self.proyecto = cargar_proyecto(ruta)
            self.ruta_actual = ruta
            self._marcar_modificado(False)
            self._refrescar_lista()
            self.status.set(f"Proyecto abierto: {ruta}")
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al abrir", str(exc), parent=self)

    def _guardar_proyecto(self) -> bool:
        """True si quedó guardado (lo usa `_confirmar_descartar`)."""
        if not self._volcar_editores_abiertos():
            return False
        if not self.ruta_actual:
            return self._guardar_proyecto_como()
        try:
            guardar_proyecto(self.proyecto, self.ruta_actual)
            self._marcar_modificado(False)
            self.status.set(f"Proyecto guardado: {self.ruta_actual}")
            return True
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al guardar", str(exc), parent=self)
            return False

    def _guardar_proyecto_como(self) -> bool:
        if not self._volcar_editores_abiertos():
            return False
        ruta = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("Proyecto IngroCZ (JSON)", "*.json")],
            initialfile="proyecto_correas.json",
        )
        if not ruta:
            return False
        try:
            guardar_proyecto(self.proyecto, ruta)
            self.ruta_actual = ruta
            self._marcar_modificado(False)
            self.status.set(f"Proyecto guardado: {ruta}")
            return True
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al guardar", str(exc), parent=self)
            return False

    def _exportar_informe_pdf(self, formato: str = "pdf"):
        # El informe sale de lo guardado en el proyecto: primero se vuelcan
        # las correas que estén abiertas en edición.
        if not self._volcar_editores_abiertos():
            return
        if not self.proyecto.correas:
            messagebox.showinfo("Sin correas", "El proyecto no tiene correas para exportar.", parent=self)
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=f".{formato}",
            filetypes=[("Informe Word", "*.docx")] if formato == "docx" else [("Informe PDF", "*.pdf")],
            initialfile=f"{self.proyecto.nombre_proyecto}.{formato}",
        )
        if not ruta:
            return
        from .informe_pdf import generar_informe_proyecto
        try:
            saltadas = generar_informe_proyecto(self.proyecto, ruta, formato=formato)
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al exportar", str(exc), parent=self)
            return
        if saltadas:
            messagebox.showwarning(
                "Informe generado con advertencias",
                "No se pudieron calcular (datos incompletos o inválidos) y se omitieron del informe:\n"
                + "\n".join(f"- {n}: {msg}" for n, msg in saltadas),
                parent=self,
            )
        self.status.set(f"Informe exportado: {ruta}")
        messagebox.showinfo("Informe exportado", f"Informe generado en:\n{ruta}", parent=self)


class VentanaResumen(tk.Toplevel):
    """Resumen del proyecto: una fila por correa (sección, verifica, ratio y
    gobernante, cómputo de acero por línea y total) y los totales — ver
    `resumen_proyecto.py`. Exporta a Excel."""

    def __init__(self, master, nombre_proyecto: str, filas):
        from .resumen_proyecto import COLUMNAS_RESUMEN, valores_fila, totales, formato_kg
        super().__init__(master)
        self.title(f"Resumen y cómputo — {nombre_proyecto}")
        self.geometry("1180x460")
        self.transient(master)
        self.nombre_proyecto, self.filas = nombre_proyecto, filas

        cols = [f"c{i}" for i in range(len(COLUMNAS_RESUMEN))]
        tree = ttk.Treeview(self, columns=cols, show="headings")
        for c, (titulo, ancho) in zip(cols, COLUMNAS_RESUMEN):
            tree.heading(c, text=titulo)
            tree.column(c, width=int(ancho * 7), anchor="w" if ancho >= 14 else "center")
        tree.tag_configure("ok", foreground="#1E7B1E")
        tree.tag_configure("no", foreground="#B00020")
        for f in filas:
            tag = "ok" if f.verifica else "no"
            tree.insert("", "end", tags=(tag,),
                        values=["—" if v is None else v for v in valores_fila(f)])
        barra_h = ttk.Scrollbar(self, orient="horizontal", command=tree.xview)
        tree.configure(xscrollcommand=barra_h.set)
        tree.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        barra_h.pack(fill="x", padx=10)

        t = totales(filas)
        n_no = sum(1 for f in filas if f.verifica is not True)
        pie = ttk.Frame(self, padding=10)
        pie.pack(fill="x")
        ttk.Label(pie, text=(f"Perfiles: {formato_kg(t['perfiles_kg'])} kg   ·   "
                             f"Tillas: {formato_kg(t['tillas_kg'])} kg   ·   "
                             f"TOTAL: {formato_kg(t['total_kg'])} kg"),
                  font=("", 10, "bold")).pack(side="left")
        if n_no:
            ttk.Label(pie, text=f"   ⚠ {n_no} correa(s) no verifican o no se pudieron calcular",
                      foreground="#B00020").pack(side="left")
        ttk.Button(pie, text="Cerrar", command=self.destroy).pack(side="right")
        ttk.Button(pie, text="Exportar a Excel...", command=self._exportar).pack(side="right", padx=6)

    def _exportar(self):
        from .resumen_proyecto import escribir_resumen_excel
        ruta = filedialog.asksaveasfilename(
            parent=self, defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
            initialfile=f"Cómputo de correas - {self.nombre_proyecto}.xlsx")
        if not ruta:
            return
        try:
            escribir_resumen_excel(ruta, self.nombre_proyecto, self.filas)
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al exportar", str(exc), parent=self)
            return
        messagebox.showinfo("Resumen exportado", f"Excel generado en:\n{ruta}", parent=self)


def _elegir_predefinido(master) -> Proyecto | None:
    """Pide elegir un proyecto predefinido y devuelve una COPIA (proyecto
    nuevo, sin archivo) o `None` si se canceló o no hay ninguno."""
    from .predefinidos import listar_predefinidos, cargar_predefinido
    nombres = listar_predefinidos()
    if not nombres:
        messagebox.showinfo(
            "Proyectos predefinidos",
            "Todavía no hay proyectos predefinidos. Armá un proyecto con las correas de "
            "referencia y usá Herramientas → Guardar como proyecto predefinido.", parent=master)
        return None
    dlg = tk.Toplevel(master)
    dlg.title("Nuevo desde proyecto predefinido")
    dlg.resizable(False, False)
    dlg.transient(master)
    dlg.grab_set()
    frm = ttk.Frame(dlg, padding=12)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text="Proyecto predefinido:").pack(anchor="w")
    v = tk.StringVar(value=nombres[0])
    ttk.Combobox(frm, textvariable=v, values=nombres, state="readonly", width=48).pack(pady=6)
    elegido: list[str] = []

    def aceptar():
        elegido.append(v.get())
        dlg.destroy()

    botones = ttk.Frame(frm)
    botones.pack(fill="x")
    ttk.Button(botones, text="Cancelar", command=dlg.destroy).pack(side="right")
    ttk.Button(botones, text="Aceptar", command=aceptar).pack(side="right", padx=6)
    master.wait_window(dlg)
    if not elegido:
        return None
    original = cargar_predefinido(elegido[0])
    return Proyecto.desde_dict(original.a_dict())


# ===========================================================================
#  PANTALLA INICIAL — Nuevo proyecto / Abrir proyecto...
# ===========================================================================
class PantallaInicial(tk.Tk):
    def __init__(self):
        super().__init__()
        _bloquear_rueda_en_campos(self)
        self.title("IngroCZ — Cálculo de correas C/Z (CIRSOC 303-2009)")
        self.geometry("460x300")
        self.resizable(False, False)

        f = ttk.Frame(self, padding=30)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="IngroCZ", font=("", 18, "bold")).pack(pady=(0, 4))
        ttk.Label(f, text="Cálculo de correas C/Z — CIRSOC 303-2009",
                  foreground="#666").pack(pady=(0, 24))
        ttk.Button(f, text="Nuevo proyecto", command=self._nuevo_proyecto, width=28).pack(pady=4)
        ttk.Button(f, text="Nuevo desde predefinido...", command=self._nuevo_desde_predefinido,
                   width=28).pack(pady=4)
        ttk.Button(f, text="Abrir proyecto...", command=self._abrir_proyecto, width=28).pack(pady=4)

    def _nuevo_proyecto(self):
        nombre = simpledialog.askstring("Nuevo proyecto", "Nombre del proyecto:", parent=self) \
            or "Proyecto sin nombre"
        proyecto = proyecto_nuevo(nombre)
        self.destroy()
        VentanaProyecto(proyecto).mainloop()

    def _nuevo_desde_predefinido(self):
        proyecto = _elegir_predefinido(self)
        if proyecto is None:
            return
        self.destroy()
        ventana = VentanaProyecto(proyecto)
        ventana._marcar_modificado(True)
        ventana.mainloop()

    def _abrir_proyecto(self):
        ruta = filedialog.askopenfilename(filetypes=[("Proyecto IngroCZ (JSON)", "*.json")])
        if not ruta:
            return
        try:
            proyecto = cargar_proyecto(ruta)
        except Exception as exc:
            logger.exception("Error en la interfaz")
            messagebox.showerror("Error al abrir", str(exc), parent=self)
            return
        self.destroy()
        VentanaProyecto(proyecto, ruta_actual=ruta).mainloop()


def main():
    app = PantallaInicial()
    app.mainloop()


if __name__ == "__main__":
    main()
