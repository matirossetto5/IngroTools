"""
Panel de la red de conductales pluviales (pestana autonoma).

Encapsula toda la interfaz del modulo de conductales: los datos de la red, la
tabla de resultados por tramo, el resumen de costos y la memoria de calculo.
Se mantiene fuera de `gui.app` para que la ventana principal no crezca con cada
modulo nuevo (un modulo = un panel).

Siguiendo la hoja "Conductuales" de la planilla, la red se arma con parametros
comunes (intensidad, pendiente, n, influencia) repartidos en N tramos iguales;
el diametro de cada tramo puede elegirse automatico (menor comercial que
verifica) o fijarse. La superficie de evacuacion se acumula aguas abajo.
"""

from __future__ import annotations

from tkinter import ttk

from ingrohydra.procedimientos import conductales as proc
from ingrohydra.datos import conductales as datos_cond
from ingrohydra.reporte import memoria_conductales as rep_cond
from gui import widgets, memoria_view, diagrama


DIAMETRO_AUTO = "Automatico"


class PanelConductales(ttk.Frame):
    """Pestana de calculo de la red de conductales."""

    def __init__(self, parent, identificacion=None):
        super().__init__(parent, padding=6)
        # Callable que devuelve el dict de identificacion (Obra/Comitente/...).
        self._identificacion = identificacion or (lambda: None)
        self.memoria_txt = ""       # texto plano de la memoria (para .txt)
        self.memoria_segmentos = []  # segmentos de la memoria (para Word)
        self._construir()

    # ------------------------------------------------------------------ UI
    def _construir(self):
        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)

        izq = ttk.Frame(panes)
        f = ttk.LabelFrame(izq, text="Datos de la red", padding=8)
        f.pack(fill="x")
        self.var_I = widgets.campo(f, "Intensidad I [mm/h]", "100")
        self.var_n = widgets.campo(f, "Manning n", "0.009")
        self.var_S = widgets.campo(f, "Pendiente [%]", "1")
        self.var_ai = widgets.campo(f, "Ancho influencia ai [m]", "15")
        self.var_li = widgets.campo(f, "Largo influencia [m]", "12.948")
        self.var_long = widgets.campo(f, "Longitud por tramo [m]", "7.5")
        self.var_ntr = widgets.campo(f, "Numero de tramos", "8")
        self.var_cota = widgets.campo(f, "Cota inicial invert [m]", "-0.20")
        self.var_cp = widgets.campo(f, "Cota terreno Cp [m]", "0.0")
        self.var_cant = widgets.campo(f, "Conductales en paralelo", "1")
        diametros = [DIAMETRO_AUTO] + [f"{d:g}" for d
                                       in datos_cond.diametros_comerciales()]
        self.var_diam = widgets.combo(f, "Diametro [mm]", diametros,
                                      DIAMETRO_AUTO)

        ttk.Button(izq, text="CALCULAR RED", command=self.calcular).pack(
            fill="x", pady=(8, 4))
        self.resumen = ttk.Label(izq, foreground="#1a4d7a", justify="left",
                                 font=("Segoe UI", 9))
        self.resumen.pack(fill="x", pady=(2, 0))
        panes.add(izq, weight=0)

        # Panel derecho: tabla de tramos arriba y, abajo, un Notebook con el
        # perfil longitudinal (grafico) y la memoria de calculo.
        der = ttk.Frame(panes)
        vpanes = ttk.PanedWindow(der, orient="vertical")
        vpanes.pack(fill="both", expand=True)
        self.tabla = self._tabla(vpanes)
        vpanes.add(self.tabla.master, weight=1)

        nb = ttk.Notebook(vpanes)
        tab_perfil = ttk.Frame(nb)
        self.diagrama = diagrama.DiagramaConductales(tab_perfil)
        self.diagrama.pack(fill="both", expand=True)
        nb.add(tab_perfil, text="Perfil longitudinal")
        tab_mem = ttk.Frame(nb)
        self.txt = memoria_view.texto(tab_mem)
        nb.add(tab_mem, text="Memoria de calculo")
        vpanes.add(nb, weight=3)
        panes.add(der, weight=1)

    def _tabla(self, parent):
        cont = ttk.Frame(parent)
        cols = ("tramo", "sta", "d", "qbi", "v", "qc", "ef", "verif",
                "cf", "tap")
        titulos = {"tramo": "Tramo", "sta": "Sta [m2]", "d": "D [mm]",
                   "qbi": "Qbi [l/s]", "v": "V [m/s]", "qc": "Qc [l/s]",
                   "ef": "Ef", "verif": "Verif", "cf": "Cf [m]",
                   "tap": "Tapada [m]"}
        anchos = {"tramo": 55, "sta": 70, "d": 55, "qbi": 70, "v": 60,
                  "qc": 70, "ef": 50, "verif": 55, "cf": 60, "tap": 70}
        tv = ttk.Treeview(cont, columns=cols, show="headings", height=9)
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

    # -------------------------------------------------------------- calculo
    def _leer_tramos(self):
        """Construye la lista de tramos desde los campos. (tramos, I) o None."""
        try:
            I = float(self.var_I.get())
            n = float(self.var_n.get())
            S = float(self.var_S.get()) / 100.0           # % -> fraccion
            ai = float(self.var_ai.get())
            li = float(self.var_li.get())
            longitud = float(self.var_long.get())
            ntr = max(int(float(self.var_ntr.get())), 1)
            cota = float(self.var_cota.get())
            cp = float(self.var_cp.get())
            cant = max(int(float(self.var_cant.get())), 1)
        except (ValueError, ZeroDivisionError):
            return None

        diam = self.var_diam.get()
        d_mm = None if diam == DIAMETRO_AUTO else float(diam)

        tramos = []
        for i in range(ntr):
            tramos.append(proc.TramoConductal(
                nombre=f"{i + 1}d", longitud=longitud, ancho_influencia=ai,
                largo_influencia=li, diametro_mm=d_mm, pendiente=S, n=n,
                cantidad=cant, cota_proyecto=cp,
                cota_inicial=cota if i == 0 else None))
        return tramos, I

    def calcular(self):
        datos = self._leer_tramos()
        if datos is None:
            self.resumen.config(text="Revisar los datos (valores numericos).",
                                foreground="#c0392b")
            return
        tramos, I = datos
        try:
            resultados = proc.calcular_red(tramos, I)
        except ValueError as e:
            self.resumen.config(text=str(e), foreground="#c0392b")
            return

        self._llenar_tabla(resultados)
        self._mostrar_resumen(resultados)
        self.diagrama.mostrar(resultados, self._datos_comunes(tramos, I))

        ident = self._identificacion()
        segmentos = rep_cond.memoria_conductales_segmentos(
            resultados, I, identificacion=ident)
        memoria_view.render_memoria(self.txt, segmentos)
        self.memoria_segmentos = segmentos
        self.memoria_txt = rep_cond.memoria_conductales(
            resultados, I, identificacion=ident)

    def _datos_comunes(self, tramos, intensidad):
        """Datos ingresados comunes a la red, para el pie del perfil."""
        t0 = tramos[0]
        return {"I": intensidad, "S": t0.pendiente, "n": t0.n,
                "cantidad": t0.cantidad}

    def _llenar_tabla(self, resultados):
        for it in self.tabla.get_children():
            self.tabla.delete(it)
        for r in resultados:
            tag = "ok" if r.verifica else "nok"
            self.tabla.insert(
                "", "end", tags=(tag,),
                values=(r.nombre,
                        f"{r.superficie_acumulada:.1f}",
                        f"{r.diametro_mm:.0f}",
                        f"{r.caudal_evacuar * 1000:.2f}",
                        f"{r.velocidad:.3f}",
                        f"{r.capacidad * 1000:.2f}",
                        f"{r.eficiencia:.2f}",
                        "OK" if r.verifica else "NO",
                        f"{r.cota_final:.3f}",
                        f"{r.tapada:.3f}"))

    def _mostrar_resumen(self, resultados):
        resumen = proc.resumen_costos(resultados)
        lineas = [f"Longitud total: {resumen['longitud_total']:.1f} m",
                  f"Costo total (ref.): $ {resumen['costo_total']:,.2f}"]
        for d, e in resumen["por_diametro"].items():
            costo = "s/precio" if e["precio"] is None else f"$ {e['costo']:,.2f}"
            lineas.append(f"  Ø{d:.0f}: {e['longitud']:.1f} m  ({costo})")
        no_verifica = [r.nombre for r in resultados if not r.verifica]
        color = "#1a4d7a"
        if no_verifica:
            lineas.append("NO verifican: " + ", ".join(no_verifica))
            color = "#c0392b"
        self.resumen.config(text="\n".join(lineas), foreground=color)
