"""
Interfaz de escritorio (Tkinter) para el cálculo de zapatas aisladas.

Organización en pestañas:
  Cargas             — hipótesis por tipo de acción y factores (bloqueados
                       según CIRSOC; editables solo al desbloquear).
  Geometría y datos  — formularios + dibujo en planta y corte (en vivo).
  Vista 3D           — modelo interactivo (rotar/zoom) de la base.
  Cómputos           — planilla por rubro: movimiento de suelos (excavación,
                       relleno), hormigón (limpieza, base, tronco), encofrado
                       y acero, con subtotales y cuantía de acero.
  Informe            — memoria de cálculo trazable.

Convención de carga (como el software estructural externo): Ton y Ton·m,
Rz(−)=compresión. La conversión a las unidades del motor la hace el controlador.

Es una vista delgada: delega toda la lógica en `controlador`.
Ejecutar:  python run_ui.py
"""

from __future__ import annotations

import base64
import math
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from io import BytesIO
from tkinter import ttk, filedialog, messagebox

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from . import controlador as ctrl
from . import dialogos
from ..core.unidades import desde_canonico
from ..reporte.memoria import memoria_pdf, memoria_docx
from ..reporte.informe import construir_informe, segmentos, texto_de_runs
from ..reporte.dibujo3d import dibujar_zapata_3d
from ..reporte import matexpr

# Etiquetas del tipo "X_sub resto" (p. ej. "D_f (profundidad)", "b_x") se
# renderizan con el sufijo tras el "_" en subíndice.
_RE_SUB = re.compile(r"^([^_]+)_([A-Za-z0-9]+)(.*)$")

# Logo de marca para el header de la app (versión clara, sobre fondo oscuro).
# Opcional: si el archivo no existe todavía, el header se muestra solo con
# el texto "Ingroma Fundar", sin error.
_LOGO_BLANCO = os.path.join(os.path.dirname(__file__), "assets", "logo_blanco.png")
# Ícono (con fondo propio, no requiere fondo claro/oscuro específico) para el
# ícono de ventana/taskbar.
_ICONO_APP = os.path.join(os.path.dirname(__file__), "assets", "icono_blanco.png")


def aplicar_icono_ventana(ventana: tk.Misc) -> None:
    """Aplica el ícono de marca a la barra de título/taskbar de `ventana`
    (una `tk.Tk` o `tk.Toplevel`), si el archivo ya está disponible. No hace
    nada (sin error) si falta el archivo o Pillow no está instalado."""
    if not os.path.isfile(_ICONO_APP):
        return
    try:
        from PIL import Image, ImageTk
        img = ImageTk.PhotoImage(Image.open(_ICONO_APP))
        ventana.iconphoto(True, img)
        ventana._icono_img = img   # referencia viva (evita GC)
    except Exception:
        pass

# Vistas predefinidas de la pestaña 3D: (etiqueta, azim, elev), en grados,
# para `Axes3D.view_init`. "Axonométrica" es la isométrica por defecto.
_VISTAS_3D = [
    ("Axonométrica", -60, 30),
    ("Superior", -90, 89.9),   # 90 exactos degeneran la proyección ortográfica
    ("Frontal (x)", -90, 0),
    ("Lateral (y)", 0, 0),
    ("Posterior (x)", 90, 0),
]


# ---- Paleta de color -------------------------------------------------------
# Colores de marca (Ingroma): verde oliva oscuro / mostaza / verde-amarillo
# pálido, sobre base negro/blanco (ver logo). OK/MAL se mantienen en
# verde/rojo semántico (verifica / no verifica), independiente de la marca.
BG = "#eef1f5"          # fondo general
PANEL = "#ffffff"       # tarjetas
BORDE = "#d3dae3"
TEXTO = "#1f2937"
MUTED = "#6b7280"
ACENTO = "#4b5a28"      # verde oliva oscuro (marca) — primario
ACENTO_OSC = "#3a4620"  # variante más oscura (hover)
ACENTO_CLARO = "#c9ba3b"   # mostaza (marca) — acentos secundarios
ACENTO_TENUE = "#eef2c9"   # verde-amarillo pálido (marca) — fondos/hover tenues
OK = "#15803d"
MAL = "#b91c1c"
HEADER = "#1b1d14"      # barra superior (negro con matiz oliva, como el ícono)
# Dibujo
C_BASE = "#dbe6f7"
C_COL = "#a9c2ea"
C_LINEA = "#2b5aa8"
C_SUELO = "#efe6d2"
C_TERRENO = "#9a8a6a"
C_ARM = "#a3491f"      # armadura (barras de acero, capa inferior / tronco)
C_ARM_TOP = "#7a2fb0"  # armadura superior (levantamiento, B.9) — distinta de
                       # la inferior porque en planta ambas caen superpuestas
C_COTA = "#475569"     # líneas y texto de cota — más contraste que MUTED

# Tipografías y márgenes de los esquemas en planta/corte (pestaña
# "Geometría y datos"), centralizados para mantener consistencia visual.
FONT_EJE = ("Segoe UI", 9, "bold")
FONT_COTA = ("Segoe UI", 9)
FONT_ETQ_ARM = ("Segoe UI", 8)
FONT_NOTA = ("Segoe UI", 8, "italic")
MARGEN_PLANTA = 58
MARGEN_CORTE = 64
ARM_RADIO_MIN = 2.5


# (clave, etiqueta, unidad). Las etiquetas "X_sub resto" se dibujan con
# subíndice (ver _RE_SUB / _lbl_sub).
_CAMPOS_BASE = [
    ("L", "L (largo, x)", "m"), ("B", "B (ancho, y)", "m"),
    ("h", "h (canto)", "m"), ("Df", "D_f (profundidad)", "m"),
    ("recub", "recubrimiento", "m"),
]
# Selector de lado/esquina para columna excéntrica (medianera/lindero).
_ECC_LADOS = ["centrada", "+x", "-x", "+y", "-y", "+x/+y", "+x/-y", "-x/+y", "-x/-y"]
_CAMPOS_MAT = [("fc", "f'_c", "kg/cm²"), ("fy", "f_y", "kg/cm²")]
_CAMPOS_SUELO = [
    ("q_adm", "q_adm (directo)", "t/m²"), ("gamma_suelo", "γ suelo", "t/m³"),
    ("delta", "δ base-suelo", "°"),
    ("cohesion", "c (si se calcula)", "t/m²"), ("phi", "φ (si se calcula)", "°"),
]
_CAMPOS_ASENT = [
    ("Es", "Es (inmediato)", "kg/cm²"), ("nu", "ν Poisson", ""),
    ("Cc", "Cc (consolid.)", ""), ("e0", "e0", ""),
    ("H_compresible", "H estrato compr.", "m"),
]
_DIAM_BARRA = ["6", "8", "10", "12", "16", "20", "25", "30"]
_CAMPOS_GEOM = ("L", "B", "h", "Df", "bx", "by", "tronco_h")

_COLS_HIP = ("tipo", "nombre", "Rx", "Ry", "Rz", "Mx", "My", "Mz")
_TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]

# Valores CIRSOC de los coeficientes (para "Restaurar según CIRSOC").
_COEF_CIRSOC = {"f1": "0.5", "f2": "0.2", "fw": "1.6", "industrial": False}

# Descripción de cada variable, mostrada como tooltip al pasar el mouse sobre
# su etiqueta. Clave = misma clave que en _entradas / widgets de opciones.
_DESCRIPCIONES = {
    "L": "Largo de la base, en la dirección x (planta).",
    "B": "Ancho de la base, en la dirección y (planta).",
    "h": "Canto (espesor) de la base.",
    "Df": "Profundidad de fundación: desde el nivel del terreno natural "
          "hasta el plano de apoyo de la base.",
    "recub": "Recubrimiento de hormigón sobre la armadura inferior de la base.",
    "bx": "Lado de la columna en la dirección x.",
    "by": "Lado de la columna en la dirección y.",
    "ecc_lado": "Lado o esquina hacia donde se corre la columna, para bases "
                "de medianera o lindero. \"Centrada\" = columna en el centro de la base.",
    "ecc_dist": "Distancia libre entre el borde de la columna y el borde de "
                "la base, medida en el lado/esquina elegido.",
    "fc": "f'c: resistencia característica a compresión del hormigón.",
    "fy": "fy: tensión de fluencia del acero de la armadura.",
    "q_adm": "Tensión admisible del suelo, ingresada en forma directa "
             "(alternativa a calcularla a partir de cohesión c y fricción φ).",
    "gamma_suelo": "γ: peso específico (densidad) del suelo.",
    "delta": "δ: ángulo de fricción entre la base y el suelo, usado en la "
             "verificación al deslizamiento.",
    "cohesion": "c: cohesión del suelo (modelo Mohr-Coulomb). Se usa si no "
                "se ingresó q_adm en forma directa.",
    "phi": "φ: ángulo de fricción interna del suelo. Se usa si no se "
           "ingresó q_adm en forma directa.",
    "Es": "Es: módulo de elasticidad del suelo, para el asentamiento "
          "inmediato (A.5, opcional).",
    "nu": "ν: coeficiente de Poisson del suelo, para el asentamiento "
          "inmediato (A.5, opcional).",
    "Cc": "Cc: índice de compresión del suelo, para el asentamiento por "
          "consolidación (A.5, opcional).",
    "e0": "e0: relación de vacíos inicial del suelo, para el asentamiento "
          "por consolidación (A.5, opcional).",
    "H_compresible": "Espesor del estrato compresible bajo la base, para el "
                      "asentamiento por consolidación (A.5, opcional).",
    "db": "d_b: diámetro de la barra de la armadura de la base (cara inferior).",
    "incluir_sup": "Considera (tildada) o no (destildada) la armadura "
                   "superior de la base (cara superior, por flexión "
                   "invertida bajo levantamiento, B.9). Destildada: no se "
                   "adopta ni se dibuja, aunque el chequeo de levantamiento "
                   "siga informando si hiciera falta.",
    "db_top": "d_b de la armadura superior (cara superior, por flexión "
              "invertida bajo levantamiento, B.9). Vacío = usar el mismo "
              "diámetro que la armadura inferior (d_b). Solo se adopta "
              "armadura superior si alguna combinación de carga última da "
              "Nu ≤ 0 (tracción neta en el arranque de columna) y está "
              "tildada «armadura superior».",
    "d_agg": "d_agg: tamaño máximo del agregado grueso del hormigón "
             "(incide en el recubrimiento y la separación de barras).",
    "patilla_inf": "Longitud de la patilla (tramo recto del gancho a 90°) de "
                   "la armadura INFERIOR de la base (cm). Vacío = mínima "
                   "reglamentaria 12·db (art. 25.3.1). Es un dato de "
                   "detallado/despiece; no altera las verificaciones.",
    "patilla_sup": "Longitud de la patilla (tramo recto del gancho a 90°) de "
                   "la armadura SUPERIOR de la base (cm). Vacío = barra recta "
                   "sin gancho. Solo se representa si se adoptó armadura "
                   "superior (levantamiento, B.9).",
    "tipo_columna": "Ubicación de la columna en la planta de la estructura "
                    "(interior/borde/esquina), usada en el corte por punzonado.",
    "superficie_junta": "Rugosidad de la junta hormigón-hormigón entre la "
                        "columna y la base, usada en corte por fricción.",
    "f1": "f₁: factor de la sobrecarga L en las combinaciones últimas "
          "(A.4.3). 0.5 en general; 1.0 en depósitos, garajes y áreas con "
          "sobrecargas mayores a 500 kg/m².",
    "f2": "f₂: factor de la carga de nieve S en las combinaciones últimas "
          "(A.4.3). 0.2 en general; 0.7 en zonas de nieve intensa o techos "
          "que retienen agua.",
    "fw": "Factor de la carga de viento W en las combinaciones últimas "
          "(A.4.3): 1.6 (o 1.5, según criterio/edición).",
    "industrial": "Agrega la combinación industrial (A.4.3-7), para "
                  "estructuras con equipos u operaciones que generan "
                  "cargas vivas sostenidas altas.",
    "tipo": "Tipo de acción según CIRSOC 201: D=permanente, L=sobrecarga, "
            "Lr=sobrecarga de techo, W=viento, E=sismo, S=nieve, R=lluvia, "
            "H=empuje de suelo, F=fluidos, T=temperatura.",
    "nombre": "Nombre descriptivo de la hipótesis de carga.",
    "Rx": "Reacción horizontal en la dirección x (Ton).",
    "Ry": "Reacción horizontal en la dirección y (Ton).",
    "Rz": "Reacción vertical (Ton). Rz(−) = compresión, Rz(+) = tracción "
          "o levantamiento.",
    "Mx": "Momento flector alrededor del eje x (Ton·m).",
    "My": "Momento flector alrededor del eje y (Ton·m).",
    "Mz": "Momento torsor alrededor del eje z (Ton·m). No se usa en el "
          "cálculo de la base.",
    "tronco_h": "Altura del tronco que sobresale del NTN (nivel de terreno "
                "natural), hasta el arranque de la estructura. La altura "
                "TOTAL del tronco (desde el tope de la base) se calcula "
                "como h_tronco + Df − h (suma el tramo enterrado entre el "
                "tope de la base y el NTN). Opcional: si se carga, el "
                "tronco se verifica estructuralmente (Bloque C: cuantía o "
                "pedestal simple, estribos, empalme espera-tronco, "
                "flexocompresión y esbeltez) y su peso propio suma a la "
                "capacidad al levantamiento (B.9).",
    "tronco_n_esquina": "Cantidad de barras de esquina del tronco (una por "
                        "vértice): 0 (sin esquineros) o 4.",
    "tronco_n_cara_x": "Cantidad de barras intermedias (sin contar esquinas) "
                       "en CADA una de las dos caras normales al eje x del "
                       "tronco.",
    "tronco_n_cara_y": "Cantidad de barras intermedias (sin contar esquinas) "
                       "en CADA una de las dos caras normales al eje y del "
                       "tronco.",
    "tronco_de_esq": "Diámetro de las barras de esquina del tronco. Las "
                     "esquinas suelen llevar mayor diámetro por recibir la "
                     "mayor tensión en flexocompresión biaxial.",
    "tronco_de_cx": "Diámetro de las barras intermedias (sin contar esquinas) "
                    "de las caras ±x del tronco.",
    "tronco_de_cy": "Diámetro de las barras intermedias (sin contar esquinas) "
                    "de las caras ±y del tronco.",
    "tronco_de": "Diámetro de los estribos del tronco.",
    "tronco_se": "Separación entre estribos del tronco (cm). Por defecto 15 cm.",
    "tronco_recub": "Recubrimiento de hormigón del tronco (por defecto, el "
                    "mismo de la base).",
    "tronco_gancho": "Los hierros de espera (o longitudinales del tronco) se "
                      "disponen con gancho estándar a 90° en su extremo "
                      "anclado (art. 25.4.3), en vez de barra recta. Reduce "
                      "la longitud de anclaje requerida y aumenta la "
                      "capacidad al levantamiento por tracción (B.9).",
    "tronco_patilla": "Longitud de la patilla (tramo recto del gancho a 90°) "
                       "de los hierros longitudinales del tronco (cm). Vacío = "
                       "mínima reglamentaria 12·db (art. 25.3.1). Dobla hacia "
                       "el interior de la sección, apoyando sobre la armadura "
                       "inferior de la base. Solo aplica si se tildó «gancho "
                       "en espera».",
    "tronco_verificar": "Tildada (por defecto): se corren las comprobaciones "
                        "estructurales del tronco (Bloque C: recubrimiento, "
                        "cuantía/pedestal simple, cantidad de barras, "
                        "separación, estribos, empalme espera-tronco, "
                        "flexocompresión biaxial y esbeltez). Destildada: no "
                        "se verifica el tronco, pero se lo sigue considerando "
                        "para el peso propio (vuelco y levantamiento B.9), el "
                        "dibujo y el cómputo de materiales.",
}


