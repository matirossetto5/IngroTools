"""
Interfaz grafica de escritorio de Ingrohydra.

Version 0.1: calculo de canaletas / canales abiertos (rectangular,
trapezoidal y circular) con aporte pluvial y verificacion por Manning.

Layout coherente con la familia Ingro (IngroWind): panel de datos a la
izquierda y un Notebook de resultados a la derecha.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from ingrohydra.core import lluvia
from ingrohydra.core import cubierta as cub_mod
from ingrohydra.core import bajante as baj_core
from ingrohydra.procedimientos import canales
from ingrohydra.procedimientos import bajantes as proc_baj
from ingrohydra.reporte import memoria as rep
from ingrohydra.reporte import memoria_bajantes as rep_baj
from ingrohydra.reporte import word
from ingrohydra.datos import manning as datos_manning
from ingrohydra.datos import intensidad_lluvia as datos_lluvia
from gui.diagrama import DiagramaCanal, DiagramaCaptacion
from gui import widgets, memoria_view
from gui.panel_conductales import PanelConductales


# Cada caso: (lista de campos de geometria, funcion de calculo del canal).
# campo = (key, etiqueta, valor_por_defecto)
MODO_AREA_DIRECTA = "Area directa"
MODO_AREA_FALDON = "Medidas de faldon"
MODOS_AREA = (MODO_AREA_DIRECTA, MODO_AREA_FALDON)

# Opcion del combo de material que habilita la edicion manual de Manning n.
MATERIAL_PERSONALIZADO = "Personalizado"


GEOMETRIA_CASOS = {
    # Rectangular: el tirante NO se ingresa; es la altura de la pared mas baja
    # (la canaleta nunca trabaja a seccion llena: la seguridad la da el factor
    # de capacidad). Se ingresan las paredes y las pestanas de fijacion.
    "Canal rectangular": [
        ("base", "Base b [m]", "0.48"),
        ("altura_izq", "Altura pared izq [m]", "0.10"),
        ("altura_der", "Altura pared der [m]", "0.10"),
        ("pestana_izq", "Pestana fijacion izq [m]", "0.03"),
        ("pestana_der", "Pestana fijacion der [m]", "0.03"),
    ],
    # Trapezoidal: el tirante NO se ingresa (misma logica que el rectangular).
    # Se ingresan la base, el ancho superior T (medido al borde, a la altura
    # total del canal) y la altura del canal. El talud se deriva de la
    # geometria total: Z = ((T - b) / 2) / altura, y el tirante de diseno es
    # y = factor * altura (el resto es revancha).
    "Canal trapezoidal": [
        ("base", "Base b [m]", "0.39"),
        ("ancho_superior", "Ancho superior T [m]", "0.45"),
        ("altura", "Altura del canal [m]", "0.10"),
    ],
    "Canal circular": [
        ("diametro", "Diametro D [m]", "0.20"),
        ("grado", "Grado de llenado y/D", "0.75"),
    ],
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Ingrohydra - Instalaciones pluviales e hidraulicas")
        self.geometry("1120x760")
        self.minsize(1000, 680)
        self._ultimo = None      # (ResultadoCanal, AportePluvial|None, n_tramos)
        self.geo_vars = {}
        self._construir()

    # ------------------------------------------------------------------ UI
    def _construir(self):
        cont = ttk.Frame(self, padding=10)
        cont.pack(fill="both", expand=True)
        izq = ttk.Frame(cont)
        izq.pack(side="left", fill="y", padx=(0, 10))

        fp = ttk.LabelFrame(izq, text="Identificacion (opcional)", padding=8)
        fp.pack(fill="x", pady=4)
        self.var_obra = widgets.campo(fp, "Obra / Proyecto", "")
        self.var_comit = widgets.campo(fp, "Comitente", "")
        self.var_autor = widgets.campo(fp, "Profesional", "")

        f1 = ttk.LabelFrame(izq, text="Aporte pluvial", padding=8)
        f1.pack(fill="x", pady=4)
        # Localidad: combo buscable (se puede tipear para filtrar). Al elegir
        # una, la intensidad I toma su valor de diseno tabulado (T=10 anos,
        # duracion 10 min) y el campo queda de solo lectura. Con
        # "Personalizado" se habilita la carga manual.
        self.var_loc, self.combo_loc = widgets.combo_buscable(
            f1, "Localidad",
            datos_lluvia.localidades() + [datos_lluvia.LOCALIDAD_PERSONALIZADA],
            datos_lluvia.LOCALIDAD_PERSONALIZADA)
        self.var_loc.trace_add("write", lambda *_: self._sync_intensidad())
        self.var_I, self.entry_I = widgets.campo(f1, "Intensidad I [mm/h]", "200",
                                                 return_entry=True)
        self.var_coef = widgets.campo(f1, "Coef. escurrimiento C", "1.0")
        for v in (self.var_I, self.var_coef):
            v.trace_add("write", lambda *_: self._actualizar_vivo())

        fila = ttk.Frame(f1); fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Definir area por", width=24).pack(side="left")
        self.var_modo_area = tk.StringVar(value=MODO_AREA_DIRECTA)
        cbm = ttk.Combobox(fila, textvariable=self.var_modo_area,
                           values=MODOS_AREA, width=16, state="readonly")
        cbm.pack(side="right")
        cbm.bind("<<ComboboxSelected>>", lambda e: self._refrescar_area())
        # Vars del area (se crean/recrean segun el modo elegido).
        self.var_area = self.var_largo = self.var_ancho = self.var_tramos = None
        self.area_frame = ttk.Frame(f1)
        self.area_frame.pack(fill="x")

        f2 = ttk.LabelFrame(izq, text="Tipo de canal", padding=8)
        f2.pack(fill="x", pady=4)
        fila = ttk.Frame(f2); fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Seccion", width=18).pack(side="left")
        self.var_tipo = tk.StringVar(value=list(GEOMETRIA_CASOS)[0])
        cb = ttk.Combobox(fila, textvariable=self.var_tipo,
                          values=list(GEOMETRIA_CASOS), width=20, state="readonly")
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self._refrescar_geometria())

        self.geo_frame = ttk.LabelFrame(izq, text="Geometria de la seccion", padding=8)
        self.geo_frame.pack(fill="x", pady=4)

        f3 = ttk.LabelFrame(izq, text="Parametros hidraulicos (Manning)", padding=8)
        f3.pack(fill="x", pady=4)
        self.var_S = widgets.campo(f3, "Pendiente S [m/m]", "0.005")
        # "Personalizado" habilita la edicion manual de n; con cualquier otro
        # material n queda fijo (solo lectura) al valor tabulado del material.
        self.var_mat = widgets.combo(
            f3, "Material", datos_manning.materiales() + [MATERIAL_PERSONALIZADO],
            "Metal galvanizado")
        self.var_mat.trace_add("write", lambda *_: self._sync_n())
        self.var_n, self.entry_n = widgets.campo(f3, "Manning n", "0.016",
                                                 return_entry=True)
        # Capacidad util en %: 50% => la canaleta usa la mitad de su capacidad
        # maxima (factor de seguridad = 2). 100% = sin reduccion. El campo se
        # dibuja dentro de "Geometria de la seccion" (ver _refrescar_geometria),
        # porque en rectangular y trapezoidal define el tirante de diseno.
        self.var_factor = tk.StringVar(value="50")
        self.var_factor.trace_add("write", lambda *_: self._actualizar_vivo())
        for v in (self.var_S, self.var_n):
            v.trace_add("write", lambda *_: self._actualizar_vivo())

        # Bajantes verticales: se dimensionan por flujo anular (Wyly-Eaton).
        # El factor de llenado f = a/A se carga a mano; abajo se listan los
        # valores recomendados por la norma (fuente unica en baj_core).
        f4 = ttk.LabelFrame(izq, text="Bajantes pluviales", padding=8)
        f4.pack(fill="x", pady=4)
        self.var_llenado = widgets.campo(
            f4, "Factor de llenado f", f"{baj_core.FACTOR_LLENADO_DEFECTO:g}")
        self.var_llenado.trace_add("write", lambda *_: self._actualizar_vivo())
        recos = "\n".join(f"•  f = {v:g}   {t}"
                          for v, t in baj_core.FACTORES_RECOMENDADOS)
        ttk.Label(f4, text=recos, foreground="#6b5a1e", justify="left",
                  wraplength=250, font=("Segoe UI", 8, "italic")).pack(
                      fill="x", pady=(2, 0))

        ttk.Button(izq, text="CALCULAR CANAL", command=self._calcular).pack(
            fill="x", pady=(8, 2))
        ttk.Separator(izq).pack(fill="x", pady=6)
        ttk.Button(izq, text="Exportar memoria (.txt)",
                   command=self._exportar_txt).pack(fill="x", pady=2)
        ttk.Button(izq, text="Exportar memoria (Word .docx)",
                   command=self._exportar_docx).pack(fill="x", pady=2)

        # --- Panel derecho: Notebook ---
        nb = ttk.Notebook(cont)
        nb.pack(side="right", fill="both", expand=True)

        # Pestana 1: esquemas en vivo (captacion + seccion)
        tab_esq = ttk.Frame(nb, padding=6)
        nb.add(tab_esq, text="Esquema")
        panes = ttk.PanedWindow(tab_esq, orient="vertical")
        panes.pack(fill="both", expand=True)
        self.captacion = DiagramaCaptacion(panes, height=250)
        self.diagrama = DiagramaCanal(panes, height=320)
        panes.add(self.captacion, weight=2)
        panes.add(self.diagrama, weight=3)
        self.info = ttk.Label(tab_esq, anchor="center", font=("Consolas", 10),
                              foreground="#1a4d7a")
        self.info.pack(fill="x", pady=(6, 0))

        # Pestana 2: memoria de calculo en texto
        tab_mem = ttk.Frame(nb, padding=6)
        nb.add(tab_mem, text="Memoria de calculo")
        self.txt = memoria_view.texto(tab_mem)

        # Pestana 3: bajantes (tabla por tramo en vivo + memoria de calculo)
        tab_baj = ttk.Frame(nb, padding=6)
        nb.add(tab_baj, text="Bajantes")
        panes_b = ttk.PanedWindow(tab_baj, orient="vertical")
        panes_b.pack(fill="both", expand=True)
        self.tabla_baj = widgets.tabla_bajantes(panes_b)
        mem_b = ttk.Frame(panes_b)
        self.txt_baj = memoria_view.texto(mem_b)
        panes_b.add(self.tabla_baj.master, weight=1)
        panes_b.add(mem_b, weight=2)

        # Pestana 4: red de conductales (panel autonomo)
        self.panel_cond = PanelConductales(nb, identificacion=self._ident_dict)
        nb.add(self.panel_cond, text="Conductales")

        self._sync_n()          # aplica el estado inicial del campo Manning n
        self._sync_intensidad()  # estado inicial del campo Intensidad I
        self._refrescar_area()
        self._refrescar_geometria()

    # --------------------------------------------------------- helpers UI
    def _ident_dict(self):
        """Identificacion (Obra/Comitente/Profesional) para las memorias."""
        return {"Obra": self.var_obra.get(),
                "Comitente": self.var_comit.get(),
                "Profesional": self.var_autor.get()}

    def _refrescar_area(self):
        """(Re)construye los campos del area segun el modo elegido."""
        for w in self.area_frame.winfo_children():
            w.destroy()
        self.var_area = self.var_largo = self.var_ancho = self.var_tramos = None

        if self.var_modo_area.get() == MODO_AREA_FALDON:
            self.var_largo = widgets.campo(self.area_frame, "Largo de faldon [m]", "20")
            self.var_ancho = widgets.campo(self.area_frame, "Ancho de faldon [m]", "8")
            self.var_tramos = widgets.campo(self.area_frame, "Numero de tramos", "2")
            watched = (self.var_largo, self.var_ancho, self.var_tramos)
        else:
            # Area directa: se ingresa lo que descarga en la canaleta (sin tramos).
            self.var_area = widgets.campo(self.area_frame,
                                          "Area de influencia A [m2]", "304")
            watched = (self.var_area,)

        for v in watched:
            v.trace_add("write", lambda *_: self._actualizar_vivo())
        self._actualizar_vivo()

    def _refrescar_geometria(self):
        for w in self.geo_frame.winfo_children():
            w.destroy()
        self.geo_vars = {}
        for key, etiqueta, default in GEOMETRIA_CASOS[self.var_tipo.get()]:
            var = widgets.campo(self.geo_frame, etiqueta, default)
            var.trace_add("write", lambda *_: self._actualizar_vivo())
            self.geo_vars[key] = var
        # El factor de capacidad es parte de la geometria de diseno: en
        # rectangular y trapezoidal fija el tirante (y = factor * altura); en
        # circular actua como multiplicador de Q. Reutiliza la var persistente.
        fila = ttk.Frame(self.geo_frame); fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Factor de capacidad [%]", width=24).pack(side="left")
        ttk.Entry(fila, textvariable=self.var_factor, width=14).pack(side="right")
        # Lectura de valores derivados (p. ej. el talud Z del trapezoidal).
        self.geo_info = ttk.Label(self.geo_frame, foreground="#1a4d7a",
                                  font=("Segoe UI", 9, "italic"))
        self.geo_info.pack(fill="x", pady=(4, 0))
        self._actualizar_vivo()

    def _leer_geometria(self):
        """Lee tipo + medidas actuales. Devuelve (tipo, dict) o (tipo, None)."""
        tipo = self.var_tipo.get()
        try:
            params = {k: float(v.get()) for k, v in self.geo_vars.items()}
        except ValueError:
            return tipo, None
        return tipo, params

    def _leer_factor(self):
        """Factor de capacidad como fraccion (el campo se ingresa en %)."""
        return float(self.var_factor.get()) / 100.0

    def _leer_llenado(self):
        """Factor de llenado f = a/A de la bajante (o None si es invalido)."""
        try:
            f = float(self.var_llenado.get())
        except (ValueError, AttributeError):
            return None
        return f if 0 < f <= 1 else None

    def _calcular_bajantes(self, ap, n_tramos):
        """Dimensiona la bajante de cada tramo. Devuelve (resultados, f).

        Cada tramo (bajada) evacua el caudal por tramo (aporte total / n_tramos).
        Devuelve (None, f) si falta el aporte o el factor de llenado es invalido.
        """
        f = self._leer_llenado()
        if ap is None or f is None:
            return None, f
        q_tramo = ap.caudal_m3s / n_tramos
        if q_tramo <= 0:
            return None, f
        aportes = [(str(i + 1), q_tramo) for i in range(n_tramos)]
        try:
            return proc_baj.dimensionar_tramos(aportes, factor_llenado=f), f
        except ValueError:
            return None, f

    def _actualizar_bajantes(self, ap, n_tramos):
        """Refresca la tabla de bajantes por tramo en vivo."""
        if not hasattr(self, "tabla_baj"):
            return
        for it in self.tabla_baj.get_children():
            self.tabla_baj.delete(it)
        resultados, _ = self._calcular_bajantes(ap, n_tramos)
        if not resultados:
            return
        for r in resultados:
            tag = "ok" if r.verifica else "nok"
            self.tabla_baj.insert(
                "", "end", tags=(tag,),
                values=(r.tramo,
                        f"{r.detalle['aporte_ls']:.2f}",
                        f"Ø{r.nominal}",
                        f"{r.detalle['capacidad_ls']:.2f}",
                        f"{r.eficiencia:.2f}",
                        "OK" if r.verifica else "NO"))

    def _construir_canal(self, tipo, g, S, n, factor):
        if tipo == "Canal rectangular":
            # La altura de la pared es la profundidad total disponible. El factor
            # de capacidad fija hasta que fraccion de esa altura llega el agua en
            # diseno: tirante = factor * altura_pared_menor. El resto es revancha.
            # Q se calcula a ese tirante (NO se vuelve a multiplicar por factor).
            altura_menor = min(g["altura_izq"], g["altura_der"])
            tirante = factor * altura_menor
            res = canales.rectangular(
                g["base"], tirante, S, n, factor=1.0,
                altura_izq=g["altura_izq"], altura_der=g["altura_der"],
                pestana_izq=g.get("pestana_izq", 0.0),
                pestana_der=g.get("pestana_der", 0.0))
            res.detalle["factor_capacidad"] = factor
            return res
        if tipo == "Canal trapezoidal":
            # Misma logica que el rectangular: la altura es la profundidad total
            # y el factor fija el tirante de diseno (y = factor * altura). El
            # talud Z se deriva de la geometria total del canal (a la altura
            # completa), no del tirante: Z = ((T - b) / 2) / altura. Q se calcula
            # a ese tirante (NO se vuelve a multiplicar por factor).
            altura = g["altura"]
            talud = ((g["ancho_superior"] - g["base"]) / 2) / altura if altura else 0.0
            tirante = factor * altura
            res = canales.trapezoidal(g["base"], tirante, talud, S, n, factor=1.0)
            # El nucleo guarda en 'ancho_superior' el ancho a nivel de agua
            # (b + 2*Z*y). Para la memoria distinguimos ese del ancho superior
            # total del canal (el que se ingresa, medido a la altura completa).
            res.detalle["ancho_a_agua"] = res.detalle["ancho_superior"]
            res.detalle["ancho_superior"] = g["ancho_superior"]
            res.detalle["factor_capacidad"] = factor
            res.detalle["altura"] = altura
            return res
        return canales.circular(g["diametro"], g["grado"], S, n, factor=factor)

    def _geometria_dibujo(self, tipo, g):
        """Adapta los datos ingresados a lo que espera el diagrama.

        El diagrama dibuja la seccion con el tirante y el talud, que aqui se
        derivan de las medidas cargadas (pared mas baja / ancho superior).
        """
        d = dict(g)
        try:
            if tipo == "Canal rectangular":
                d["tirante"] = self._leer_factor() * min(g["altura_izq"],
                                                         g["altura_der"])
            elif tipo == "Canal trapezoidal":
                H = g["altura"]
                d["talud"] = ((g["ancho_superior"] - g["base"]) / 2) / H if H else 0.0
                d["tirante"] = self._leer_factor() * H
        except (KeyError, ValueError, ZeroDivisionError):
            pass          # g parcial (campos en reconstruccion): el diagrama lo maneja
        return d

    def _leer_aporte(self):
        """Aporte pluvial actual segun el modo de area.

        Devuelve (AportePluvial|None, n_tramos, Cubierta|None). En 'Area
        directa' se ingresa el area que descarga en la canaleta, sin tramos
        (n_tramos = 1). En 'Medidas de faldon' el area = largo x ancho y se
        reparte en n_tramos (una bajada por tramo).
        """
        try:
            if not self.var_I.get().strip():
                return None, 1, None
            I = float(self.var_I.get())
            C = float(self.var_coef.get())
        except (ValueError, ZeroDivisionError):
            return None, 1, None

        if self.var_modo_area.get() == MODO_AREA_FALDON:
            try:
                if not (self.var_largo.get().strip() and self.var_ancho.get().strip()):
                    return None, 1, None
                cub = cub_mod.cubierta(
                    float(self.var_largo.get()),
                    float(self.var_ancho.get()),
                    max(int(float(self.var_tramos.get() or 1)), 1))
                ap = lluvia.aporte(I, cub.area_faldon, coef_escurrimiento=C)
            except (ValueError, ZeroDivisionError, AttributeError):
                return None, 1, None
            return ap, cub.n_tramos, cub

        try:
            if not self.var_area.get().strip():
                return None, 1, None
            ap = lluvia.aporte(I, float(self.var_area.get()), coef_escurrimiento=C)
        except (ValueError, ZeroDivisionError, AttributeError):
            return None, 1, None
        return ap, 1, None

    def _subtitulo_captacion(self, cub):
        """Descripcion corta de la cubierta para el esquema (o None)."""
        if cub is None:
            return None
        return (f"Faldon {cub.largo_faldon:.1f} x {cub.ancho_faldon:.1f} m "
                f"= {cub.area_faldon:.1f} m2  -  {cub.n_tramos} bajada(s)")

    def _actualizar_vivo(self):
        """Redibuja ambos esquemas y la tira de resultados al tipear."""
        tipo, g = self._leer_geometria()
        if g is None:
            return
        self._mostrar_derivados(tipo, g)
        # Capacidad del canal
        res = None
        try:
            res = self._construir_canal(tipo, g, float(self.var_S.get()),
                                        float(self.var_n.get()),
                                        self._leer_factor())
        except (ValueError, ZeroDivisionError, KeyError):
            pass

        # Aporte pluvial y verificacion por tramo
        ap, n_tramos, cub = self._leer_aporte()
        q_tramo = ap.caudal_m3s / n_tramos if ap else None
        verifica = None
        if res is not None and q_tramo is not None:
            verifica = res.caudal >= q_tramo

        # Bajantes por tramo (dependen solo del aporte, no del canal)
        self._actualizar_bajantes(ap, n_tramos)

        # Dibujos
        self.diagrama.mostrar(tipo, self._geometria_dibujo(tipo, g),
                              verifica=verifica)
        if ap is not None:
            self.captacion.mostrar(ap.area_m2, ap.intensidad_mmh, n_tramos,
                                   ap.caudal_lmin / 60.0, (q_tramo or 0) * 1000,
                                   verifica=verifica,
                                   subtitulo=self._subtitulo_captacion(cub))
        else:
            self.captacion.limpiar()

        # Tira de resultados
        if res is None:
            self.info.config(text="", foreground="#1a4d7a")
            return
        estado = ""
        color = "#1a4d7a"
        if verifica is not None:
            estado = "   ->  VERIFICA" if verifica else "   ->  NO VERIFICA"
            color = "#2e7d32" if verifica else "#c0392b"
        self.info.config(
            foreground=color,
            text=(f"A = {res.area:.4f} m2   R = {res.radio_hidraulico:.4f} m   "
                  f"V = {res.velocidad:.3f} m/s   "
                  f"Q = {res.caudal * 1000:.1f} l/s{estado}"))

    def _mostrar_derivados(self, tipo, g):
        """Muestra valores calculados a partir de las medidas ingresadas."""
        if not hasattr(self, "geo_info"):
            return
        texto = ""
        try:
            if tipo == "Canal trapezoidal":
                H = g["altura"]
                if H > 0:
                    factor = self._leer_factor()
                    Z = ((g["ancho_superior"] - g["base"]) / 2) / H
                    y = factor * H
                    texto = (f"Talud Z = {Z:.3f} (H:1V)   |   "
                             f"tirante de diseno y = {y:.3f} m "
                             f"= {factor * 100:.0f}% de {H:.3f} m "
                             f"(revancha {H - y:.3f} m)")
                    if Z < 0:
                        texto += "   ->  el ancho superior debe ser >= base"
            elif tipo == "Canal rectangular":
                factor = self._leer_factor()
                Hmin = min(g["altura_izq"], g["altura_der"])
                y = factor * Hmin
                texto = (f"Tirante de diseno  y = {y:.3f} m  "
                         f"= {factor * 100:.0f}% de {Hmin:.3f} m  "
                         f"(revancha {Hmin - y:.3f} m)")
        except (KeyError, ValueError, ZeroDivisionError):
            return          # g parcial durante la reconstruccion de campos
        try:
            self.geo_info.config(text=texto)
        except tk.TclError:
            pass            # etiqueta destruida (cambio de seccion en curso)

    def _sync_n(self):
        """Fija el Manning n segun el material y bloquea/edita el campo.

        Con un material concreto, n toma su valor tabulado y queda de solo
        lectura. Con "Personalizado" se habilita la edicion manual.
        """
        mat = self.var_mat.get()
        if mat == MATERIAL_PERSONALIZADO:
            self.entry_n.config(state="normal")
            return
        try:
            n = datos_manning.coeficiente(mat)
        except KeyError:
            return
        self.entry_n.config(state="normal")   # habilitar para poder escribir
        self.var_n.set(f"{n:.3f}")
        self.entry_n.config(state="readonly")  # y volver a bloquear

    def _sync_intensidad(self):
        """Fija la intensidad I segun la localidad y bloquea/edita el campo.

        Con una localidad concreta, I toma su valor de diseno tabulado (T=10
        anos, duracion 10 min, extremo superior del rango) y queda de solo
        lectura. Con "Personalizado" se habilita la carga manual.
        """
        loc = self.var_loc.get()
        if loc == datos_lluvia.LOCALIDAD_PERSONALIZADA:
            self.entry_I.config(state="normal")
            return
        try:
            I = datos_lluvia.valor_diseno(loc)
        except KeyError:
            return
        self.entry_I.config(state="normal")    # habilitar para poder escribir
        self.var_I.set(f"{I:g}")
        self.entry_I.config(state="readonly")  # y volver a bloquear
        self._actualizar_vivo()

    # ------------------------------------------------------------- calculo
    def _calcular(self):
        try:
            S = float(self.var_S.get())
            n = float(self.var_n.get())
            factor = self._leer_factor()
            g = {k: float(v.get()) for k, v in self.geo_vars.items()}

            tipo = self.var_tipo.get()
            res = self._construir_canal(tipo, g, S, n, factor)

            ap, n_tramos, cub = self._leer_aporte()

            ident = self._ident_dict()
            # La localidad se cita en la memoria solo si es una localidad real
            # de la tabla (con "Personalizado" o texto parcial de busqueda, la
            # intensidad se toma como cargada a mano, sin fuente).
            loc = self.var_loc.get()
            if loc not in datos_lluvia.localidades():
                loc = None
            segmentos = rep.memoria_segmentos(
                res, aporte=ap, n_tramos=n_tramos, cubierta=cub,
                identificacion=ident, localidad=loc)
            self._ultimo = (res, ap, n_tramos)
            # Se guardan los segmentos (para Word) y el texto plano equivalente
            # (para .txt; los Canvas embebidos no se leen de vuelta del widget).
            self._seg_canal = segmentos
            self._memoria_txt = rep.memoria_canal(
                res, aporte=ap, n_tramos=n_tramos, cubierta=cub,
                identificacion=ident, localidad=loc)
            memoria_view.render_memoria(self.txt, segmentos)
            self._calcular_memoria_bajantes(ap, n_tramos, ident)
        except Exception as e:
            messagebox.showerror("Error de calculo", str(e))

    def _calcular_memoria_bajantes(self, ap, n_tramos, ident):
        """Arma y dibuja la memoria de bajantes, y guarda su texto plano."""
        resultados, f = self._calcular_bajantes(ap, n_tramos)
        if not resultados:
            memoria_view.render_memoria(self.txt_baj, [])
            self._seg_baj = []
            self._memoria_baj_txt = ""
            return
        segmentos = rep_baj.memoria_bajantes_segmentos(
            resultados, factor_llenado=f, identificacion=ident)
        memoria_view.render_memoria(self.txt_baj, segmentos)
        self._seg_baj = segmentos
        self._memoria_baj_txt = rep_baj.memoria_bajantes(
            resultados, factor_llenado=f, identificacion=ident)

    def _exportar_txt(self):
        contenido = getattr(self, "_memoria_txt", "").strip()
        cond = getattr(self.panel_cond, "memoria_txt", "").strip()
        if not contenido and not cond:
            messagebox.showinfo("Sin datos", "Primero ejecute un calculo.")
            return
        partes = [p for p in (contenido,
                              getattr(self, "_memoria_baj_txt", "").strip(),
                              cond) if p]
        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Texto", "*.txt")],
            initialfile="memoria_ingrohydra.txt")
        if not ruta:
            return
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("\n\n\n".join(partes))
        messagebox.showinfo("Exportado", f"Memoria guardada en:\n{ruta}")

    def _exportar_docx(self):
        """Exporta las memorias calculadas a un unico documento Word."""
        if not word.DISPONIBLE:
            messagebox.showwarning(
                "Falta python-docx",
                "La exportacion a Word requiere el paquete 'python-docx'.\n"
                "Instalar con:  pip install python-docx")
            return
        memorias = []
        if getattr(self, "_seg_canal", None):
            memorias.append(("Canal", self._seg_canal))
        if getattr(self, "_seg_baj", None):
            memorias.append(("Bajantes", self._seg_baj))
        seg_cond = getattr(self.panel_cond, "memoria_segmentos", None)
        if seg_cond:
            memorias.append(("Conductales", seg_cond))
        if not memorias:
            messagebox.showinfo("Sin datos", "Primero ejecute un calculo.")
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word", "*.docx")],
            initialfile="memoria_ingrohydra.docx")
        if not ruta:
            return
        try:
            word.exportar(memorias, ruta)
        except Exception as e:
            messagebox.showerror("Error al exportar", str(e))
            return
        messagebox.showinfo("Exportado", f"Memoria Word guardada en:\n{ruta}")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
