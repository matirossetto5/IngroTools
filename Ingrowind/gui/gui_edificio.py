#!/usr/bin/env python3
"""Ventana gráfica (tkinter) del runner de SPRFV de Edificio.

Reemplaza a ``interactivo.py`` como forma de uso para quien no quiere
escribir la línea de comandos de ``ejecutar_edificio_sprfv.py`` a mano:
en vez de una ventana de consola que pregunta dato por dato, muestra un
formulario y un botón "Calcular".

No agrega ninguna capacidad de cálculo nueva: arma el mismo
``argparse.Namespace`` que la CLI y llama a
``ejecutar_edificio_sprfv.generar_reporte`` (mismo pipeline, mismo
reporte). tkinter se eligió porque viene incluido en Python (sin
``pip install`` adicional) -- ver ESTADO_PROYECTO.md sección 9 para la
nota sobre por qué esta GUI no usa PySide6 (previsto ahí como paso
posterior, más prolijo pero con dependencia extra).
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import subprocess
import sys
import tempfile
import traceback
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, font as tkfont
from tkinter import messagebox, ttk

import fitz  # PyMuPDF
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from reportes import memoria_pdf, visual_edificio
from gui.ejecutar_edificio_sprfv import (
    _NOMBRES_CLASIFICACION,
    ErrorEntrada,
    calcular_resultados,
    generar_reporte,
)
from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo, DireccionViento

_RUTA_REGLAMENTO = Path(__file__).resolve().parent.parent / "Reglamento-CIRSOC-102-25.pdf"
_PAGINA_MAPA_POR_RIESGO = {
    # Verificado renderizando cada página del PDF e inspeccionando el pie
    # de figura (Art. 1.5.1: Cat. II -> Fig. 1.5-1A, III/IV -> 1.5-1B,
    # I -> 1.5-1C). Página física del PDF, no la paginación impresa "Cap.1-N".
    "I": 40,
    "II": 38,
    "III": 39,
    "IV": 39,
}
_PAGINA_TABLA_CIUDADES = 41  # Figura 1.5-1D, misma verificación.

_CLASIFICACIONES_CON_ABERTURA = {"parcialmente_abierto", "parcialmente_cerrado"}
_CAMPOS_GEOMETRICOS = ("cumbrera", "normal_cumbrera", "altura", "theta")
_CAMPOS_CALCULO = (
    "cumbrera",
    "normal_cumbrera",
    "altura",
    "theta",
    "v",
    "exposicion",
    "clasificacion",
    "kzt",
    "altitud",
    "altura_abertura",
    "g",
)
_RETARDO_REDIBUJADO_MS = 150
"""Espera entre el último tecleo y el redibujado de las vistas -- evita
recalcular en cada carácter mientras el usuario todavía está
escribiendo un número."""

_DIRECCIONES_VISTA = {
    "Normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Paralela a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}

logger = logging.getLogger(__name__)
try:
    # En la GUI empaquetada (pythonw, sin consola) stderr no lo ve nadie:
    # además del traceback en stderr (ver `_actualizar_todo`), se deja un
    # archivo de log en el directorio del usuario para poder diagnosticar
    # errores reportados por usuarios sin acceso a una terminal.
    _LOG_PATH = Path.home() / ".ingrowind" / "errores.log"
    _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(_LOG_PATH), level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
except OSError:
    pass  # sin permisos de escritura en el home: se sigue solo con stderr

# -- formato del reporte (pestaña "Reporte / memoria de cálculo") -----------
_PATRON_SECCION = re.compile(r"^\d+\.\s")
_PATRON_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_PATRON_ZONA = re.compile(r"^\s*·\s")
_PATRON_CITA = re.compile(r"\[[^\]]*(?:Art\.|Fig\.|Tabla)[^\]]*\]")


class VentanaPrincipal(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("SPRFV de Edificio -- CIRSOC 102-25")
        self.geometry("980x680")
        self.minsize(820, 560)

        self._id_redibujado_pendiente: str | None = None
        self._ultimo_resultado = None  # último ResultadoCalculo válido, o None

        self._construir_estilos()
        self._construir_formulario()
        self._construir_resultado()
        self._on_clasificacion_cambiada()
        self._conectar_vista_en_vivo()
        self._actualizar_todo()

    # -- construcción de la UI -------------------------------------------------

    def _construir_estilos(self) -> None:
        style = ttk.Style(self)
        # "clam" respeta mejor el fondo/color que el tema por defecto en Windows.
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TLabel", padding=(0, 2))
        style.configure("TButton", padding=(10, 6))
        style.configure("Header.TLabel", font=tkfont.Font(weight="bold", size=11))

    def _construir_formulario(self) -> None:
        panel = ttk.Frame(self, padding=12)
        panel.pack(side=tk.LEFT, fill=tk.Y)

        ttk.Label(panel, text="Datos de entrada", style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )

        self._vars: dict[str, tk.StringVar] = {}
        fila = 1

        fila = self._agregar_campo_texto(panel, fila, "cumbrera", "Dimensión paralela a la cumbrera [m]", "40")
        fila = self._agregar_campo_texto(
            panel, fila, "normal_cumbrera", "Dimensión normal a la cumbrera [m]", "20"
        )
        fila = self._agregar_campo_texto(panel, fila, "altura", "Altura media de cubierta h [m]", "8")
        fila = self._agregar_campo_texto(panel, fila, "theta", "Ángulo de cubierta θ [grados]", "15")
        fila = self._agregar_campo_texto(panel, fila, "v", "Velocidad básica del viento V [m/s]", "45")

        fila = self._construir_selector_ciudad(panel, fila)

        fila = self._agregar_combo(panel, fila, "exposicion", "Categoría de exposición", ["B", "C", "D"], "C")
        fila = self._agregar_combo(
            panel,
            fila,
            "clasificacion",
            "Clasificación de cerramiento",
            sorted(_NOMBRES_CLASIFICACION),
            "cerrado",
            on_change=self._on_clasificacion_cambiada,
        )

        fila = self._agregar_campo_texto(
            panel, fila, "kzt", "Factor topográfico Kzt (1,0 = sin efectos)", "1.0"
        )
        fila = self._agregar_campo_texto(panel, fila, "altitud", "Altitud del terreno s.n.m. [m]", "0")

        self._label_altura_abertura = ttk.Label(panel, text="Altura de la abertura más alta [m]")
        self._label_altura_abertura.grid(row=fila, column=0, sticky="w")
        self._vars["altura_abertura"] = tk.StringVar(value="")
        self._entry_altura_abertura = ttk.Entry(panel, textvariable=self._vars["altura_abertura"], width=16)
        self._entry_altura_abertura.grid(row=fila, column=1, sticky="ew", pady=2)
        fila += 1

        self._nota_altura_abertura = ttk.Label(
            panel,
            text="Obligatorio para clasificación parcialmente abierta o parcialmente cerrada (Art. 2.4.1).",
            wraplength=260,
            foreground="#555555",
        )
        self._nota_altura_abertura.grid(row=fila, column=0, columnspan=2, sticky="w", pady=(0, 6))
        fila += 1

        fila = self._agregar_campo_texto(
            panel, fila, "g", "Forzar factor de ráfaga G (vacío = 0,85, rígido)", ""
        )

        panel.grid_columnconfigure(1, weight=1)

        botones = ttk.Frame(panel)
        botones.grid(row=fila, column=0, columnspan=2, sticky="ew", pady=(14, 4))
        ttk.Button(botones, text="Calcular", command=self._calcular).pack(side=tk.LEFT)
        ttk.Button(botones, text="Restablecer valores", command=self._restablecer).pack(side=tk.LEFT, padx=(8, 0))

        fila += 1
        ttk.Button(panel, text="Exportar memoria de cálculo (PDF)...", command=self._exportar_pdf).grid(
            row=fila, column=0, columnspan=2, sticky="ew", pady=(4, 0)
        )

    def _agregar_campo_texto(self, panel: ttk.Frame, fila: int, clave: str, etiqueta: str, valor_defecto: str) -> int:
        ttk.Label(panel, text=etiqueta).grid(row=fila, column=0, sticky="w")
        var = tk.StringVar(value=valor_defecto)
        self._vars[clave] = var
        entry = ttk.Entry(panel, textvariable=var, width=16)
        entry.grid(row=fila, column=1, sticky="ew", pady=2)
        return fila + 1

    def _agregar_combo(
        self,
        panel: ttk.Frame,
        fila: int,
        clave: str,
        etiqueta: str,
        opciones: list[str],
        valor_defecto: str,
        on_change=None,
    ) -> int:
        ttk.Label(panel, text=etiqueta).grid(row=fila, column=0, sticky="w")
        var = tk.StringVar(value=valor_defecto)
        self._vars[clave] = var
        combo = ttk.Combobox(panel, textvariable=var, values=opciones, state="readonly", width=14)
        combo.grid(row=fila, column=1, sticky="ew", pady=2)
        if on_change is not None:
            combo.bind("<<ComboboxSelected>>", lambda _evt: on_change())
        return fila + 1

    def _construir_selector_ciudad(self, panel: ttk.Frame, fila: int) -> int:
        """Ciudad + Categoría de Riesgo (Figura 1.5-1D, Art. 1.5.1):
        completa el campo V automáticamente cuando se elige una
        ciudad de la tabla del propio reglamento. El CIRSOC 102-25 no
        trae valores de V para localidades fuera de esta tabla -- para
        esas, el botón "Ver mapa de viento" abre el mapa real
        (Figuras 1.5-1A/B/C) en el PDF, en vez de inventar un valor."""

        ttk.Label(panel, text="Ciudad (Fig. 1.5-1D, opcional)").grid(row=fila, column=0, sticky="w")
        self._vars["ciudad"] = tk.StringVar(value="(Personalizado)")
        combo_ciudad = ttk.Combobox(
            panel,
            textvariable=self._vars["ciudad"],
            values=["(Personalizado)"] + ciudades_disponibles(),
            state="readonly",
            width=14,
        )
        combo_ciudad.grid(row=fila, column=1, sticky="ew", pady=2)
        combo_ciudad.bind("<<ComboboxSelected>>", lambda _evt: self._on_ciudad_o_riesgo_cambiada())
        fila += 1

        ttk.Label(panel, text="Categoría de Riesgo (Art. 1.14)").grid(row=fila, column=0, sticky="w")
        self._vars["categoria_riesgo"] = tk.StringVar(value="II")
        combo_riesgo = ttk.Combobox(
            panel,
            textvariable=self._vars["categoria_riesgo"],
            values=["I", "II", "III", "IV"],
            state="readonly",
            width=14,
        )
        combo_riesgo.grid(row=fila, column=1, sticky="ew", pady=2)
        combo_riesgo.bind("<<ComboboxSelected>>", lambda _evt: self._on_ciudad_o_riesgo_cambiada())
        fila += 1

        botones_mapa = ttk.Frame(panel)
        botones_mapa.grid(row=fila, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Button(botones_mapa, text="Ver mapa de viento", command=self._ver_mapa_viento).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        ttk.Button(botones_mapa, text="Ver reglamento completo", command=self._ver_reglamento_completo).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0)
        )
        fila += 1
        return fila

    def _on_ciudad_o_riesgo_cambiada(self) -> None:
        ciudad = self._vars["ciudad"].get()
        if ciudad == "(Personalizado)":
            return
        categoria = CategoriaRiesgo[self._vars["categoria_riesgo"].get()]
        self._vars["v"].set(f"{v_por_ciudad(ciudad, categoria):.1f}")

    def _abrir_archivo(self, ruta: Path) -> None:
        """Abre ``ruta`` con la aplicación por defecto del sistema."""
        try:
            if sys.platform == "win32":
                os.startfile(str(ruta))  # noqa: S606 -- ruta local, generada por este mismo módulo
            elif sys.platform == "darwin":
                subprocess.run(["open", str(ruta)], check=False)
            else:
                subprocess.run(["xdg-open", str(ruta)], check=False)
        except OSError as exc:
            messagebox.showerror("No se pudo abrir el archivo", str(exc))

    def _ver_mapa_viento(self) -> None:
        """Muestra SOLO la página del mapa de viento (o de la tabla de
        ciudades) que corresponda -- se extrae esa página como imagen
        a un archivo temporal en vez de abrir el PDF completo, para
        que no haya que buscarla entre las 292 páginas del reglamento."""

        if not _RUTA_REGLAMENTO.exists():
            messagebox.showerror("No se encontró el PDF", f"No está el archivo:\n{_RUTA_REGLAMENTO}")
            return

        ciudad = self._vars["ciudad"].get()
        if ciudad != "(Personalizado)":
            pagina = _PAGINA_TABLA_CIUDADES
        else:
            pagina = _PAGINA_MAPA_POR_RIESGO[self._vars["categoria_riesgo"].get()]

        try:
            doc = fitz.open(_RUTA_REGLAMENTO)
            pix = doc[pagina - 1].get_pixmap(dpi=200)
            doc.close()
        except Exception as exc:  # noqa: BLE001 -- cualquier falla de lectura del PDF se informa igual
            messagebox.showerror("No se pudo leer el PDF", str(exc))
            return

        ruta_imagen = Path(tempfile.gettempdir()) / f"cirsoc102_pagina_{pagina}.png"
        pix.save(str(ruta_imagen))
        self._abrir_archivo(ruta_imagen)

    def _ver_reglamento_completo(self) -> None:
        if not _RUTA_REGLAMENTO.exists():
            messagebox.showerror("No se encontró el PDF", f"No está el archivo:\n{_RUTA_REGLAMENTO}")
            return
        self._abrir_archivo(_RUTA_REGLAMENTO)

    def _construir_resultado(self) -> None:
        panel = ttk.Frame(self, padding=(0, 12, 12, 12))
        panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        notebook = ttk.Notebook(panel)
        notebook.pack(fill=tk.BOTH, expand=True)

        pestaña_vista = ttk.Frame(notebook)
        pestaña_presiones = ttk.Frame(notebook)
        pestaña_reporte = ttk.Frame(notebook)
        notebook.add(pestaña_vista, text="Vista de la nave")
        notebook.add(pestaña_presiones, text="Esquema de presiones")
        notebook.add(pestaña_reporte, text="Reporte / memoria de cálculo")

        self._construir_pestaña_vista(pestaña_vista)
        self._construir_pestaña_presiones(pestaña_presiones)
        self._construir_pestaña_reporte(pestaña_reporte)

    def _agregar_canvas_navegable(self, contenedor: ttk.Frame, figura: Figure) -> FigureCanvasTkAgg:
        """Empaqueta ``figura`` con su barra de herramientas de
        matplotlib (pan / zoom por rectángulo / "home" / guardar) y
        zoom con la rueda del mouse. Los ejes 3D además se pueden
        rotar arrastrando con el botón izquierdo -- eso ya lo maneja
        matplotlib solo, no hace falta cablearlo acá."""

        canvas = FigureCanvasTkAgg(figura, master=contenedor)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 2))
        barra = NavigationToolbar2Tk(canvas, contenedor, pack_toolbar=False)
        barra.update()
        barra.pack(side=tk.BOTTOM, fill=tk.X)
        canvas.mpl_connect("scroll_event", self._on_scroll_zoom)
        return canvas

    @staticmethod
    def _on_scroll_zoom(event) -> None:
        eje = event.inaxes
        if eje is None:
            return
        factor = 0.9 if event.button == "up" else 1.1
        try:
            lo, hi = eje.get_xlim()
            c = (lo + hi) / 2
            eje.set_xlim(c - (hi - lo) / 2 * factor, c + (hi - lo) / 2 * factor)
            lo, hi = eje.get_ylim()
            c = (lo + hi) / 2
            eje.set_ylim(c - (hi - lo) / 2 * factor, c + (hi - lo) / 2 * factor)
            if hasattr(eje, "get_zlim"):
                lo, hi = eje.get_zlim()
                c = (lo + hi) / 2
                eje.set_zlim(c - (hi - lo) / 2 * factor, c + (hi - lo) / 2 * factor)
        except (ValueError, AttributeError):
            return
        eje.figure.canvas.draw_idle()

    def _construir_pestaña_vista(self, contenedor: ttk.Frame) -> None:
        ttk.Label(
            contenedor,
            text="Se actualiza sola a medida que cambiás cumbrera, normal a cumbrera, altura o θ. "
            "Arrastrá el 3D para rotar, rueda del mouse para zoom.",
            foreground="#555555",
        ).pack(anchor="w", padx=4, pady=(4, 2))

        self._figura_vista = Figure(figsize=(8, 3.2), dpi=100)
        self._canvas_vista = self._agregar_canvas_navegable(contenedor, self._figura_vista)

    def _construir_pestaña_presiones(self, contenedor: ttk.Frame) -> None:
        selectores = ttk.Frame(contenedor)
        selectores.pack(fill=tk.X, padx=4, pady=(4, 2))

        ttk.Label(selectores, text="Dirección de viento:").pack(side=tk.LEFT)
        self._var_direccion_vista = tk.StringVar(value="Normal a la cumbrera")
        combo_direccion = ttk.Combobox(
            selectores,
            textvariable=self._var_direccion_vista,
            values=list(_DIRECCIONES_VISTA),
            state="readonly",
            width=20,
        )
        combo_direccion.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(selectores, text="Presión interna:").pack(side=tk.LEFT)
        self._var_gcpi_vista = tk.StringVar(value="GCpi+")
        combo_gcpi = ttk.Combobox(
            selectores, textvariable=self._var_gcpi_vista, values=["GCpi+", "GCpi-"], state="readonly", width=8
        )
        combo_gcpi.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(selectores, text="Caso de cubierta:").pack(side=tk.LEFT)
        self._var_techo_vista = tk.StringVar(value="Succión")
        combo_techo = ttk.Combobox(
            selectores,
            textvariable=self._var_techo_vista,
            values=["Succión", "Presión"],
            state="readonly",
            width=10,
        )
        combo_techo.pack(side=tk.LEFT, padx=(4, 0))

        self._figura_presiones = Figure(figsize=(11, 4.6), dpi=100)
        self._canvas_presiones = self._agregar_canvas_navegable(contenedor, self._figura_presiones)

    def _construir_pestaña_reporte(self, contenedor: ttk.Frame) -> None:
        scrollbar_y = ttk.Scrollbar(contenedor, orient=tk.VERTICAL)
        scrollbar_x = ttk.Scrollbar(contenedor, orient=tk.HORIZONTAL)
        self._texto = tk.Text(
            contenedor,
            wrap="none",
            font=("Consolas", 10),
            yscrollcommand=scrollbar_y.set,
            xscrollcommand=scrollbar_x.set,
            state="disabled",
            background="#fbfbfb",
        )
        scrollbar_y.config(command=self._texto.yview)
        scrollbar_x.config(command=self._texto.xview)

        self._texto.grid(row=0, column=0, sticky="nsew")
        scrollbar_y.grid(row=0, column=1, sticky="ns")
        scrollbar_x.grid(row=1, column=0, sticky="ew")
        contenedor.grid_rowconfigure(0, weight=1)
        contenedor.grid_columnconfigure(0, weight=1)

        self._texto.tag_configure("titulo_principal", font=("Consolas", 11, "bold"), foreground="#1a3b5d")
        self._texto.tag_configure("raya_doble", foreground="#1a3b5d")
        self._texto.tag_configure("raya_simple", foreground="#9aa5b1")
        self._texto.tag_configure("titulo_seccion", font=("Consolas", 10, "bold"), foreground="#1a3b5d")
        self._texto.tag_configure("subseccion", font=("Consolas", 10, "bold"), foreground="#33475b")
        self._texto.tag_configure("zona_nombre", font=("Consolas", 10, "bold"))
        self._texto.tag_configure("cita", foreground="#a15c00")

        self._set_resultado(
            "Completá los datos y apretá \"Calcular\" para ver el reporte y la memoria de cálculo acá."
        )

    # -- vistas en vivo --------------------------------------------------------

    def _conectar_vista_en_vivo(self) -> None:
        for clave in _CAMPOS_CALCULO:
            self._vars[clave].trace_add("write", lambda *_args: self._programar_redibujado())
        for var in (self._var_direccion_vista, self._var_gcpi_vista, self._var_techo_vista):
            var.trace_add("write", lambda *_args: self._programar_redibujado())

    def _programar_redibujado(self) -> None:
        if self._id_redibujado_pendiente is not None:
            self.after_cancel(self._id_redibujado_pendiente)
        self._id_redibujado_pendiente = self.after(_RETARDO_REDIBUJADO_MS, self._actualizar_todo)

    @staticmethod
    def _leer_float_o_none(texto: str) -> float | None:
        texto = texto.strip().replace(",", ".")
        try:
            return float(texto)
        except ValueError:
            return None

    def _actualizar_todo(self) -> None:
        """Redibuja la vista geométrica y el esquema de presiones con
        los valores actuales del formulario, sin esperar al botón
        "Calcular" (que sigue generando el reporte de texto
        completo). Ante datos incompletos o inválidos, deja el último
        dibujo consistente o un aviso -- no debería lanzar una
        excepción a la interfaz: los errores esperables de datos
        inválidos se convierten en ``ErrorEntrada`` (ver
        ``calcular_resultados``/``_armar_args``) y cualquier otra
        excepción inesperada se atrapa igual como defensa en
        profundidad (se registra en stderr, no se propaga)."""

        self._id_redibujado_pendiente = None

        valores_geo = {clave: self._leer_float_o_none(self._vars[clave].get()) for clave in _CAMPOS_GEOMETRICOS}
        geo = None
        if all(v is not None for v in valores_geo.values()):
            geo = visual_edificio.geometria_valida(
                valores_geo["cumbrera"], valores_geo["normal_cumbrera"], valores_geo["altura"], valores_geo["theta"]
            )
        visual_edificio.dibujar(self._figura_vista, geo)
        self._canvas_vista.draw_idle()

        try:
            args = self._armar_args()
            self._ultimo_resultado = calcular_resultados(args)
        except ErrorEntrada:
            self._ultimo_resultado = None
        except Exception:
            # No debería pasar (ver docstring), pero es defensa en
            # profundidad: este callback se dispara en cada tecla vía
            # after(), así que un bug inesperado acá no debe romper
            # la interfaz -- se registra en stderr para poder
            # diagnosticarlo y se deja el mismo estado "sin resultado"
            # que ante un ErrorEntrada normal.
            print("Error inesperado en _actualizar_todo:", file=sys.stderr)
            traceback.print_exc()
            logger.exception("Error inesperado en _actualizar_todo")
            self._ultimo_resultado = None

        direccion = _DIRECCIONES_VISTA[self._var_direccion_vista.get()]
        zonas = self._ultimo_resultado.resultados[direccion] if self._ultimo_resultado is not None else None
        visual_edificio.dibujar_esquema_presiones(
            self._figura_presiones,
            geo,
            zonas,
            direccion,
            self._var_gcpi_vista.get() == "GCpi+",
            self._var_techo_vista.get() == "Succión",
        )
        self._canvas_presiones.draw_idle()

    # -- lógica ------------------------------------------------------------

    def _on_clasificacion_cambiada(self) -> None:
        requiere_abertura = self._vars["clasificacion"].get() in _CLASIFICACIONES_CON_ABERTURA
        estado = "normal" if requiere_abertura else "disabled"
        self._entry_altura_abertura.config(state=estado)
        if not requiere_abertura:
            self._vars["altura_abertura"].set("")

    def _restablecer(self) -> None:
        defecto = {
            "cumbrera": "40",
            "normal_cumbrera": "20",
            "altura": "8",
            "theta": "15",
            "v": "45",
            "exposicion": "C",
            "clasificacion": "cerrado",
            "kzt": "1.0",
            "altitud": "0",
            "altura_abertura": "",
            "g": "",
            "ciudad": "(Personalizado)",
            "categoria_riesgo": "II",
        }
        for clave, valor in defecto.items():
            self._vars[clave].set(valor)
        self._on_clasificacion_cambiada()
        self._set_resultado("Completá los datos y apretá \"Calcular\" para ver el reporte acá.")

    def _leer_float(self, clave: str, etiqueta: str) -> float:
        texto = self._vars[clave].get().strip().replace(",", ".")
        try:
            return float(texto)
        except ValueError:
            raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None

    def _leer_float_opcional(self, clave: str, etiqueta: str) -> float | None:
        texto = self._vars[clave].get().strip().replace(",", ".")
        if texto == "":
            return None
        try:
            return float(texto)
        except ValueError:
            raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None

    def _armar_args(self) -> argparse.Namespace:
        """Lee el formulario y arma el ``argparse.Namespace`` que
        espera el pipeline. Levanta ``ErrorEntrada`` ante cualquier
        dato faltante o inválido -- usada tanto por ``_calcular``
        (que muestra el error en un diálogo) como por
        ``_actualizar_todo`` (que lo ignora en silencio mientras el
        usuario sigue escribiendo)."""

        clasificacion = self._vars["clasificacion"].get()
        altura_abertura = None
        if clasificacion in _CLASIFICACIONES_CON_ABERTURA:
            altura_abertura = self._leer_float_opcional("altura_abertura", "Altura de la abertura más alta")
            if altura_abertura is None:
                raise ErrorEntrada("Esta clasificación necesita la altura de la abertura más alta (Art. 2.4.1).")

        return argparse.Namespace(
            cumbrera=self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
            altura=self._leer_float("altura", "Altura media de cubierta"),
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self._vars["exposicion"].get(),
            clasificacion=clasificacion,
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            altura_abertura=altura_abertura,
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
        )

    def _calcular(self) -> None:
        try:
            args = self._armar_args()
        except ErrorEntrada as exc:
            messagebox.showerror("Datos inválidos", str(exc))
            return

        try:
            reporte = generar_reporte(args)
        except ErrorEntrada as exc:
            mensaje = str(exc)
            if exc.sugerencia:
                mensaje += "\n\n" + exc.sugerencia
            messagebox.showerror("Error de cálculo", mensaje)
            return

        self._set_resultado(reporte)

    def _exportar_pdf(self) -> None:
        try:
            args = self._armar_args()
            resultado = calcular_resultados(args)
        except ErrorEntrada as exc:
            mensaje = str(exc)
            if exc.sugerencia:
                mensaje += "\n\n" + exc.sugerencia
            messagebox.showerror("No se puede exportar", mensaje)
            return

        ruta = filedialog.asksaveasfilename(
            title="Exportar memoria de cálculo",
            defaultextension=".pdf",
            filetypes=[("Documento PDF", "*.pdf")],
            initialfile=f"memoria_calculo_edificio_{date.today().isoformat()}.pdf",
        )
        if not ruta:
            return

        direccion = _DIRECCIONES_VISTA[self._var_direccion_vista.get()]
        try:
            memoria_pdf.generar_memoria_pdf(
                ruta,
                args,
                resultado,
                direccion,
                self._var_gcpi_vista.get() == "GCpi+",
                self._var_techo_vista.get() == "Succión",
            )
        except OSError as exc:
            messagebox.showerror("No se pudo guardar el PDF", str(exc))
            return

        messagebox.showinfo("Memoria exportada", f"Se guardó la memoria de cálculo en:\n{ruta}")

    def _set_resultado(self, texto: str) -> None:
        """Vuelca el reporte en la pestaña de texto, resaltando
        títulos de sección, subsecciones, nombres de zona y citas
        normativas ([Art. ...] / [Fig. ...]) con tags de tkinter --
        para que se lea como una memoria de cálculo y no como un
        volcado de datos sin jerarquía."""

        self._texto.config(state="normal")
        self._texto.delete("1.0", tk.END)
        self._texto.insert("1.0", texto)

        total_lineas = int(self._texto.index("end-1c").split(".")[0])
        for n in range(1, total_lineas + 1):
            linea = self._texto.get(f"{n}.0", f"{n}.end")
            despojada = linea.strip()
            if despojada and set(despojada) == {"═"}:
                self._texto.tag_add("raya_doble", f"{n}.0", f"{n}.end")
            elif despojada and set(despojada) == {"─"}:
                self._texto.tag_add("raya_simple", f"{n}.0", f"{n}.end")
            elif despojada.startswith("MEMORIA DE CÁLCULO"):
                self._texto.tag_add("titulo_principal", f"{n}.0", f"{n}.end")
            elif _PATRON_SECCION.match(linea):
                self._texto.tag_add("titulo_seccion", f"{n}.0", f"{n}.end")
            elif _PATRON_SUBSECCION.match(linea):
                self._texto.tag_add("subseccion", f"{n}.0", f"{n}.end")
            elif _PATRON_ZONA.match(linea):
                self._texto.tag_add("zona_nombre", f"{n}.0", f"{n}.end")
            for m in _PATRON_CITA.finditer(linea):
                self._texto.tag_add("cita", f"{n}.{m.start()}", f"{n}.{m.end()}")

        self._texto.config(state="disabled")


def main() -> int:
    app = VentanaPrincipal()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