class _Toolbar3D(NavigationToolbar2Tk):
    """Barra de herramientas de la vista 3D sin las herramientas "Pan" y
    "Zoom" (rectángulo): en un Axes3D con `set_box_aspect` esas herramientas
    de mplot3d desajustan la relación de aspecto de la caja y recortan el
    modelo al hacer zoom/paneo. La rotación (arrastre), el desplazamiento
    (botón derecho) y el zoom (rueda, `_zoom_3d`) ya cubren la interacción
    sin pasar por ellas."""

    toolitems = [
        t for t in NavigationToolbar2Tk.toolitems
        if t[0] not in ("Pan", "Zoom")
    ]


class _Tooltip:
    """Globo de ayuda que aparece al dejar el mouse sobre un widget."""

    def __init__(self, widget, texto: str) -> None:
        self.widget = widget
        self.texto = texto
        self._top = None
        widget.bind("<Enter>", self._mostrar, add="+")
        widget.bind("<Leave>", self._ocultar, add="+")

    def _mostrar(self, _ev=None) -> None:
        if self._top is not None or not self.texto:
            return
        x = self.widget.winfo_rootx() + 10
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self._top = tk.Toplevel(self.widget)
        self._top.wm_overrideredirect(True)
        try:
            self._top.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        self._top.wm_geometry(f"+{x}+{y}")
        tk.Label(self._top, text=self.texto, justify="left", wraplength=300,
                 background="#fffef0", foreground=TEXTO, relief="solid",
                 borderwidth=1, font=("Segoe UI", 9), padx=8, pady=5).pack()

    def _ocultar(self, _ev=None) -> None:
        if self._top is not None:
            self._top.destroy()
            self._top = None


class FundarApp(ttk.Frame):
    """Editor de una fundación (zapata aislada).

    Standalone (uso histórico / tests): `FundarApp()` sin `master` crea su
    propia ventana `tk.Tk()` y se comporta como antes (título, geometría,
    `mainloop()`, `withdraw()`, `destroy()` propios).

    Embebido (uso desde `fundar.ui.proyectos`): `FundarApp(master=frame)` se
    empaqueta como un `ttk.Frame` más dentro de una ventana de Proyecto, y
    se repuebla con los datos de cada fundación vía `cargar_datos()`.
    """

    def __init__(self, master: tk.Misc | None = None) -> None:
        self._root_propio: tk.Tk | None = None
        if master is None:
            master = tk.Tk()
            self._root_propio = master
        super().__init__(master)
        self._entradas: dict[str, ttk.Entry] = {}
        self._resultado = None
        self._coef_editable = False
        self._recalc_job = None          # id del after() de recálculo pendiente
        self._meta_proyecto: dict = {}   # cliente/obra/ingeniero/logo (portada PDF)
        self._nombre_fundacion: str = ""
        self._estilo()
        self._construir()
        self._precargar()
        if self._root_propio is not None:
            master.title("Ingroma Fundar — Zapata aislada (CIRSOC 201-2025)")
            master.geometry("1200x840")
            master.minsize(1040, 720)
            aplicar_icono_ventana(master)
            master.configure(bg=BG)
        self.pack(fill="both", expand=True)
        self.after(120, self._dibujar)
        self.after(160, self._recalcular_auto)   # primer cálculo con los defaults

    # ==== Ciclo de vida (equivalente al de tk.Tk en modo standalone) ====
    def mainloop(self, n: int = 0) -> None:
        if self._root_propio is None:
            raise RuntimeError(
                "FundarApp embebido no tiene mainloop propio; "
                "llamar mainloop() sobre la ventana contenedora.")
        self._root_propio.mainloop(n)

    def withdraw(self) -> None:
        if self._root_propio is not None:
            self._root_propio.withdraw()

    def destroy(self) -> None:
        raiz = self._root_propio
        super().destroy()
        if raiz is not None:
            raiz.destroy()

    # ==== Estilo ========================================================
    def _estilo(self) -> None:
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=TEXTO,
                     font=("Segoe UI", 10), bordercolor=BORDE)
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=TEXTO)
        st.configure("Muted.TLabel", background=BG, foreground=MUTED,
                     font=("Segoe UI", 9))
        st.configure("Unidad.TLabel", background=BG, foreground=MUTED,
                     font=("Segoe UI", 9))
        st.configure("TLabelframe", background=BG, bordercolor=BORDE,
                     relief="solid", borderwidth=1, padding=8)
        st.configure("TLabelframe.Label", background=BG, foreground=ACENTO,
                     font=("Segoe UI", 10, "bold"))
        # "Tarjeta" blanca (usada en Geometría y datos) para que cada grupo se
        # despegue del fondo gris en lugar de fundirse con él.
        st.configure("Card.TLabelframe", background=PANEL, bordercolor=BORDE,
                     relief="solid", borderwidth=1, padding=(12, 10))
        st.configure("Card.TLabelframe.Label", background=PANEL, foreground=ACENTO,
                     font=("Segoe UI", 10, "bold"))
        st.configure("Card.TLabel", background=PANEL, foreground=TEXTO)
        st.configure("CardUnidad.TLabel", background=PANEL, foreground=MUTED,
                     font=("Segoe UI", 9))
        st.configure("TEntry", fieldbackground=PANEL, bordercolor=BORDE,
                     padding=3)
        st.configure("TCombobox", fieldbackground=PANEL, padding=3)
        st.map("TCombobox", fieldbackground=[("disabled", "#e9edf2")],
               foreground=[("disabled", MUTED)])
        st.configure("TButton", padding=(12, 7), font=("Segoe UI", 10))
        st.configure("Accent.TButton", background=ACENTO, foreground="white",
                     font=("Segoe UI", 11, "bold"), padding=(20, 9), borderwidth=0)
        st.map("Accent.TButton",
               background=[("active", ACENTO_OSC), ("disabled", "#b7bd9a")])
        st.configure("Ghost.TButton", background=BG, foreground=ACENTO,
                     padding=(8, 4), borderwidth=1)
        st.map("Ghost.TButton", background=[("active", ACENTO_TENUE)])
        st.configure("TCheckbutton", background=BG, foreground=TEXTO)
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(6, 6, 6, 0))
        st.configure("TNotebook.Tab", padding=(20, 9), font=("Segoe UI", 10),
                     background="#dde3ea", foreground=MUTED)
        st.map("TNotebook.Tab",
               background=[("selected", BG)], foreground=[("selected", ACENTO)],
               expand=[("selected", (1, 1, 1, 0))])
        st.configure("Treeview", rowheight=26, fieldbackground=PANEL,
                     background=PANEL, bordercolor=BORDE, font=("Segoe UI", 9))
        st.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"),
                     background="#e7ecf2", foreground=TEXTO, padding=4)
        st.map("Treeview.Heading", background=[("active", "#e3e6d6")])

    # ==== Construcción ==================================================
    def _construir(self) -> None:
        self._header()
        self._barra_inferior()

        cont = ttk.Frame(self, padding=(12, 8))
        cont.pack(fill="both", expand=True)
        self._nb = ttk.Notebook(cont)
        self._nb.pack(fill="both", expand=True)
        tab_cargas = ttk.Frame(self._nb, padding=10)
        tab_datos = ttk.Frame(self._nb, padding=10)
        tab_3d = ttk.Frame(self._nb, padding=10)
        tab_computos = ttk.Frame(self._nb, padding=10)
        tab_result = ttk.Frame(self._nb, padding=10)
        self._nb.add(tab_cargas, text="Cargas")
        self._nb.add(tab_datos, text="Geometría y datos")
        self._nb.add(tab_3d, text="Vista 3D")
        self._nb.add(tab_computos, text="Cómputos")
        self._nb.add(tab_result, text="Informe")
        self._idx_tab_informe = self._nb.index(tab_result)
        self._build_cargas(tab_cargas)
        self._build_datos(tab_datos)
        self._build_3d(tab_3d)
        self._build_computos(tab_computos)
        self._build_result(tab_result)

    def _header(self) -> None:
        h = tk.Frame(self, bg=HEADER, height=58)
        h.pack(side="top", fill="x")
        h.pack_propagate(False)
        self._logo_img = self._cargar_logo_header()   # referencia viva (evita GC)
        if self._logo_img is not None:
            tk.Label(h, image=self._logo_img, bg=HEADER).pack(
                side="left", padx=(18, 8), pady=8)
        else:
            tk.Label(h, text="Ingroma Fundar", bg=HEADER, fg="white",
                     font=("Segoe UI Semibold", 16)).pack(
                side="left", padx=(18, 8), pady=8)
        tk.Label(h, text="Cálculo y dimensionamiento de fundaciones",
                 bg=HEADER, fg="#c3c7ae", font=("Segoe UI", 10)).pack(
            side="left", pady=(14, 8))
        tk.Label(h, text="CIRSOC 201-2025", bg=ACENTO, fg="white",
                 font=("Segoe UI", 9, "bold"), padx=10, pady=4).pack(
            side="right", padx=18, pady=12)

    @staticmethod
    def _cargar_logo_header():
        """Carga el logo de marca (versión clara) para el header, si el
        archivo ya fue agregado en `fundar/ui/assets/logo_blanco.png`.
        Devuelve None si no existe (o no se puede leer), en cuyo caso el
        header cae al texto "Ingroma Fundar" como hasta ahora."""
        if not os.path.isfile(_LOGO_BLANCO):
            return None
        try:
            from PIL import Image, ImageTk
            img = Image.open(_LOGO_BLANCO)
            alto = 40
            ancho = max(1, round(img.width * alto / img.height))
            img = img.resize((ancho, alto), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def _barra_inferior(self) -> None:
        barra = tk.Frame(self, bg="#e3e8ef", height=56)
        barra.pack(side="bottom", fill="x")
        barra.pack_propagate(False)
        interior = ttk.Frame(barra, padding=(16, 8))
        interior.pack(fill="both", expand=True)
        interior.configure(style="TFrame")
        # forzar fondo de la franja
        for w in (barra,):
            w.configure(bg="#e3e8ef")
        self._btn_pdf = ttk.Button(interior, text="Exportar PDF…",
                                   command=self._exportar_pdf, state="disabled")
        self._btn_pdf.pack(side="left")
        self._btn_docx = ttk.Button(interior, text="Exportar Word…",
                                    command=self._exportar_docx, state="disabled")
        self._btn_docx.pack(side="left", padx=(6, 0))
        self._estado = tk.Label(interior, text="— sin calcular —", bg=BG,
                                fg=MUTED, font=("Segoe UI", 12, "bold"))
        self._estado.pack(side="left", padx=18)
        tk.Label(interior, text="El cálculo se actualiza automáticamente",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9, "italic")).pack(
            side="right")

    def _build_datos(self, tab) -> None:
        izq = self._scrollable(tab)
        der = ttk.Frame(tab)
        der.pack(side="right", fill="both", expand=True, padx=(14, 0))

        # Dos columnas de tarjetas a la izquierda para no quedar tan alto.
        col1 = ttk.Frame(izq); col1.pack(side="left", fill="y", padx=(0, 8))
        col2 = ttk.Frame(izq); col2.pack(side="left", fill="y")
        self._grupo(col1, "Base", _CAMPOS_BASE)
        self._grupo_excentricidad(col1)
        self._grupo_tronco(col1)
        self._grupo(col1, "Materiales", _CAMPOS_MAT)
        self._grupo(col2, "Suelo", _CAMPOS_SUELO)
        self._grupo(col2, "Asentamientos (A.5, opcional)", _CAMPOS_ASENT)
        self._grupo_opciones(col2)

        lf_res = ttk.LabelFrame(der, text="Resumen de verificaciones", style="Card.TLabelframe")
        lf_res.pack(fill="x", pady=(0, 8))
        res_body = ttk.Frame(lf_res)
        res_body.pack(fill="both", expand=True)
        self._resumen_txt = tk.Text(res_body, height=7, wrap="none", font=("Segoe UI", 9),
                                    bg=PANEL, fg=TEXTO, relief="flat", borderwidth=0,
                                    padx=8, pady=4, spacing1=1, spacing3=1,
                                    state="disabled", cursor="arrow")
        res_ys = ttk.Scrollbar(res_body, orient="vertical", command=self._resumen_txt.yview)
        self._resumen_txt.configure(yscrollcommand=res_ys.set)
        res_ys.pack(side="right", fill="y")
        self._resumen_txt.pack(side="left", fill="both", expand=True)
        self._resumen_txt.tag_config("ok", foreground=OK, font=("Segoe UI", 9, "bold"))
        self._resumen_txt.tag_config("fail", foreground=MAL, font=("Segoe UI", 9, "bold"))
        self._resumen_txt.tag_config("muted", foreground=MUTED, font=("Segoe UI", 9, "italic"))
        self._resumen_placeholder()

        # --- Esquemas: un solo visor con selector de vista + zoom ----------
        # En vez de mostrar planta y los dos cortes a la vez (armaduras
        # superpuestas y todo chico), se elige UNA vista con los botones y se
        # dibuja a pantalla completa. Además se puede hacer zoom (botones,
        # rueda del mouse) y paneo (arrastrando), y "Ajustar" reencuadra al
        # tamaño automático que entra en el recuadro.
        self._vista = "planta"
        self._zoom = 1.0
        self._pan = [0.0, 0.0]

        lf_v = ttk.LabelFrame(der, text="Esquemas", style="Card.TLabelframe")
        lf_v.pack(fill="both", expand=True, pady=(0, 0))

        barra = ttk.Frame(lf_v, style="TFrame")
        barra.pack(fill="x", padx=6, pady=(6, 2))
        self._btns_vista: dict[str, ttk.Button] = {}
        for clave, texto in (("planta", "Planta"),
                             ("corte_x", "Corte X-X"),
                             ("corte_y", "Corte Y-Y")):
            b = ttk.Button(barra, text=texto, style="Ghost.TButton",
                           command=lambda k=clave: self._seleccionar_vista(k))
            b.pack(side="left", padx=(0, 4))
            self._btns_vista[clave] = b

        ttk.Button(barra, text="Ajustar", style="Ghost.TButton",
                   command=self._zoom_ajustar).pack(side="right")
        ttk.Button(barra, text="+", style="Ghost.TButton", width=3,
                   command=self._zoom_in).pack(side="right", padx=(4, 4))
        self._lbl_zoom = ttk.Label(barra, text="100%", style="Muted.TLabel", width=5,
                                   anchor="center")
        self._lbl_zoom.pack(side="right")
        ttk.Button(barra, text="−", style="Ghost.TButton", width=3,
                   command=self._zoom_out).pack(side="right", padx=(4, 4))

        self._canvas_vista = tk.Canvas(lf_v, bg=PANEL, highlightthickness=0)
        self._canvas_vista.pack(fill="both", expand=True, padx=6, pady=(2, 6))
        self._canvas_vista.bind("<Configure>", lambda e: self._dibujar_vista())
        self._canvas_vista.bind("<MouseWheel>", self._on_wheel_zoom)   # Windows/Mac
        self._canvas_vista.bind("<Button-4>", self._on_wheel_zoom)     # Linux (subir)
        self._canvas_vista.bind("<Button-5>", self._on_wheel_zoom)     # Linux (bajar)
        self._canvas_vista.bind("<ButtonPress-1>", self._on_pan_inicio)
        self._canvas_vista.bind("<B1-Motion>", self._on_pan_mover)
        self._seleccionar_vista("planta")

    def _build_cargas(self, tab) -> None:
        # --- Factores (bloqueados) ---
        lf_op = ttk.LabelFrame(tab, text="Factores de combinación (A.4.3)",
                               style="Card.TLabelframe")
        lf_op.pack(fill="x")
        fila = ttk.Frame(lf_op, style="TFrame"); fila.pack(fill="x")
        def _coef(padre, clave, etiqueta, valores, default):
            lbl = ttk.Label(padre, text=etiqueta, style="Card.TLabel")
            lbl.pack(side="left", padx=(0, 4))
            self._con_tooltip(lbl, clave)
            cb = ttk.Combobox(padre, width=5, state="disabled", values=valores)
            cb.set(default); cb.pack(side="left", padx=(0, 16))
            cb.bind("<<ComboboxSelected>>", lambda ev: self._programar_recalculo())
            return cb
        self._f1 = _coef(fila, "f1", "f₁ (sobrecarga L)", ["0.5", "1.0"], "0.5")
        self._f2 = _coef(fila, "f2", "f₂ (nieve)", ["0.2", "0.7"], "0.2")
        self._fw = _coef(fila, "fw", "factor viento", ["1.6", "1.5"], "1.6")
        self._industrial = tk.BooleanVar(value=False)
        self._industrial_chk = ttk.Checkbutton(
            fila, text="Combinación industrial (A.4.3-7)",
            variable=self._industrial, state="disabled",
            command=self._programar_recalculo)
        self._industrial_chk.pack(side="left", padx=8)
        self._con_tooltip(self._industrial_chk, "industrial")

        fila2 = ttk.Frame(lf_op); fila2.pack(fill="x", pady=(8, 0))
        self._lbl_lock = ttk.Label(
            fila2, text="Coeficientes bloqueados según CIRSOC (solo lectura)",
            style="Muted.TLabel")
        self._lbl_lock.pack(side="left")
        ttk.Button(fila2, text="Restaurar según CIRSOC", style="Ghost.TButton",
                   command=self._restaurar_cirsoc).pack(side="right")
        self._btn_editar = ttk.Button(fila2, text="Editar coeficientes",
                                      style="Ghost.TButton", command=self._toggle_coef)
        self._btn_editar.pack(side="right", padx=6)

        # --- Alta de hipótesis ---
        lf_h = ttk.LabelFrame(tab, text="Hipótesis de carga", style="Card.TLabelframe")
        lf_h.pack(fill="x", pady=10)
        ttk.Label(lf_h, style="Muted.TLabel",
                  text="Unidades: Ton y Ton·m  ·  Rz(−) = compresión, "
                       "Rz(+) = tracción / levantamiento").pack(anchor="w", pady=(0, 6))
        grid = ttk.Frame(lf_h); grid.pack(fill="x")
        for j, (clave, et) in enumerate(zip(
                _COLS_HIP, ["Tipo", "Nombre", "Rx", "Ry", "Rz", "Mx", "My", "Mz"])):
            lbl = ttk.Label(grid, text=et, style="Muted.TLabel")
            lbl.grid(row=0, column=j, padx=2, sticky="w")
            self._con_tooltip(lbl, clave)
        self._hip_inputs: dict[str, tk.Widget] = {}
        for j, c in enumerate(_COLS_HIP):
            if c == "tipo":
                w = ttk.Combobox(grid, width=6, state="readonly", values=_TIPOS_ACCION)
                w.set("D")
            else:
                w = ttk.Entry(grid, width=9)
                if c != "nombre":
                    w.insert(0, "0")
            w.grid(row=1, column=j, padx=2, pady=2)
            self._hip_inputs[c] = w
        self._hip_edit_iid: str | None = None
        self._btn_agregar_hip = ttk.Button(
            grid, text="+  Agregar", command=self._agregar_hip)
        self._btn_agregar_hip.grid(row=1, column=len(_COLS_HIP), padx=8)
        self._btn_cancelar_hip = ttk.Button(
            grid, text="Cancelar", style="Ghost.TButton",
            command=self._cancelar_edicion_hip)
        # Se muestra solo mientras se edita una hipótesis existente.

        # --- Tabla + combinaciones (izquierda) y esquema de cargas (derecha) ---
        # Con `grid` y `columnconfigure(weight=...)` en vez de `pack(side=...)`
        # para repartir el ancho 4:5 a favor del esquema: es el panel con
        # texto más chico (fuente en puntos, fija en la figura) y el que
        # peor se lee si queda angosto.
        cuerpo = ttk.Frame(tab); cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(0, weight=4)
        cuerpo.columnconfigure(1, weight=5)
        cuerpo.rowconfigure(0, weight=1)
        izq = ttk.Frame(cuerpo); izq.grid(row=0, column=0, sticky="nsew")
        lf_t = ttk.LabelFrame(izq, text="Hipótesis ingresadas", style="Card.TLabelframe")
        lf_t.pack(fill="both", expand=True, side="top")
        self._tree = ttk.Treeview(lf_t, columns=_COLS_HIP, show="headings", height=6)
        anchos = {"tipo": 55, "nombre": 170}
        for c in _COLS_HIP:
            self._tree.heading(c, text=c.capitalize())
            self._tree.column(c, width=anchos.get(c, 70), anchor="center")
        self._tree.pack(fill="both", expand=True, side="left")
        self._tree.bind("<<TreeviewSelect>>", self._seleccionar_hip)
        ttk.Button(lf_t, text="Quitar", style="Ghost.TButton",
                   command=self._quitar_hip).pack(side="left", padx=6, anchor="n")

        lf_g = ttk.LabelFrame(izq, text="Combinaciones generadas", style="Card.TLabelframe")
        lf_g.pack(fill="both", expand=True, pady=(10, 0))
        ttk.Label(lf_g, style="Muted.TLabel",
                  text="Unidades: Ton y Ton·m  ·  N(+) = compresión, "
                       "N(−) = tracción / levantamiento").pack(anchor="w", pady=(0, 6))
        cols = ("N", "Vx", "Vy", "Mx", "My")
        cuerpo_tabla = ttk.Frame(lf_g); cuerpo_tabla.pack(fill="both", expand=True)
        self._combos_tree = ttk.Treeview(cuerpo_tabla, columns=cols,
                                         show="tree headings", height=10)
        self._combos_tree.heading("#0", text="Combinación")
        self._combos_tree.column("#0", width=230, anchor="w")
        encabezados = {"N": "N [Ton]", "Vx": "Vx [Ton]", "Vy": "Vy [Ton]",
                       "Mx": "Mx [Ton·m]", "My": "My [Ton·m]"}
        for c in cols:
            self._combos_tree.heading(c, text=encabezados[c])
            self._combos_tree.column(c, width=85, anchor="e")
        cys = ttk.Scrollbar(cuerpo_tabla, orient="vertical",
                            command=self._combos_tree.yview)
        self._combos_tree.configure(yscrollcommand=cys.set)
        cys.pack(side="right", fill="y")
        self._combos_tree.pack(fill="both", expand=True)
        self._combos_tree.tag_configure("grp", font=("Segoe UI", 10, "bold"),
                                        foreground=ACENTO)
        self._combos_tree.tag_configure("normal", foreground=TEXTO)
        self._combos_tree.tag_configure("muted", foreground=MUTED)
        self._combos_tree.tag_configure("cmax", background="#e6effd",
                                        foreground="#1d4ed8")
        self._combos_tree.tag_configure("cmin", background="#fdf1e3",
                                        foreground="#b45309")
        self._combos_tree.insert(
            "", "end", text="  Se generan y actualizan en vivo con los datos.",
            tags=("muted",))

        lf_carg = ttk.LabelFrame(cuerpo, text="Esquema de cargas aplicadas",
                                 style="Card.TLabelframe")
        lf_carg.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self._cargas_frame = ttk.Frame(lf_carg)
        self._cargas_frame.pack(fill="both", expand=True)
        self._placeholder_cargas()

    def _build_result(self, tab) -> None:
        self._salida = tk.Text(tab, wrap="word", font=("Segoe UI", 10),
                               bg=PANEL, fg=TEXTO, relief="flat", borderwidth=0,
                               padx=18, pady=12, spacing1=0, spacing2=2, spacing3=0,
                               state="disabled", cursor="arrow")
        ys = ttk.Scrollbar(tab, orient="vertical", command=self._salida.yview)
        self._salida.configure(yscrollcommand=ys.set)
        self._salida.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)
        self._informe_imgs: list = []   # referencias vivas a las PhotoImage de fórmulas
        self._config_tags_informe()
        self._placeholder_informe()

    def _build_3d(self, tab) -> None:
        barra = ttk.Frame(tab)
        barra.pack(fill="x")
        ttk.Label(barra, style="Muted.TLabel",
                  text="Arrastrá con el mouse para rotar · rueda para acercar/alejar "
                       "· botón derecho para desplazar").pack(side="left")

        vistas = ttk.Frame(tab)
        vistas.pack(fill="x", pady=(4, 0))
        ttk.Label(vistas, text="Vistas:", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        for etiqueta, azim, elev in _VISTAS_3D:
            ttk.Button(vistas, text=etiqueta, style="Ghost.TButton",
                       command=lambda a=azim, e=elev: self._fijar_vista_3d(a, e)
                       ).pack(side="left", padx=2)

        self._fig3d = Figure(figsize=(6, 3.6), dpi=100, facecolor=PANEL)
        self._fig3d.subplots_adjust(left=0.02, right=0.98, top=0.92, bottom=0.02)
        self._ax3d = self._fig3d.add_subplot(111, projection="3d")
        cuerpo = ttk.Frame(tab)
        cuerpo.pack(fill="both", expand=True)
        self._canvas3d = FigureCanvasTkAgg(self._fig3d, master=cuerpo)
        self._canvas3d.get_tk_widget().configure(bg=PANEL)
        self._canvas3d.get_tk_widget().pack(fill="both", expand=True)
        self._toolbar3d = _Toolbar3D(self._canvas3d, cuerpo, pack_toolbar=False)
        self._toolbar3d.pack(side="bottom", fill="x")
        self._toolbar3d.update()
        self._estilizar_ejes_3d(self._ax3d)
        self._resetear_vista_3d()
        self._canvas3d.mpl_connect("scroll_event", self._zoom_3d)

    def _resetear_vista_3d(self) -> None:
        self._fijar_vista_3d(-60, 30)

    def _zoom_3d(self, event) -> None:
        """Zoom in/out con la rueda del mouse sobre la vista 3D, acercando
        o alejando los límites de los tres ejes hacia su centro."""
        if event.button == "up":
            factor = 0.9
        elif event.button == "down":
            factor = 1 / 0.9
        else:
            return
        ax = self._ax3d
        rangos = []
        for get_lim, set_lim in (
            (ax.get_xlim3d, ax.set_xlim3d),
            (ax.get_ylim3d, ax.set_ylim3d),
            (ax.get_zlim3d, ax.set_zlim3d),
        ):
            lo, hi = get_lim()
            centro = (lo + hi) / 2
            medio = (hi - lo) / 2 * factor
            set_lim(centro - medio, centro + medio)
            rangos.append(2 * medio)
        # Reafirmar la relación de aspecto de la caja con los nuevos rangos:
        # el zoom escala los tres ejes por igual, así que la proporción no
        # cambia, pero conviene fijarla explícitamente en cada paso para que
        # no quede desalineada con los límites recién puestos (lo que
        # recortaría el modelo al seguir haciendo zoom).
        try:
            ax.set_box_aspect(rangos)
        except AttributeError:
            pass
        self._canvas3d.draw_idle()

    def _fijar_vista_3d(self, azim: float, elev: float) -> None:
        self._ax3d.view_init(elev=elev, azim=azim)
        self._canvas3d.draw_idle()

    def _estilizar_ejes_3d(self, ax) -> None:
        """Quita el aspecto "caja gris" por defecto de mplot3d: paneles
        transparentes, sin grilla, con solo los ejes de referencia."""
        ax.set_facecolor(PANEL)
        ax.grid(False)
        for eje in (ax.xaxis, ax.yaxis, ax.zaxis):
            eje.pane.set_facecolor((1, 1, 1, 0))
            eje.pane.set_edgecolor((1, 1, 1, 0))
            eje.line.set_color(BORDE)
        ax.tick_params(colors=MUTED, labelsize=8)
        ax.xaxis.label.set_color(MUTED)
        ax.yaxis.label.set_color(MUTED)
        ax.zaxis.label.set_color(MUTED)

    def _dibujar_3d(self) -> None:
        """Modelo 3D interactivo de la base: zapata, columna/tronco y terreno
        natural, con la malla de armadura si ya hay un cálculo hecho.

        El dibujo en sí es compartido con los esquemas del PDF
        (`fundar/reporte/dibujo3d.py`): caras sombreadas por orientación en
        una sola colección (ordenamiento correcto al rotar) y proporciones
        reales del modelo.
        """
        if not hasattr(self, "_ax3d"):
            return
        ax = self._ax3d
        vista = ax.azim, ax.elev   # conservar la orientación entre redibujos
        ax.cla()
        self._estilizar_ejes_3d(ax)

        L, B = self._val("L", 2.6), self._val("B", 2.6)
        h, Df = self._val("h", 0.55), self._val("Df", 1.2)
        bx, by = self._val("bx", 0.4), self._val("by", 0.4)
        if L <= 0 or B <= 0 or h <= 0 or Df <= 0 or bx <= 0 or by <= 0:
            self._canvas3d.draw_idle()
            return

        pos_x, pos_y = self._excentricidad_actual(L, B, bx, by)
        tronco = self._resultado.entrada.get("tronco") if self._resultado else None
        # `tronco_h` en la UI es la altura SOBRE el NTN (puede ser negativa).
        # El dibujo 3D mide la altura del tronco desde el tope de la base, así
        # que sumamos el tramo enterrado (Df − h) para la vista previa en vivo
        # (cuando todavía no hay un `tronco` calculado que aporte su altura).
        tronco_h_sobre = self._val("tronco_h", -0.15)
        tronco_h_desde_base = tronco_h_sobre + max(Df - h, 0.0)
        dibujar_zapata_3d(
            ax, L, B, h, Df, bx, by, pos_x=pos_x, pos_y=pos_y,
            arm=self._armaduras(), recub=self._val("recub", 0.075), cotas=True,
            tronco_h=tronco_h_desde_base,
            tronco=tronco,
        )

        ax.set_xlabel("x [m]"); ax.set_ylabel("y [m]"); ax.set_zlabel("z [m]")
        ax.set_title(f"$L$={L:g} × $B$={B:g} × $h$={h:g} m  —  $D_f$={Df:g} m",
                     fontsize=9, color=TEXTO, pad=0)
        ax.azim, ax.elev = vista
        self._canvas3d.draw_idle()

    def _build_computos(self, tab) -> None:
        ttk.Label(tab, style="Muted.TLabel", wraplength=640, justify="left",
                  text="Cómputo de materiales y trabajos de la fundación (base y "
                       "tronco), agrupado por rubro: movimiento de suelos, "
                       "hormigón, encofrado y acero. Se completa al calcular.").pack(
            anchor="nw", pady=(0, 8))
        cuerpo = ttk.Frame(tab)
        cuerpo.pack(fill="both", expand=True)
        cols = ("detalle", "cantidad", "unidad")
        self._computos_tree = ttk.Treeview(cuerpo, columns=cols,
                                           show="tree headings", height=16)
        self._computos_tree.heading("#0", text="Ítem")
        self._computos_tree.heading("detalle", text="Detalle")
        self._computos_tree.heading("cantidad", text="Cantidad")
        self._computos_tree.heading("unidad", text="Unidad")
        self._computos_tree.column("#0", width=250, anchor="w")
        self._computos_tree.column("detalle", width=270, anchor="w")
        self._computos_tree.column("cantidad", width=100, anchor="e")
        self._computos_tree.column("unidad", width=70, anchor="center")
        ys = ttk.Scrollbar(cuerpo, orient="vertical", command=self._computos_tree.yview)
        self._computos_tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self._computos_tree.pack(fill="both", expand=True, side="left")
        self._computos_tree.tag_configure("grp", font=("Segoe UI", 10, "bold"),
                                          foreground=ACENTO)
        self._computos_tree.tag_configure("normal", foreground=TEXTO)
        self._computos_tree.tag_configure("muted", foreground=MUTED)
        self._computos_tree.tag_configure(
            "destacado", font=("Segoe UI", 9, "bold"),
            background=ACENTO_TENUE, foreground=ACENTO_OSC)
        ttk.Label(tab, style="Muted.TLabel", wraplength=640, justify="left",
                  text="Hipótesis: excavación con sobreancho de 10 cm/lado y capa "
                       "de hormigón de limpieza de 5 cm bajo la base. Longitudes de "
                       "barra aproximadas (cómputo de referencia, no despiece).").pack(
            anchor="nw", pady=(8, 0))

    def _placeholder_cargas(self) -> None:
        for w in self._cargas_frame.winfo_children():
            w.destroy()
        ttk.Label(self._cargas_frame, style="Muted.TLabel", wraplength=260,
                  justify="left",
                  text="Se completa al calcular: la combinación pésima en "
                       "compresión de servicio y de última, con N/V/M "
                       "aplicados sobre la fundación.").pack(padx=10, pady=16,
                                                             anchor="nw")

    def _dibujar_cargas(self) -> None:
        """Esquema con las cargas pésimas de servicio y de última aplicadas
        sobre la fundación (mismo dibujo que usa el PDF, ver
        `reporte/esquemas.fig_cargas`), en la pestaña "Cargas".

        Se renderiza a un `PhotoImage` cuyo DPI se recalcula con el ancho
        disponible del panel (`dpi = ancho_del_panel / ancho_en_pulgadas`),
        en vez de embeber la figura a tamaño nativo (fijo en píxeles, que
        con dos paneles compartiendo la fila queda mayormente fuera de
        vista y obliga a scrollear también en horizontal) o de dejar que
        `FigureCanvasTkAgg` estire el widget con `fill/expand` (el tamaño
        de fuente queda fijo en puntos y el achique amontona el texto).
        Al mantener fijo el tamaño en pulgadas de la figura y variar solo
        el DPI, todo el contenido —trazos y texto— escala en la misma
        proporción, así que el dibujo entra siempre a lo ancho del panel,
        legible, con scroll solo vertical si no entra a lo alto."""
        for w in self._cargas_frame.winfo_children():
            w.destroy()
        if self._resultado is None:
            self._placeholder_cargas()
            return
        from PIL import Image, ImageTk

        from ..reporte import esquemas as esq

        fig = esq.fig_cargas(self._resultado)
        fig.set_facecolor(PANEL)
        ancho_in, _alto_in = fig.get_size_inches()

        cont = ttk.Frame(self._cargas_frame)
        cont.pack(fill="both", expand=True)
        scroll = tk.Canvas(cont, bg=PANEL, highlightthickness=0)
        vsb = ttk.Scrollbar(cont, orient="vertical", command=scroll.yview)
        scroll.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        scroll.pack(side="left", fill="both", expand=True)

        estado = {"img_id": None, "foto": None, "after_id": None, "ancho": 0}

        def _render(ancho_panel: int) -> None:
            ancho_panel = max(int(ancho_panel), 260)
            if abs(ancho_panel - estado["ancho"]) < 8:
                return
            estado["ancho"] = ancho_panel
            dpi = max(60, min(200, ancho_panel / ancho_in))
            buf = BytesIO()
            fig.savefig(buf, format="png", dpi=dpi, facecolor=PANEL)
            buf.seek(0)
            img = Image.open(buf)
            estado["foto"] = ImageTk.PhotoImage(img)
            if estado["img_id"] is None:
                estado["img_id"] = scroll.create_image(
                    0, 0, anchor="nw", image=estado["foto"])
            else:
                scroll.itemconfigure(estado["img_id"], image=estado["foto"])
            scroll.configure(scrollregion=(0, 0, img.width, img.height))

        def _on_configure(ev) -> None:
            if estado["after_id"] is not None:
                scroll.after_cancel(estado["after_id"])
            estado["after_id"] = scroll.after(120, lambda: _render(ev.width))

        scroll.bind("<Configure>", _on_configure)
        scroll.update_idletasks()
        _render(scroll.winfo_width())

        def _on_wheel(ev) -> None:
            if ev.num == 4:
                scroll.yview_scroll(-1, "units")
            elif ev.num == 5:
                scroll.yview_scroll(1, "units")
            else:
                scroll.yview_scroll(int(-1 * (ev.delta / 120)), "units")

        def _bind_wheel(_ev=None) -> None:
            scroll.bind_all("<MouseWheel>", _on_wheel)
            scroll.bind_all("<Button-4>", _on_wheel)
            scroll.bind_all("<Button-5>", _on_wheel)

        def _unbind_wheel(_ev=None) -> None:
            scroll.unbind_all("<MouseWheel>")
            scroll.unbind_all("<Button-4>")
            scroll.unbind_all("<Button-5>")

        scroll.bind("<Enter>", _bind_wheel)
        scroll.bind("<Leave>", _unbind_wheel)

    def _config_tags_informe(self) -> None:
        F, M = "Segoe UI", "Consolas"
        t = self._salida
        # Tags de "run" (estilo de fragmento).
        t.tag_config("normal", font=(F, 10), foreground=TEXTO)
        t.tag_config("muted", font=(F, 9), foreground=MUTED)
        t.tag_config("dato", font=(F, 10, "bold"), foreground=TEXTO)
        t.tag_config("ok", font=(F, 10, "bold"), foreground=OK)
        t.tag_config("fail", font=(F, 10, "bold"), foreground=MAL)
        t.tag_config("checkname", font=(F, 12, "bold"), foreground=TEXTO)
        t.tag_config("ref", font=(F, 9, "italic"), foreground=MUTED)
        t.tag_config("form", font=(M, 10), foreground="#0b3d91")
        t.tag_config("devel", font=(M, 9), foreground="#374151")
        t.tag_config("paso_num", font=(M, 9, "bold"), foreground=ACENTO)
        t.tag_config("reco_h", font=(F, 10, "bold"), foreground="#b45309")
        t.tag_config("reco", font=(F, 10), foreground=TEXTO)
        t.tag_config("badge_ok", font=(F, 9, "bold"), foreground="white", background=OK)
        t.tag_config("badge_fail", font=(F, 9, "bold"), foreground="white", background=MAL)
        t.tag_config("compresion", font=(F, 10, "bold"), foreground="#1d4ed8")
        t.tag_config("traccion", font=(F, 10, "bold"), foreground="#b45309")
        t.tag_config("sub", font=(F, 7), offset=-3)
        t.tag_config("sup", font=(F, 7), offset=5)
        # Tags de "párrafo" (indentación / espaciado).
        t.tag_config("p_titulo", spacing3=6, font=(F, 15, "bold"), foreground=ACENTO)
        t.tag_config("p_subtitulo", spacing3=10)
        t.tag_config("p_estado", spacing1=2, spacing3=12)
        t.tag_config("p_seccion", spacing1=16, spacing3=6, font=(F, 13, "bold"),
                     foreground=ACENTO)
        t.tag_config("p_sub", lmargin1=16, lmargin2=16, spacing1=6, font=(F, 10, "bold"))
        t.tag_config("p_indent", lmargin1=34, lmargin2=52)
        t.tag_config("p_dato", lmargin1=34, lmargin2=52, spacing1=2)
        t.tag_config("p_check", lmargin1=14, lmargin2=14, spacing1=10)
        t.tag_config("p_reco", lmargin1=34, lmargin2=52, spacing3=4)
        t.tag_config("p_paso", lmargin1=54, lmargin2=76, spacing1=2)

    def _placeholder_informe(self) -> None:
        self._salida.configure(state="normal")
        self._salida.insert("1.0",
                            "\n   Cargá los datos y las hipótesis: el informe se calcula solo.\n"
                            "   Acá vas a ver el informe completo con cada verificación,\n"
                            "   su desarrollo, las combinaciones críticas y las "
                            "recomendaciones, actualizándose en vivo.", ("muted",))
        self._salida.configure(state="disabled")

    def _render_informe(self, inf) -> None:
        """Renderiza el informe en el tk.Text con el mismo criterio que el
        PDF (`memoria.py`): separador antes de cada verificación y las
        ecuaciones (`Run.bloque`) como imagen (mismo motor `matexpr` que usa
        el PDF), no como texto con "/" — así el tab se ve igual a la memoria.
        """
        para = {"titulo": "p_titulo", "subtitulo": "p_subtitulo", "estado": "p_estado",
                "seccion": "p_seccion", "sub": "p_sub", "indent": "p_indent",
                "dato": "p_dato", "check": "p_check", "reco": "p_reco",
                "paso": "p_paso"}
        t = self._salida
        t.configure(state="normal")
        t.delete("1.0", "end")
        self._informe_imgs.clear()
        dentro_criticas = False
        for estilo, runs in segmentos(inf):
            if estilo == "espacio":
                t.insert("end", "\n")
                continue
            if estilo == "seccion":
                texto = texto_de_runs(runs)
                if dentro_criticas and texto != "Combinaciones críticas":
                    self._insertar_imagen_cargas(t, inf.resultado)
                    dentro_criticas = False
                if texto == "Combinaciones críticas":
                    dentro_criticas = True
            if estilo == "check":
                self._separador_informe(t)
            ini = t.index("end-1c")
            if any(r.bloque for r in runs):
                self._insertar_runs_con_formulas(t, runs, para.get(estilo, "p_indent"))
            else:
                for r in runs:
                    if r.texto:
                        t.insert("end", r.texto, (r.estilo,))
            t.insert("end", "\n")
            ptag = para.get(estilo, "p_indent")
            t.tag_add(ptag, ini, "end-1c")
        if dentro_criticas:
            self._insertar_imagen_cargas(t, inf.resultado)
        t.configure(state="disabled")

    def _insertar_imagen_cargas(self, t, rz) -> None:
        """Inserta el esquema de cargas pésimas (mismo dibujo que el PDF,
        `reporte/esquemas.fig_cargas`) como imagen, después de "Combinaciones
        críticas"."""
        from ..reporte import esquemas as esq

        fig = esq.fig_cargas(rz)
        buf = BytesIO()
        fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
        foto = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
        self._informe_imgs.append(foto)
        t.insert("end", "\n")
        t.image_create("end", image=foto)
        t.insert("end", "\n\n")

    def _separador_informe(self, t) -> None:
        """Línea horizontal fina antes de cada verificación (equivalente al
        `HRFlowable` que antecede cada "check" en el PDF)."""
        t.insert("end", "\n")
        sep = ttk.Separator(t, orient="horizontal")
        t.window_create("end", window=sep, stretch=True)
        t.insert("end", "\n")

    def _insertar_runs_con_formulas(self, t, runs: list, ptag: str) -> None:
        """Inserta una línea con uno o más `Run.bloque` (ecuación): el texto
        narrativo como texto normal, y cada fórmula como imagen (renderizada
        con el mismo `matexpr` que usa el PDF), indentada en su propio
        renglón — igual criterio que `memoria._flowables_formula`.

        `formula_png` devuelve el tamaño ya normalizado a 72 dpi (1 pt = 1
        unidad, el mismo criterio que usa reportlab). El PNG en sí se
        rasteriza a `matexpr.DPI` (200) para que se vea nítido, así que hay
        que reescalarlo a píxeles de pantalla (~96 dpi) antes de insertarlo
        como `tk.PhotoImage` — si no, queda ~2x más grande de lo que
        corresponde en puntos frente al texto que lo rodea."""
        from PIL import Image, ImageTk

        for r in runs:
            if r.bloque and r.tex:
                if not t.index("end-1c").endswith(".0"):
                    t.insert("end", "\n")
                for linea in r.tex:
                    png, (ancho_pt, alto_pt) = matexpr.formula_png(linea, fontsize=8.0)
                    img = Image.open(BytesIO(png))
                    ancho_px = max(1, round(ancho_pt * 96 / 72))
                    alto_px = max(1, round(alto_pt * 96 / 72))
                    img = img.resize((ancho_px, alto_px), Image.LANCZOS)
                    foto = ImageTk.PhotoImage(img)
                    self._informe_imgs.append(foto)
                    t.insert("end", "    ")
                    t.image_create("end", image=foto)
                    t.insert("end", "\n")
            elif r.texto:
                t.insert("end", r.texto, (r.estilo,))

    def _etiqueta(self, padre, texto, font=("Segoe UI", 10), bg=BG):
        """Label con subíndice si `texto` tiene la forma 'X_sub resto'
        (p. ej. 'D_f (profundidad)' -> D con "f" en subíndice)."""
        m = _RE_SUB.match(texto)
        if not m:
            style = "Card.TLabel" if bg == PANEL else "TLabel"
            return ttk.Label(padre, text=texto, font=font, style=style)
        base, sub, resto = m.groups()
        fam, size = font[0], font[1]
        peso = font[2] if len(font) > 2 else "normal"
        tam_sub = max(6, size - 3)
        f = tk.Frame(padre, bg=bg)
        tk.Label(f, text=base, bg=bg, fg=TEXTO, font=(fam, size, peso)).pack(side="left")
        tk.Label(f, text=sub, bg=bg, fg=TEXTO, font=(fam, tam_sub, peso)).pack(
            side="left", anchor="s", pady=(0, 1))
        if resto:
            tk.Label(f, text=resto, bg=bg, fg=TEXTO, font=(fam, size, peso)).pack(side="left")
        return f

    def _con_tooltip(self, widget, clave: str):
        """Adjunta el tooltip de `clave` (ver `_DESCRIPCIONES`) a `widget`,
        si existe una descripción para esa clave. Devuelve `widget`."""
        texto = _DESCRIPCIONES.get(clave)
        if texto:
            _Tooltip(widget, texto)
        return widget

    def _texto_sub_canvas(self, c, x, y, texto, font=("Segoe UI", 8), fill=None, angle=0):
        """Dibuja texto en un Canvas con subíndice para 'X_sub resto'
        (p. ej. 'D_f = 1.2 m'), respetando el mismo `angle` de rotación."""
        fill = fill or TEXTO
        m = _RE_SUB.match(texto)
        if not m:
            c.create_text(x, y, text=texto, font=font, fill=fill, angle=angle)
            return
        base, sub, resto = m.groups()
        fam, size = font[0], font[1]
        peso = font[2] if len(font) > 2 else "normal"
        tam_sub = max(6, size - 2)
        f_norm = tkfont.Font(family=fam, size=size, weight=peso)
        f_sub = tkfont.Font(family=fam, size=tam_sub, weight=peso)
        w_base, w_sub = f_norm.measure(base), f_sub.measure(sub)
        w_resto = f_norm.measure(resto) if resto else 0
        total = w_base + w_sub + w_resto
        rad = math.radians(angle)
        rx, ry = math.cos(rad), -math.sin(rad)      # dirección de lectura
        dx, dy = math.sin(rad), math.cos(rad)        # dirección "hacia abajo" (subíndice)
        px, py = x - rx * total / 2, y - ry * total / 2
        c.create_text(px + rx * w_base / 2, py + ry * w_base / 2,
                      text=base, font=font, fill=fill, angle=angle)
        px, py = px + rx * w_base, py + ry * w_base
        baja = size * 0.32
        c.create_text(px + rx * w_sub / 2 + dx * baja, py + ry * w_sub / 2 + dy * baja,
                      text=sub, font=(fam, tam_sub, peso), fill=fill, angle=angle)
        px, py = px + rx * w_sub, py + ry * w_sub
        if resto:
            c.create_text(px + rx * w_resto / 2, py + ry * w_resto / 2,
                          text=resto, font=font, fill=fill, angle=angle)

    def _scrollable(self, padre) -> ttk.Frame:
        """Envuelve el contenido en un Canvas + Scrollbar vertical (patrón
        estándar de Tkinter) y devuelve el frame interno donde empacar los
        hijos. Se usa para columnas de tarjetas que pueden exceder el alto
        de la ventana (p. ej. "Geometría y datos"), ya que `ttk.Frame` solo
        no permite scrollear su contenido."""
        cont = ttk.Frame(padre)
        cont.pack(side="left", fill="y")
        canvas = tk.Canvas(cont, bg=BG, highlightthickness=0)
        vsb = ttk.Scrollbar(cont, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        interior = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=interior, anchor="nw")

        def _on_interior_configure(_ev=None) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"),
                             width=interior.winfo_reqwidth())
        interior.bind("<Configure>", _on_interior_configure)

        def _on_wheel(ev) -> None:
            if ev.num == 4:
                canvas.yview_scroll(-1, "units")
            elif ev.num == 5:
                canvas.yview_scroll(1, "units")
            else:
                canvas.yview_scroll(int(-1 * (ev.delta / 120)), "units")

        def _bind_wheel(_ev=None) -> None:
            canvas.bind_all("<MouseWheel>", _on_wheel)
            canvas.bind_all("<Button-4>", _on_wheel)
            canvas.bind_all("<Button-5>", _on_wheel)

        def _unbind_wheel(_ev=None) -> None:
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        canvas.bind("<Enter>", _bind_wheel)
        canvas.bind("<Leave>", _unbind_wheel)
        return interior

    def _grupo(self, padre, titulo, campos) -> None:
        lf = ttk.LabelFrame(padre, text=titulo, style="Card.TLabelframe")
        lf.pack(fill="x", pady=6)
        for i, (clave, etiqueta, unidad) in enumerate(campos):
            lbl = self._etiqueta(lf, etiqueta, bg=PANEL)
            lbl.grid(row=i, column=0, sticky="w", pady=3)
            self._con_tooltip(lbl, clave)
            e = ttk.Entry(lf, width=9)
            e.grid(row=i, column=1, padx=6, pady=3)
            ttk.Label(lf, text=unidad, style="CardUnidad.TLabel").grid(
                row=i, column=2, sticky="w")
            self._entradas[clave] = e
            if clave in _CAMPOS_GEOM:
                e.bind("<KeyRelease>", lambda ev: (self._dibujar(),
                                                   self._programar_recalculo()))
            else:
                e.bind("<KeyRelease>", lambda ev: self._programar_recalculo())

    def _grupo_excentricidad(self, padre) -> None:
        """Excentricidad de columna (base de medianera/lindero): la columna
        se corre hacia el lado o la esquina indicados, a una distancia libre
        del borde de la base."""
        lf = ttk.LabelFrame(padre, text="Excentricidad (medianera)", style="Card.TLabelframe")
        lf.pack(fill="x", pady=6)
        lbl_lado = ttk.Label(lf, text="Lado/esquina", style="Card.TLabel")
        lbl_lado.grid(row=0, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_lado, "ecc_lado")
        self._ecc_lado = ttk.Combobox(lf, width=9, state="readonly", values=_ECC_LADOS)
        self._ecc_lado.grid(row=0, column=1, padx=6)
        self._ecc_lado.set("centrada")
        self._ecc_lado.bind("<<ComboboxSelected>>", self._on_ecc_lado_cambiado)
        lbl_dist = self._etiqueta(lf, "dist. al borde", bg=PANEL)
        lbl_dist.grid(row=1, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_dist, "ecc_dist")
        self._ecc_dist = ttk.Entry(lf, width=9, state="disabled")
        self._ecc_dist.grid(row=1, column=1, padx=6, pady=3)
        ttk.Label(lf, text="m", style="CardUnidad.TLabel").grid(row=1, column=2, sticky="w")
        self._ecc_dist.bind(
            "<KeyRelease>", lambda ev: (self._dibujar(), self._programar_recalculo()))

    def _on_ecc_lado_cambiado(self, ev=None) -> None:
        centrada = self._ecc_lado.get() == "centrada"
        self._ecc_dist.configure(state="disabled" if centrada else "normal")
        self._dibujar()
        self._programar_recalculo()

    def _grupo_tronco(self, padre) -> None:
        """Igual que `_grupo` para h/n barras/separación, pero con los
        diámetros de armadura (esquina, cara X, cara Y, estribos) como
        desplegables de diámetros de barra estándar, en vez de Entry libre."""
        lf = ttk.LabelFrame(padre, text="Tronco (armadura)",
                            style="Card.TLabelframe")
        lf.pack(fill="x", pady=6)

        def _fila_entry(row, clave, etiqueta, unidad):
            lbl = self._etiqueta(lf, etiqueta, bg=PANEL)
            lbl.grid(row=row, column=0, sticky="w", pady=3)
            self._con_tooltip(lbl, clave)
            e = ttk.Entry(lf, width=9)
            e.grid(row=row, column=1, padx=6, pady=3)
            ttk.Label(lf, text=unidad, style="CardUnidad.TLabel").grid(
                row=row, column=2, sticky="w")
            self._entradas[clave] = e
            if clave in _CAMPOS_GEOM:
                e.bind("<KeyRelease>", lambda ev: (self._dibujar(),
                                                   self._programar_recalculo()))
            else:
                e.bind("<KeyRelease>", lambda ev: self._programar_recalculo())

        def _fila_combo(row, clave, etiqueta, unidad, default, valores=_DIAM_BARRA):
            lbl = self._etiqueta(lf, etiqueta, bg=PANEL)
            lbl.grid(row=row, column=0, sticky="w", pady=3)
            self._con_tooltip(lbl, clave)
            cb = ttk.Combobox(lf, width=7, state="readonly", values=valores)
            cb.grid(row=row, column=1, padx=6, pady=3)
            cb.set(default)
            ttk.Label(lf, text=unidad, style="CardUnidad.TLabel").grid(
                row=row, column=2, sticky="w")
            self._entradas[clave] = cb
            cb.bind("<<ComboboxSelected>>", lambda ev: self._programar_recalculo())

        _fila_entry(0, "bx", "b_x", "m")
        _fila_entry(1, "by", "b_y", "m")
        _fila_entry(2, "tronco_h", "h tronco (sobre NTN)", "m")
        _fila_entry(3, "tronco_n_esquina", "n barras esquina", "")
        _fila_entry(4, "tronco_n_cara_x", "n barras cara X (c/u)", "")
        _fila_entry(5, "tronco_n_cara_y", "n barras cara Y (c/u)", "")
        # Diámetro por grupo (esquina/cara X/cara Y): cada grupo se elige por
        # separado, sin un "d_b long." general redundante con estas tres filas.
        _fila_combo(6, "tronco_de_esq", "d_b esquina", "mm", "12")
        _fila_combo(7, "tronco_de_cx", "d_b cara X", "mm", "12")
        _fila_combo(8, "tronco_de_cy", "d_b cara Y", "mm", "12")
        _fila_combo(9, "tronco_de", "d_b estribos", "mm", "6")
        _fila_entry(10, "tronco_se", "sep. estribos", "cm")
        _fila_entry(11, "tronco_recub", "recubrimiento", "m")

        lbl_g = self._etiqueta(lf, "gancho en espera", bg=PANEL)
        lbl_g.grid(row=12, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_g, "tronco_gancho")
        self._tronco_gancho = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            lf, variable=self._tronco_gancho,
            command=self._programar_recalculo,
        ).grid(row=12, column=1, sticky="w", padx=6, pady=3)

        # Patilla del gancho de los hierros longitudinales del tronco (cm,
        # vacío = 12·db). La dirección de doblado no se elige: la patilla
        # apoya sobre la armadura inferior de la base (interior o exterior
        # según convenga), igual que en obra.
        _fila_entry(13, "tronco_patilla", "long. patilla", "cm")

        # Elección del usuario: correr o no las comprobaciones del tronco
        # (Bloque C). Destildada, el tronco se sigue cargando (peso propio,
        # dibujo y cómputo) pero no se verifica estructuralmente.
        lbl_v = self._etiqueta(lf, "verificar tronco (Bloque C)", bg=PANEL)
        lbl_v.grid(row=14, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_v, "tronco_verificar")
        self._tronco_verificar = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            lf, variable=self._tronco_verificar,
            command=self._programar_recalculo,
        ).grid(row=14, column=1, sticky="w", padx=6, pady=3)

    def _grupo_opciones(self, padre) -> None:
        lf = ttk.LabelFrame(padre, text="Opciones de armado", style="Card.TLabelframe")
        lf.pack(fill="x", pady=6)
        lbl_db = self._etiqueta(lf, "d_b (barra)", bg=PANEL)
        lbl_db.grid(row=0, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_db, "db")
        self._db = ttk.Combobox(lf, width=7, state="readonly",
                                values=["6", "8", "10", "12", "16", "20", "25", "30"])
        self._db.grid(row=0, column=1, padx=6); self._db.set("16")
        ttk.Label(lf, text="mm", style="CardUnidad.TLabel").grid(row=0, column=2, sticky="w")
        self._db.bind("<<ComboboxSelected>>", lambda ev: self._programar_recalculo())
        lbl_incluir_sup = self._etiqueta(lf, "armadura superior", bg=PANEL)
        lbl_incluir_sup.grid(row=1, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_incluir_sup, "incluir_sup")
        self._incluir_sup = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            lf, variable=self._incluir_sup,
            command=self._on_incluir_sup_cambiado,
        ).grid(row=1, column=1, sticky="w", padx=6, pady=3)

        lbl_db_top = self._etiqueta(lf, "d_b superior (opc.)", bg=PANEL)
        lbl_db_top.grid(row=2, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_db_top, "db_top")
        self._db_top = ttk.Combobox(lf, width=7, state="readonly",
                                    values=["", "6", "8", "10", "12", "16", "20", "25", "30"])
        self._db_top.grid(row=2, column=1, padx=6); self._db_top.set("")
        ttk.Label(lf, text="mm", style="CardUnidad.TLabel").grid(row=2, column=2, sticky="w")
        self._db_top.bind("<<ComboboxSelected>>", lambda ev: self._programar_recalculo())
        lbl_dagg = self._etiqueta(lf, "d_agg", bg=PANEL)
        lbl_dagg.grid(row=3, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_dagg, "d_agg")
        e2 = ttk.Entry(lf, width=9); e2.grid(row=3, column=1, padx=6)
        ttk.Label(lf, text="m", style="CardUnidad.TLabel").grid(row=3, column=2, sticky="w")
        e2.bind("<KeyRelease>", lambda ev: self._programar_recalculo())
        self._entradas["d_agg"] = e2
        lbl_col = ttk.Label(lf, text="Columna", style="Card.TLabel")
        lbl_col.grid(row=4, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_col, "tipo_columna")
        self._tipo_col = ttk.Combobox(lf, width=9, state="readonly",
                                      values=["interior", "borde", "esquina"])
        self._tipo_col.grid(row=4, column=1, padx=6); self._tipo_col.set("interior")
        self._tipo_col.bind("<<ComboboxSelected>>",
                            lambda ev: self._programar_recalculo())
        lbl_junta = ttk.Label(lf, text="Junta", style="Card.TLabel")
        lbl_junta.grid(row=5, column=0, sticky="w", pady=3)
        self._con_tooltip(lbl_junta, "superficie_junta")
        self._sup_junta = ttk.Combobox(lf, width=9, state="readonly",
                                       values=["no_rugoso", "rugoso", "monolitico"])
        self._sup_junta.grid(row=5, column=1, padx=6); self._sup_junta.set("no_rugoso")
        self._sup_junta.bind("<<ComboboxSelected>>",
                             lambda ev: self._programar_recalculo())

        # Patilla (gancho a 90°) de la armadura de flexión de la base:
        # inferior (vacío = 12·db) y superior (vacío = recta, sin gancho), en cm.
        self._campos_patilla: dict[str, ttk.Entry] = {}
        for row, clave, etiqueta in ((6, "patilla_inf", "patilla inferior"),
                                     (7, "patilla_sup", "patilla superior")):
            lbl_p = self._etiqueta(lf, etiqueta, bg=PANEL)
            lbl_p.grid(row=row, column=0, sticky="w", pady=3)
            self._con_tooltip(lbl_p, clave)
            e_p = ttk.Entry(lf, width=9)
            e_p.grid(row=row, column=1, padx=6)
            ttk.Label(lf, text="cm", style="CardUnidad.TLabel").grid(
                row=row, column=2, sticky="w")
            e_p.bind("<KeyRelease>", lambda ev: self._programar_recalculo())
            self._entradas[clave] = e_p
            self._campos_patilla[clave] = e_p

    def _actualizar_estado_incluir_sup(self) -> None:
        estado_combo = "readonly" if self._incluir_sup.get() else "disabled"
        estado_entry = "normal" if self._incluir_sup.get() else "disabled"
        self._db_top.configure(state=estado_combo)
        self._campos_patilla["patilla_sup"].configure(state=estado_entry)

    def _on_incluir_sup_cambiado(self) -> None:
        self._actualizar_estado_incluir_sup()
        self._programar_recalculo()

    # ==== Coeficientes (bloqueo) ========================================
    def _toggle_coef(self) -> None:
        self._coef_editable = not self._coef_editable
        estado = "readonly" if self._coef_editable else "disabled"
        for cb in (self._f1, self._f2, self._fw):
            cb.configure(state=estado)
        self._industrial_chk.configure(
            state=("normal" if self._coef_editable else "disabled"))
        if self._coef_editable:
            self._btn_editar.configure(text="Bloquear coeficientes")
            self._lbl_lock.configure(
                foreground=MAL,
                text="Coeficientes editables — valores no reglamentarios bajo tu criterio")
        else:
            self._btn_editar.configure(text="Editar coeficientes")
            self._lbl_lock.configure(
                foreground=MUTED,
                text="Coeficientes bloqueados según CIRSOC (solo lectura)")

    def _restaurar_cirsoc(self) -> None:
        for cb in (self._f1, self._f2, self._fw):
            cb.configure(state="readonly")
        self._f1.set(_COEF_CIRSOC["f1"])
        self._f2.set(_COEF_CIRSOC["f2"])
        self._fw.set(_COEF_CIRSOC["fw"])
        self._industrial.set(_COEF_CIRSOC["industrial"])
        if self._coef_editable:      # re-bloquear
            self._toggle_coef()
        else:
            for cb in (self._f1, self._f2, self._fw):
                cb.configure(state="disabled")
        self._programar_recalculo()

    # ==== Precarga / datos de la fundación (proyectos) ==================
    def _precargar(self, campos: dict | None = None,
                   hipotesis: list[dict] | None = None) -> None:
        campos = campos if campos is not None else ctrl.campos_por_defecto()
        hipotesis = hipotesis if hipotesis is not None else ctrl.hipotesis_por_defecto()
        for clave, val in campos.items():
            if clave in self._entradas and isinstance(val, str):
                w = self._entradas[clave]
                if isinstance(w, ttk.Combobox):
                    if val:
                        w.set(val)
                else:
                    w.insert(0, val)
        self._tipo_col.set(campos.get("tipo_columna", "interior"))
        self._sup_junta.set(campos.get("superficie_junta", "no_rugoso"))
        ecc_lado = campos.get("ecc_lado") or "centrada"
        self._ecc_lado.set(ecc_lado)
        self._ecc_dist.configure(state="normal")
        self._ecc_dist.delete(0, "end")
        if ecc_lado != "centrada" and campos.get("ecc_dist"):
            self._ecc_dist.insert(0, campos["ecc_dist"])
        else:
            self._ecc_dist.configure(state="disabled")
        self._f1.set(campos.get("f1", "0.5"))
        self._f2.set(campos.get("f2", "0.2"))
        self._fw.set(campos.get("factor_viento", "1.6"))
        self._industrial.set(bool(campos.get("incluir_industrial", False)))
        self._tronco_gancho.set(bool(campos.get("tronco_gancho", False)))
        self._tronco_verificar.set(bool(campos.get("tronco_verificar", True)))
        try:
            self._db.set(str(int(round(float(campos.get("db", "0.016")) * 1000))))
        except (TypeError, ValueError):
            self._db.set("16")
        db_top_val = campos.get("db_top")
        try:
            self._db_top.set(str(int(round(float(db_top_val) * 1000))) if db_top_val else "")
        except (TypeError, ValueError):
            self._db_top.set("")
        self._incluir_sup.set(bool(campos.get("incluir_sup", True)))
        self._actualizar_estado_incluir_sup()
        for h in hipotesis:
            self._tree.insert("", "end", values=[h.get(c, "") for c in _COLS_HIP])

    def _limpiar_datos(self) -> None:
        for e in self._entradas.values():
            if isinstance(e, ttk.Combobox):
                continue   # mantienen su valor por defecto (diámetro estándar)
            e.delete(0, "end")
        for iid in self._tree.get_children():
            self._tree.delete(iid)

    def obtener_datos(self) -> dict:
        """Entrada actual (campos + hipótesis), lista para persistir en un
        `fundar.core.proyecto.Fundacion`."""
        return {"campos": self._leer_campos(), "hipotesis": self._leer_hipotesis()}

    def cargar_datos(self, campos: dict, hipotesis: list[dict],
                     nombre_fundacion: str = "") -> None:
        """Repuebla el editor con los datos de otra fundación (uso desde
        `fundar.ui.proyectos` al cambiar de fundación en el proyecto)."""
        self._nombre_fundacion = nombre_fundacion
        self._limpiar_datos()
        self._precargar(campos, hipotesis)
        self._dibujar()
        self._recalcular_auto()

    def set_meta_proyecto(self, meta: dict) -> None:
        """Datos de portada del PDF (proyecto/cliente/obra/ingeniero/logo)."""
        self._meta_proyecto = dict(meta)

    # ==== Dibujo ========================================================
    def _val(self, clave, default):
        try:
            return float(self._entradas[clave].get().replace(",", "."))
        except (ValueError, KeyError):
            return default

    def _excentricidad_actual(self, L, B, bx, by) -> tuple[float, float]:
        """Corrimiento (pos_x, pos_y) de la columna para el dibujo en vivo,
        según el selector de lado/esquina — misma lógica que
        `controlador.construir_columna` (única fuente de verdad).
        Si los datos todavía son inválidos/incompletos (p. ej. mid-tecleo),
        devuelve (0, 0) sin romper el dibujo.
        """
        try:
            from ..core.geometria import Base as _Base
            base_tmp = _Base(L=L, B=B, h=self._val("h", 0.5) or 0.1,
                             Df=self._val("Df", 1.0) or 0.1, recubrimiento=0.0)
            campos = {
                "bx": str(bx), "by": str(by),
                "ecc_lado": self._ecc_lado.get(), "ecc_dist": self._ecc_dist.get(),
            }
            col = ctrl.construir_columna(campos, base_tmp)
            return col.pos_x, col.pos_y
        except Exception:
            return 0.0, 0.0

    def _dibujar(self) -> None:
        try:
            self._dibujar_vista()
        except tk.TclError:
            pass
        self._dibujar_3d()

    # ==== Visor de esquemas (vista + zoom + paneo) ======================
    def _seleccionar_vista(self, clave: str) -> None:
        """Cambia la vista mostrada (planta / corte X-X / corte Y-Y),
        reencuadra (zoom automático) y resalta el botón activo."""
        self._vista = clave
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        for k, b in self._btns_vista.items():
            b.configure(style="Accent.TButton" if k == clave else "Ghost.TButton")
        self._actualizar_lbl_zoom()
        try:
            self._dibujar_vista()
        except tk.TclError:
            pass

    def _dibujar_vista(self) -> None:
        """Dibuja en el visor único la vista seleccionada."""
        v = getattr(self, "_vista", "planta")
        if v == "corte_x":
            self._dibujar_corte(self._canvas_vista, "L", "L", "bx", "x")
        elif v == "corte_y":
            self._dibujar_corte(self._canvas_vista, "B", "B", "by", "y")
        else:
            self._dibujar_planta()

    def _actualizar_lbl_zoom(self) -> None:
        if hasattr(self, "_lbl_zoom"):
            self._lbl_zoom.configure(text=f"{round(self._zoom * 100)}%")

    def _set_zoom(self, z: float) -> None:
        self._zoom = max(0.3, min(6.0, z))
        self._actualizar_lbl_zoom()
        try:
            self._dibujar_vista()
        except tk.TclError:
            pass

    def _zoom_in(self) -> None:
        self._set_zoom(self._zoom * 1.25)

    def _zoom_out(self) -> None:
        self._set_zoom(self._zoom / 1.25)

    def _zoom_ajustar(self) -> None:
        """Reencuadra: zoom automático (el que entra en el recuadro) y sin paneo."""
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._actualizar_lbl_zoom()
        try:
            self._dibujar_vista()
        except tk.TclError:
            pass

    def _on_wheel_zoom(self, e) -> None:
        subir = getattr(e, "delta", 0) > 0 or getattr(e, "num", None) == 4
        self._set_zoom(self._zoom * (1.25 if subir else 1 / 1.25))

    def _on_pan_inicio(self, e) -> None:
        self._pan_ref = (e.x, e.y, self._pan[0], self._pan[1])

    def _on_pan_mover(self, e) -> None:
        ref = getattr(self, "_pan_ref", None)
        if ref is None:
            return
        x0, y0, p0x, p0y = ref
        self._pan = [p0x + (e.x - x0), p0y + (e.y - y0)]
        try:
            self._dibujar_vista()
        except tk.TclError:
            pass

    def _ejes(self, c, x0, y0, eje_h, eje_v, largo=26) -> None:
        """Terna de ejes de referencia en una esquina del gráfico."""
        col = C_COTA
        c.create_line(x0, y0, x0 + largo, y0, fill=col, width=1.8, arrow="last")
        c.create_text(x0 + largo + 9, y0, text=eje_h, fill=col, font=FONT_EJE)
        c.create_line(x0, y0, x0, y0 - largo, fill=col, width=1.8, arrow="last")
        c.create_text(x0, y0 - largo - 9, text=eje_v, fill=col, font=FONT_EJE)
        c.create_oval(x0 - 2.5, y0 - 2.5, x0 + 2.5, y0 + 2.5, fill=col, outline=col)

    def _dibujar_planta(self) -> None:
        c = self._canvas_vista
        c.delete("all")
        W = c.winfo_width();  W = 380 if W <= 1 else W
        H = c.winfo_height(); H = 260 if H <= 1 else H
        L, B = self._val("L", 2.4), self._val("B", 2.4)
        bx, by = self._val("bx", 0.4), self._val("by", 0.4)
        if L <= 0 or B <= 0:
            return
        m = MARGEN_PLANTA
        esc = min((W - 2 * m) / L, (H - 2 * m) / B) * self._zoom
        cx, cy = W / 2 + self._pan[0], H / 2 + self._pan[1]
        x0, y0 = cx - L * esc / 2, cy - B * esc / 2
        x1, y1 = cx + L * esc / 2, cy + B * esc / 2
        c.create_rectangle(x0 + 2, y0 + 2, x1 + 2, y1 + 2, fill=BORDE, outline="")
        c.create_rectangle(x0, y0, x1, y1, fill=C_BASE, outline=C_LINEA, width=2.5)
        pos_x, pos_y = self._excentricidad_actual(L, B, bx, by)
        ccx, ccy = cx + pos_x * esc, cy - pos_y * esc   # +y engineering = arriba en canvas
        c.create_rectangle(ccx - bx * esc / 2, ccy - by * esc / 2,
                           ccx + bx * esc / 2, ccy + by * esc / 2,
                           fill=C_COL, outline=C_LINEA, width=2)
        self._dibujar_armaduras_planta(c, x0, y0, x1, y1, esc)
        self._dibujar_armaduras_tronco_planta(c, ccx, ccy, esc)
        self._acote(c, x0, y1 + 26, x1, y1 + 26, f"L = {L:g} m")
        self._acote(c, x0 - 26, y0, x0 - 26, y1, f"B = {B:g} m", vertical=True)
        c.create_text(ccx, ccy + by * esc / 2 + 12, text=f"columna {bx:g}×{by:g} m",
                      fill=C_LINEA, font=FONT_ETQ_ARM)
        self._ejes(c, 18, H - 16, "x", "y")

    def _dibujar_armaduras_tronco_planta(self, c, ccx, ccy, esc) -> None:
        """Sección transversal de la armadura longitudinal del tronco (una
        marca por barra, en su posición real), superpuesta al rectángulo de
        columna en planta — mismo criterio que
        `reporte.esquemas._dibujar_seccion_tronco`."""
        if self._resultado is None:
            return
        tronco = self._resultado.entrada.get("tronco")
        if tronco is None or tronco.n_barras_long <= 0:
            return
        from ..calculo.estructural import _posiciones_y_diametros_barras_tronco

        columna = self._resultado.entrada["columna"]
        for x, y, d in _posiciones_y_diametros_barras_tronco(tronco, columna):
            px, py = ccx + x * esc, ccy - y * esc
            radio = max((d / 2.0) * esc, 2)
            c.create_oval(px - radio, py - radio, px + radio, py + radio,
                          fill=C_ARM, outline=C_ARM)

    def _armaduras(self) -> dict | None:
        """Datos de armadura del último cálculo (n_barras y separación por
        dirección), o None si todavía no hay resultado."""
        if self._resultado is None:
            return None
        return self._resultado.armaduras

    def _diametro_barra_m(self) -> float:
        try:
            return float(self._db.get()) / 1000.0
        except (ValueError, tk.TclError):
            return 0.016

    def _dibujar_armaduras_planta(self, c, x0, y0, x1, y1, esc) -> None:
        """Esquema de la malla de armadura en planta: barras en ambas
        direcciones, con el doblado de sus extremos (gancho) visto de punta
        (marcado como un punto) en el perímetro de la base. Si hubo alguna
        combinación en levantamiento (B.9), suma la malla superior (mismo
        trazado, línea punteada de otro color, ya que en planta cae
        superpuesta a la inferior)."""
        arm = self._armaduras()
        if not arm:
            return
        recub = self._val("recub", 0.075)
        n_x, n_y = arm.get("n_barras_x"), arm.get("n_barras_y")
        if not n_x or not n_y:
            return
        db_m = self._diametro_barra_m()
        radio = max(db_m / 2.0 * esc, ARM_RADIO_MIN)
        cob_px_x = recub * (x1 - x0) / self._val("L", 2.4)
        cob_px_y = recub * (y1 - y0) / self._val("B", 2.4)
        xi, xf = x0 + cob_px_x, x1 - cob_px_x
        yi, yf = y0 + cob_px_y, y1 - cob_px_y
        # Barras "x" (corren en la dirección L, espaciadas a lo largo de B).
        for i in range(n_x):
            yy = yi + (i + 0.5) * (yf - yi) / n_x
            c.create_line(xi, yy, xf, yy, fill=C_ARM, width=1.3)
            c.create_oval(xi - radio, yy - radio, xi + radio, yy + radio,
                          fill=C_ARM, outline=C_ARM)
            c.create_oval(xf - radio, yy - radio, xf + radio, yy + radio,
                          fill=C_ARM, outline=C_ARM)
        # Barras "y" (corren en la dirección B, espaciadas a lo largo de L).
        for i in range(n_y):
            xx = xi + (i + 0.5) * (xf - xi) / n_y
            c.create_line(xx, yi, xx, yf, fill=C_ARM, width=1.3)
            c.create_oval(xx - radio, yi - radio, xx + radio, yi + radio,
                          fill=C_ARM, outline=C_ARM)
            c.create_oval(xx - radio, yf - radio, xx + radio, yf + radio,
                          fill=C_ARM, outline=C_ARM)

        n_x_top, n_y_top = arm.get("n_barras_x_top"), arm.get("n_barras_y_top")
        if n_x_top and n_y_top:
            for i in range(n_x_top):
                yy = yi + (i + 0.5) * (yf - yi) / n_x_top
                c.create_line(xi, yy, xf, yy, fill=C_ARM_TOP, width=1.3, dash=(4, 2))
            for i in range(n_y_top):
                xx = xi + (i + 0.5) * (xf - xi) / n_y_top
                c.create_line(xx, yi, xx, yf, fill=C_ARM_TOP, width=1.3, dash=(4, 2))
            c.create_text((x0 + x1) / 2, y0 - 8, text="malla superior (levantamiento, B.9)",
                          fill=C_ARM_TOP, font=FONT_ETQ_ARM, anchor="s")

    def _dibujar_armaduras_corte(self, c, x0, x1, y_sup, y_inf, esc, eje_h) -> None:
        """Esquema del doblado de armadura en el corte: la barra "en el plano"
        del corte se ve de perfil con gancho a 90° en ambos extremos; las
        barras de la dirección perpendicular se ven de punta (círculos)."""
        arm = self._armaduras()
        if not arm:
            return
        recub = self._val("recub", 0.075)
        db_m = self._diametro_barra_m()
        radio = max(db_m / 2.0 * esc, ARM_RADIO_MIN)
        perp = "y" if eje_h == "x" else "x"
        n_perp = arm.get(f"n_barras_{perp}")
        y_barra = y_inf - (recub + db_m / 2) * esc
        x_ini, x_fin = x0 + recub * esc, x1 - recub * esc
        patilla_m = arm.get("patilla") or (12 * db_m)   # altura de patilla real (art. 25.3.1)
        gancho = min(patilla_m * esc, (y_barra - y_sup) * 0.8)
        y_gancho = y_barra - max(gancho, 6)
        c.create_line(x_ini, y_gancho, x_ini, y_barra, x_fin, y_barra, x_fin, y_gancho,
                      fill=C_ARM, width=2.2)
        if n_perp:
            for i in range(n_perp):
                xx = x_ini + (i + 0.5) * (x_fin - x_ini) / n_perp
                c.create_oval(xx - radio, y_barra - radio, xx + radio, y_barra + radio,
                              fill=C_ARM, outline=C_ARM)
        s_inplane = arm.get(f"separacion_{eje_h}")
        if s_inplane:
            etiqueta = f"Ø{db_m * 1000:.0f} c/{s_inplane * 1000:.0f} mm"
            c.create_text((x_ini + x_fin) / 2, y_gancho - 9, text=etiqueta,
                          fill=C_ARM, font=FONT_ETQ_ARM)

        # Armadura superior (levantamiento, B.9): capa recta cerca de la cara
        # superior de la base, con la separación/diámetro propios adoptados
        # (si sólo se adoptó en la otra dirección, `n_inplane_top`/`s_inplane`
        # quedan None y no se dibuja nada acá).
        n_inplane_top = arm.get(f"n_barras_{eje_h}_top")
        s_inplane_top = arm.get(f"separacion_{eje_h}_top")
        if n_inplane_top and s_inplane_top:
            db_top_m = arm.get("db_top") or db_m
            radio_top = max(db_top_m / 2.0 * esc, ARM_RADIO_MIN)
            y_barra_top = y_sup + (recub + db_top_m / 2) * esc
            patilla_top_m = arm.get("patilla_top")
            if patilla_top_m:
                # Gancho a 90° hacia abajo (adentro de la base) en ambos extremos.
                gancho_top = min(patilla_top_m * esc, (y_inf - y_barra_top) * 0.8)
                y_gancho_top = y_barra_top + max(gancho_top, 6)
                c.create_line(x_ini, y_gancho_top, x_ini, y_barra_top,
                              x_fin, y_barra_top, x_fin, y_gancho_top,
                              fill=C_ARM_TOP, width=2.2)
            else:
                c.create_line(x_ini, y_barra_top, x_fin, y_barra_top, fill=C_ARM_TOP, width=2.2)
            n_perp_top = arm.get(f"n_barras_{perp}_top")
            if n_perp_top:
                for i in range(n_perp_top):
                    xx = x_ini + (i + 0.5) * (x_fin - x_ini) / n_perp_top
                    c.create_oval(xx - radio_top, y_barra_top - radio_top,
                                  xx + radio_top, y_barra_top + radio_top,
                                  fill=C_ARM_TOP, outline=C_ARM_TOP)
            etiqueta_top = f"Ø{db_top_m * 1000:.0f} c/{s_inplane_top * 1000:.0f} mm (superior)"
            c.create_text((x_ini + x_fin) / 2, y_barra_top + 11, text=etiqueta_top,
                          fill=C_ARM_TOP, font=FONT_ETQ_ARM)

    def _dibujar_armaduras_tronco_corte(self, c, cx, m, y_sup, esc, dim, eje_h) -> None:
        """Armadura longitudinal del tronco (con su patilla de anclaje, si
        `tronco.gancho_espera`) proyectada sobre el corte, y sus estribos
        vistos de perfil (mismo criterio que
        `reporte.esquemas._dibujar_elevacion_tronco`, adaptado a las
        coordenadas de pantalla de este canvas: el tronco ocupa la franja
        vertical [m, y_sup], de su extremo libre a su empotramiento en la
        base, a la misma escala `esc` que el resto del corte)."""
        if self._resultado is None:
            return
        tronco = self._resultado.entrada.get("tronco")
        if tronco is None or tronco.n_barras_long <= 0:
            return
        from ..calculo.estructural import _posiciones_y_diametros_barras_tronco

        columna = self._resultado.entrada["columna"]
        pts = _posiciones_y_diametros_barras_tronco(tronco, columna)
        idx = 0 if eje_h == "x" else 1
        vistas: dict[float, float] = {}
        for p in pts:
            coord = round(p[idx], 6)
            if coord not in vistas or p[2] > vistas[coord]:
                vistas[coord] = p[2]
        extremo = max((abs(coord) for coord in vistas), default=0.0)
        recub_base = self._val("recub", 0.075)
        db_base = self._diametro_barra_m()
        # La barra baja recta hasta apenas por encima de la parrilla inferior
        # (deja pasar las dos capas de la malla, ~2·db) y ahí remata la patilla,
        # para que el gancho no se mezcle con la armadura inferior de la base
        # (art. 25.3.1).
        disponible_base = max(self._val("h", 0.5) - recub_base - 2 * db_base, 0.02)
        y_barra_inf = y_sup + disponible_base * esc
        automatico = not tronco.direccion_patilla
        for coord, d in sorted(vistas.items()):
            xb = cx + coord * esc
            c.create_line(xb, m, xb, y_barra_inf, fill=C_ARM, width=1.3)
            if not tronco.gancho_espera:
                continue
            patilla = tronco.patilla_efectiva(d)
            es_exterior = extremo > 0 and abs(abs(coord) - extremo) < 1e-6
            if automatico and not es_exterior:
                # Barra interior (sobre una cara perpendicular al corte): su
                # patilla dobla fuera del plano y se ve de frente → se marca
                # con un círculo sobre la parrilla inferior, no con una línea.
                radio = max(d / 2.0 * esc, ARM_RADIO_MIN)
                c.create_oval(xb - radio, y_barra_inf - radio,
                              xb + radio, y_barra_inf + radio,
                              fill=C_ARM, outline=C_ARM)
                continue
            # Barra sobre la cara del corte (o dirección de patilla explícita):
            # la patilla se ve de perfil, doblada a 90° sobre la parrilla.
            signo = tronco.signo_patilla(eje_h, coord, extremo)
            if signo is not None:
                largo = max(min(patilla, dim / 2 - abs(coord) - 0.02), 0.0) * esc
                c.create_line(xb, y_barra_inf, xb + signo * largo, y_barra_inf,
                             fill=C_ARM, width=1.3)
        if tronco.d_estribos > 0:
            bcol = columna.bx if eje_h == "x" else columna.by
            d_prima = tronco.recubrimiento + tronco.d_estribos / 2.0
            xe0, xe1 = cx - bcol / 2 * esc + d_prima * esc, cx + bcol / 2 * esc - d_prima * esc
            paso = max(tronco.sep_estribos * esc, 6) if tronco.sep_estribos > 0 else 999
            y = y_sup - d_prima * esc
            while y > m:
                c.create_line(xe0, y, xe1, y, fill=C_ARM, width=1)
                y -= paso

    def _dibujar_corte(self, c, dim_clave, dim_etiq, col_clave, eje_h) -> None:
        """Dibuja el corte en una dirección.

        dim_clave/dim_etiq: dimensión en planta de esa dirección (L o B).
        col_clave:          lado de la columna en esa dirección (bx o by).
        eje_h:              nombre del eje horizontal del corte (x o y).
        """
        c.delete("all")
        W = c.winfo_width();  W = 380 if W <= 1 else W
        H = c.winfo_height(); H = 260 if H <= 1 else H
        dim = self._val(dim_clave, 2.4); h = self._val("h", 0.5)
        Df = self._val("Df", 1.2); bcol = self._val(col_clave, 0.4)
        if dim <= 0 or h <= 0 or Df <= 0:
            return
        m = MARGEN_CORTE
        tronco_h = self._val("tronco_h", -0.15)
        col_sobre = tronco_h if tronco_h > 0 else max(0.35, 0.25 * Df)
        alto = Df + col_sobre
        esc = min((W - 2 * m) / dim, (H - 2 * m) / alto) * self._zoom
        cx = W / 2 + self._pan[0]
        # Centrado vertical (más el paneo): así el zoom crece hacia ambos lados
        # y no se "cae" hacia el borde inferior del recuadro.
        y_terr = (H - alto * esc) / 2 + col_sobre * esc + self._pan[1]
        y_inf = y_terr + Df * esc
        y_sup = y_inf - h * esc
        x0, x1 = cx - dim * esc / 2, cx + dim * esc / 2
        c.create_rectangle(x0, y_terr, x1, y_sup, fill=C_SUELO, outline="")
        c.create_line(x0 - 24, y_terr, x1 + 24, y_terr, fill=C_TERRENO, width=2.2)
        # rayado de terreno (más marcado para distinguirlo del relleno)
        for xx in range(int(x0 - 20), int(x1 + 24), 14):
            c.create_line(xx, y_terr, xx - 7, y_terr - 7, fill=C_TERRENO, width=1.4)
        c.create_rectangle(x0 + 2, y_sup + 2, x1 + 2, y_inf + 2, fill=BORDE, outline="")
        c.create_rectangle(x0, y_sup, x1, y_inf, fill=C_BASE, outline=C_LINEA, width=2.5)
        L, B = self._val("L", 2.4), self._val("B", 2.4)
        bx, by = self._val("bx", 0.4), self._val("by", 0.4)
        pos_x, pos_y = self._excentricidad_actual(L, B, bx, by)
        pos = pos_x if eje_h == "x" else pos_y
        ccx = cx + pos * esc
        c.create_rectangle(ccx - bcol * esc / 2, m, ccx + bcol * esc / 2, y_sup,
                           fill=C_COL, outline=C_LINEA, width=2)
        self._dibujar_armaduras_corte(c, x0, x1, y_sup, y_inf, esc, eje_h)
        self._dibujar_armaduras_tronco_corte(c, ccx, m, y_sup, esc, dim, eje_h)
        self._acote(c, x0, y_inf + 26, x1, y_inf + 26, f"{dim_etiq} = {dim:g} m")
        self._acote(c, x1 + 28, y_sup, x1 + 28, y_inf, f"h = {h:g} m", vertical=True)
        self._acote(c, x0 - 28, y_terr, x0 - 28, y_inf, f"D_f = {Df:g} m", vertical=True)
        if tronco_h > 0:
            self._acote(c, x1 + 62, m, x1 + 62, y_terr,
                        f"h_tronco = {tronco_h:g} m", vertical=True)
        c.create_text(x1 + 6, y_terr - 6, text="NTN", fill=C_TERRENO,
                      font=("Segoe UI", 8, "bold"), anchor="sw")
        # Tronco: cota de su cara superior respecto del terreno natural (NTN,
        # z=0): negativa = enterrado, positiva = sobresale. `tronco_h` YA es
        # la altura sobre NTN si se cargó; si no, se estima con la altura
        # cosmética por defecto medida desde el arranque de columna.
        z_tope_tronco = tronco_h if tronco_h > 0 else (-Df + h + col_sobre)
        if z_tope_tronco < -1e-9:
            etiq_tronco = f"tronco: se entierra {-z_tope_tronco:g} m bajo NTN"
        elif z_tope_tronco > 1e-9:
            etiq_tronco = f"tronco: sobresale {z_tope_tronco:g} m sobre NTN"
        else:
            etiq_tronco = "tronco: tope a nivel de terreno natural"
        if tronco_h <= 0:
            etiq_tronco += " (altura no definida — estimada)"
        c.create_text(cx, y_inf + 44, text=etiq_tronco,
                      fill=MUTED, font=FONT_NOTA, anchor="n")
        self._ejes(c, 18, H - 16, eje_h, "z")

    def _acote(self, c, x0, y0, x1, y1, texto, vertical=False):
        """Línea de cota con marcas y texto."""
        c.create_line(x0, y0, x1, y1, fill=C_COTA, arrow="both", arrowshape=(6, 7, 2))
        if vertical:
            c.create_line(x0 - 4, y0, x0 + 4, y0, fill=C_COTA)
            c.create_line(x1 - 4, y1, x1 + 4, y1, fill=C_COTA)
            self._texto_sub_canvas(c, (x0 + x1) / 2 - 11, (y0 + y1) / 2, texto,
                                   font=FONT_COTA, fill=C_COTA, angle=90)
        else:
            c.create_line(x0, y0 - 4, x0, y0 + 4, fill=C_COTA)
            c.create_line(x1, y1 - 4, x1, y1 + 4, fill=C_COTA)
            self._texto_sub_canvas(c, (x0 + x1) / 2, (y0 + y1) / 2 + 11, texto,
                                   font=FONT_COTA, fill=C_COTA, angle=0)

    # ==== Hipótesis =====================================================
    def _agregar_hip(self) -> None:
        vals = [self._hip_inputs[c].get() for c in _COLS_HIP]
        if not vals[4].strip() or vals[4].strip() == "0":
            if not messagebox.askyesno(
                    "Hipótesis sin axial",
                    "La hipótesis tiene Rz = 0 (sin carga vertical). ¿Agregar igual?"):
                return
        if self._hip_edit_iid is not None:
            self._tree.item(self._hip_edit_iid, values=vals)
            self._cancelar_edicion_hip()
        else:
            self._tree.insert("", "end", values=vals)
        self._programar_recalculo()

    def _quitar_hip(self) -> None:
        for iid in self._tree.selection():
            if iid == self._hip_edit_iid:
                self._cancelar_edicion_hip()
            self._tree.delete(iid)
        self._programar_recalculo()

    def _seleccionar_hip(self, ev=None) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        iid = sel[0]
        vals = self._tree.item(iid, "values")
        for c, v in zip(_COLS_HIP, vals):
            w = self._hip_inputs[c]
            if isinstance(w, ttk.Combobox):
                w.set(v)
            else:
                w.delete(0, "end")
                w.insert(0, v)
        self._hip_edit_iid = iid
        self._btn_agregar_hip.configure(text="Guardar cambios")
        self._btn_cancelar_hip.grid(row=1, column=len(_COLS_HIP) + 1, padx=(0, 8))

    def _cancelar_edicion_hip(self) -> None:
        self._hip_edit_iid = None
        self._btn_agregar_hip.configure(text="+  Agregar")
        self._btn_cancelar_hip.grid_forget()
        for c in _COLS_HIP:
            w = self._hip_inputs[c]
            if isinstance(w, ttk.Combobox):
                w.set("D" if c == "tipo" else "")
            else:
                w.delete(0, "end")
                if c != "nombre":
                    w.insert(0, "0")
        if self._tree.selection():
            self._tree.selection_remove(self._tree.selection())

    def _leer_hipotesis(self) -> list[dict]:
        return [dict(zip(_COLS_HIP, self._tree.item(iid, "values")))
                for iid in self._tree.get_children()]

    # ==== Cálculo =======================================================
    def _leer_campos(self) -> dict:
        d = {k: e.get() for k, e in self._entradas.items()}
        # db se elige en mm y el motor lo espera en m.
        try:
            d["db"] = str(float(self._db.get()) / 1000.0)
        except ValueError:
            d["db"] = ""
        try:
            d["db_top"] = str(float(self._db_top.get()) / 1000.0) if self._db_top.get() else ""
        except ValueError:
            d["db_top"] = ""
        d["tipo_columna"] = self._tipo_col.get()
        d["superficie_junta"] = self._sup_junta.get()
        d["ecc_lado"] = self._ecc_lado.get()
        d["ecc_dist"] = self._ecc_dist.get()
        d["f1"] = self._f1.get()
        d["f2"] = self._f2.get()
        d["factor_viento"] = self._fw.get()
        d["incluir_industrial"] = bool(self._industrial.get())
        d["tronco_gancho"] = bool(self._tronco_gancho.get())
        d["tronco_verificar"] = bool(self._tronco_verificar.get())
        d["incluir_sup"] = bool(self._incluir_sup.get())
        return d

    def _programar_recalculo(self) -> None:
        """Agenda un recálculo con un pequeño retardo (debounce).

        Cada cambio en un campo, dimensión, factor o hipótesis llama a esto;
        si llegan varios cambios seguidos (tecleo), se cancela el pendiente y
        solo se ejecuta el último, evitando recalcular en cada pulsación.
        """
        if self._recalc_job is not None:
            self.after_cancel(self._recalc_job)
        self._recalc_job = self.after(300, self._recalcular_auto)

    def _recalcular_auto(self) -> None:
        """Recalcula en vivo, sin diálogos: actualiza informe, combinaciones y
        estado a medida que el usuario edita los datos."""
        self._recalc_job = None
        try:
            rz, combos = ctrl.calcular_desde_hipotesis(
                self._leer_campos(), self._leer_hipotesis())
        except ctrl.EntradaInvalida as exc:
            self._estado_incompleto(str(exc))
            return
        except Exception as exc:
            self._estado_incompleto(f"Error de cálculo: {exc}", error=True)
            return

        self._resultado = rz
        self._render_informe(construir_informe(rz))
        self._mostrar_combos(combos)
        self._mostrar_resumen(rz)
        self._mostrar_computos(rz)
        self._dibujar()
        self._dibujar_cargas()
        if rz.verifica:
            self._estado.configure(text="✔  VERIFICA", fg=OK)
        else:
            self._estado.configure(text="✘  NO VERIFICA", fg=MAL)
        self._btn_pdf.configure(state="normal")
        self._btn_docx.configure(state="normal")

    def _estado_incompleto(self, mensaje: str, error: bool = False) -> None:
        """Estado intermedio (datos incompletos o inconsistentes) sin popup."""
        self._resultado = None
        self._btn_pdf.configure(state="disabled")
        self._btn_docx.configure(state="disabled")
        self._estado.configure(
            text="✎  datos incompletos" if not error else "⚠  revisar datos",
            fg=MUTED if not error else MAL)
        self._salida.configure(state="normal")
        self._salida.delete("1.0", "end")
        self._salida.insert("1.0", f"   {mensaje}", ("muted",))
        self._salida.configure(state="disabled")
        for iid in self._combos_tree.get_children():
            self._combos_tree.delete(iid)
        self._combos_tree.insert("", "end", text=f"  {mensaje}", tags=("muted",))
        self._resumen_placeholder("Se completa al calcular.")
        self._dibujar_cargas()
        for iid in self._computos_tree.get_children():
            self._computos_tree.delete(iid)

    def _mostrar_computos(self, rz) -> None:
        """Puebla la pestaña Cómputos con el cómputo de materiales y trabajos
        de la base (y del tronco, si está cargado) del último cálculo,
        agrupado por rubro y con subtotales/indicadores resaltados."""
        from ..calculo.computos import computar_materiales

        t = self._computos_tree
        for iid in t.get_children():
            t.delete(iid)
        grupos: dict[str, str] = {}
        for item in computar_materiales(rz):
            rubro = item.rubro or "Otros"
            padre = grupos.get(rubro)
            if padre is None:
                padre = t.insert("", "end", text=rubro, open=True, tags=("grp",))
                grupos[rubro] = padre
            tag = "destacado" if item.destacado else "normal"
            t.insert(padre, "end", text=item.nombre,
                     values=(item.detalle, f"{item.cantidad:g}", item.unidad),
                     tags=(tag,))

    def _resumen_placeholder(self, mensaje: str = "Se completa al calcular.") -> None:
        t = self._resumen_txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", mensaje, ("muted",))
        t.configure(state="disabled")

    def _mostrar_resumen(self, rz) -> None:
        """Pantallazo rápido: qué verificaciones no verifican (sin desarrollo).

        Agrupa por nombre de chequeo (puede repetirse por combinación) y
        muestra el peor estado de cada uno.
        """
        orden: list[str] = []
        falla: dict[str, bool] = {}
        for v in rz.verificaciones:
            if v.nombre not in falla:
                orden.append(v.nombre)
                falla[v.nombre] = False
            if v.demanda > v.capacidad:
                falla[v.nombre] = True

        # Las que no verifican primero, para verlas de un vistazo.
        orden = sorted(orden, key=lambda n: not falla[n])

        t = self._resumen_txt
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not orden:
            t.insert("1.0", "Sin verificaciones calculadas.", ("muted",))
        for nombre in orden:
            icono, tag = ("✘", "fail") if falla[nombre] else ("✔", "ok")
            t.insert("end", f"{icono}  {nombre}\n", (tag,))
        t.configure(state="disabled")

    def _calcular(self) -> None:
        """Botón «Calcular»: fuerza el recálculo y salta al informe.

        El cálculo ya es automático; este botón es un atajo que además muestra
        un diálogo si faltan datos y lleva a la pestaña del informe.
        """
        if self._recalc_job is not None:
            self.after_cancel(self._recalc_job)
            self._recalc_job = None
        try:
            rz, combos = ctrl.calcular_desde_hipotesis(
                self._leer_campos(), self._leer_hipotesis())
        except ctrl.EntradaInvalida as exc:
            messagebox.showerror("Datos inválidos", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("Error de cálculo", str(exc))
            return

        self._resultado = rz
        self._render_informe(construir_informe(rz))
        self._mostrar_combos(combos)
        self._mostrar_resumen(rz)
        self._mostrar_computos(rz)
        self._dibujar()
        self._dibujar_cargas()
        if rz.verifica:
            self._estado.configure(text="✔  VERIFICA", fg=OK)
        else:
            self._estado.configure(text="✘  NO VERIFICA", fg=MAL)
        self._btn_pdf.configure(state="normal")
        self._btn_docx.configure(state="normal")
        self._nb.select(self._idx_tab_informe)

    def _mostrar_combos(self, combos) -> None:
        """Puebla el árbol de combinaciones, agrupado por SERVICIO/ÚLTIMAS.

        Se muestran en las mismas unidades en que se cargan las hipótesis
        (Ton y Ton·m), convertidas desde el kN/kN·m canónico del motor.
        N sigue la convención del motor: N(+) = compresión.
        """
        t = self._combos_tree
        for iid in t.get_children():
            t.delete(iid)
        serv = [c for c in combos if c.es_servicio]
        ult = [c for c in combos if c.es_ultima]

        def _fila(padre, c, tag, marca=""):
            n = desde_canonico(c.N, "tonf", "fuerza")
            vx = desde_canonico(c.Vx, "tonf", "fuerza")
            vy = desde_canonico(c.Vy, "tonf", "fuerza")
            mx = desde_canonico(c.Mx, "tonf.m", "momento")
            my = desde_canonico(c.My, "tonf.m", "momento")
            t.insert(padre, "end", text=f"  {c.nombre}{marca}", tags=(tag,),
                     values=(f"{n:.1f}", f"{vx:.1f}", f"{vy:.1f}",
                             f"{mx:.1f}", f"{my:.1f}"))

        for titulo, grupo in (("SERVICIO", serv), ("ÚLTIMAS", ult)):
            if not grupo:
                continue
            padre = t.insert("", "end", text=f"{titulo}  ({len(grupo)})",
                             tags=("grp",), open=True)
            cmax = max(grupo, key=lambda c: c.N)
            cmin = min(grupo, key=lambda c: c.N)
            for c in grupo:
                if c is cmax:
                    tag, marca = "cmax", "   ·  pésima compresión"
                elif c is cmin:
                    tag = "cmin"
                    marca = ("   ·  pésima tracción" if c.N < 0
                             else "   ·  mín. compresión")
                else:
                    tag, marca = "normal", ""
                _fila(padre, c, tag, marca)

    def _exportar_pdf(self) -> None:
        if self._resultado is None:
            return
        nombre_archivo = (self._nombre_fundacion or "zapata").replace(" ", "_")
        ruta = filedialog.asksaveasfilename(
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialfile=f"memoria_{nombre_archivo}.pdf")
        if not ruta:
            return
        meta = {**self._meta_proyecto, "fundacion": self._nombre_fundacion}
        try:
            memoria_pdf(self._resultado, ruta, meta)
            messagebox.showinfo("PDF", f"Memoria guardada en:\n{ruta}")
        except Exception as exc:
            messagebox.showerror("PDF", f"No se pudo generar el PDF:\n{exc}")

    def _exportar_docx(self) -> None:
        if self._resultado is None:
            return
        nombre_archivo = (self._nombre_fundacion or "zapata").replace(" ", "_")
        ruta = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word", "*.docx")],
            initialfile=f"memoria_{nombre_archivo}.docx")
        if not ruta:
            return
        meta = {**self._meta_proyecto, "fundacion": self._nombre_fundacion}
        dialogos.exportar_docx_con_autoinstall(
            lambda: memoria_docx(self._resultado, ruta, meta),
            exito=lambda: messagebox.showinfo("Word", f"Memoria guardada en:\n{ruta}"),
        )


def main() -> None:
    FundarApp().mainloop()


if __name__ == "__main__":
    main()
