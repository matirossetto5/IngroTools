"""
Dibujos esquematicos del sistema pluvial sobre Canvas de Tkinter.

Dos vistas complementarias, ambas en vivo (se actualizan al tipear) y con
coloreo por verificacion (rojo cuando el canal NO verifica):

  - DiagramaCaptacion : esquema techo -> canaleta (de donde viene el caudal:
    area de influencia, lluvia, tramos y caudal recolectado).
  - DiagramaCanal     : seccion transversal del canal, a escala, con el nivel
    de agua y las dimensiones acotadas.

Tkinter puro, sin dependencias externas.
"""

from __future__ import annotations
import math
import tkinter as tk

from ingrohydra.procedimientos import canales


# Paleta
COLOR_FONDO = "#ffffff"
COLOR_PARED = "#3a4149"       # paredes / contorno (estado normal)
COLOR_AGUA = "#cbe6fb"        # relleno de agua (normal)
COLOR_AGUA_BORDE = "#4a90d9"  # nivel de agua (normal)
COLOR_COTA = "#b04a2f"        # lineas de cota
COLOR_TEXTO = "#222222"
COLOR_AUX = "#9aa3ab"         # lineas auxiliares
COLOR_TECHO = "#e7ddd0"       # plano de techo
COLOR_LLUVIA = "#6fa8dc"      # gotas / flechas de lluvia
COLOR_SUELO = "#ece1c6"       # relleno de terreno (perfil longitudinal)
COLOR_SUELO_BORDE = "#9c8b6b"  # superficie del terreno
COLOR_REGISTRO = "#7a848d"    # bocas de registro / nodos

# Estado de verificacion
COLOR_ALERTA = "#c0392b"      # rojo: no verifica
COLOR_ALERTA_AGUA = "#f4ccc5"
COLOR_OK = "#2e7d32"          # verde: verifica

_PARED = 4


def _colores(verifica):
    """Devuelve (pared, agua, agua_borde) segun el estado de verificacion."""
    if verifica is False:
        return COLOR_ALERTA, COLOR_ALERTA_AGUA, COLOR_ALERTA
    return COLOR_PARED, COLOR_AGUA, COLOR_AGUA_BORDE


# ======================================================================
#  Seccion transversal del canal
# ======================================================================
class DiagramaCanal(tk.Canvas):
    """Canvas que dibuja la seccion del canal segun tipo y parametros."""

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=COLOR_FONDO, highlightthickness=1,
                         highlightbackground="#d0d5da", **kw)
        self._estado = None            # (tipo, params, verifica)
        self.bind("<Configure>", lambda e: self._redibujar())

    def mostrar(self, tipo: str, params: dict, verifica=None) -> None:
        """Guarda el estado y redibuja. `params` en metros.

        `verifica`: True (ok), False (no verifica) o None (sin dato).
        """
        self._estado = (tipo, dict(params), verifica)
        self._redibujar()

    def limpiar(self) -> None:
        self._estado = None
        self.delete("all")

    # ------------------------------------------------------------ interno
    def _redibujar(self):
        self.delete("all")
        if not self._estado:
            return
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 40:
            return
        tipo, p, verifica = self._estado
        self._cp, self._ca, self._cab = _colores(verifica)
        try:
            if tipo == "Canal rectangular":
                self._rectangular(p, w, h)
            elif tipo == "Canal trapezoidal":
                self._trapezoidal(p, w, h)
            elif tipo == "Canal circular":
                self._circular(p, w, h)
        except (ValueError, ZeroDivisionError, KeyError):
            return
        self._banner(verifica, w, h)

    def _transformacion(self, w, h, xmin, xmax, zmin, zmax):
        # Margenes: mas holgado en horizontal para las cotas laterales.
        padx, padz = 84, 52
        dx = max(xmax - xmin, 1e-6)
        dz = max(zmax - zmin, 1e-6)
        escala = min((w - 2 * padx) / dx, (h - 2 * padz) / dz)
        offx = (w - dx * escala) / 2
        offz = (h - dz * escala) / 2

        def fx(x):
            return offx + (x - xmin) * escala

        def fz(z):
            return h - offz - (z - zmin) * escala

        return fx, fz, escala

    # --------------------------------------------------------- secciones
    def _rectangular(self, p, w, h):
        b = float(p["base"]); y = float(p["tirante"])
        rev = float(p.get("revancha", 0.03))
        Hi = float(p.get("altura_izq", y + rev))   # altura pared izquierda
        Hd = float(p.get("altura_der", y + rev))   # altura pared derecha
        pei = float(p.get("pestana_izq", 0.0))     # pestana de fijacion izq
        ped = float(p.get("pestana_der", 0.0))     # pestana de fijacion der
        Hmax = max(Hi, Hd, y)
        fx, fz, _ = self._transformacion(w, h, -pei, b + ped, 0, Hmax)

        # Agua
        self.create_polygon(fx(0), fz(0), fx(b), fz(0), fx(b), fz(y), fx(0), fz(y),
                            fill=self._ca, outline="")
        self._nivel_agua(fx(0), fx(b), fz(y))

        # Paredes + base (cada pared con su altura)
        self.create_line(fx(0), fz(Hi), fx(0), fz(0), fx(b), fz(0), fx(b), fz(Hd),
                        fill=self._cp, width=_PARED, capstyle="round",
                        joinstyle="round")
        # Pestanas de fijacion (pliegue horizontal hacia afuera)
        if pei > 0:
            self.create_line(fx(0), fz(Hi), fx(-pei), fz(Hi), fill=self._cp,
                            width=_PARED, capstyle="round")
            self.create_text(fx(-pei / 2), fz(Hi) - 8, text=f"{pei:.02f}",
                            fill=COLOR_TEXTO, font=("Segoe UI", 7))
        if ped > 0:
            self.create_line(fx(b), fz(Hd), fx(b + ped), fz(Hd), fill=self._cp,
                            width=_PARED, capstyle="round")
            self.create_text(fx(b + ped / 2), fz(Hd) - 8, text=f"{ped:.02f}",
                            fill=COLOR_TEXTO, font=("Segoe UI", 7))

        # Cotas
        self._cota_h(fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
        self._cota_v(fx(b) + 18, fz(0), fz(y), f"y = {y:.3f} m")
        self._cota_v(fx(b) + 44, fz(0), fz(Hd), f"Hd = {Hd:.3f} m")
        self._cota_v(fx(0) - 18, fz(0), fz(Hi), f"Hi = {Hi:.3f} m", lado="izq")

        # Desarrollo de chapa (suma de todos los pliegues) + aviso de
        # aprovechamiento del ancho comercial (1.22 m).
        D = pei + Hi + b + Hd + ped
        ok, ideal, piezas = canales.aprovecha_chapa(D)
        if ok:
            txt = (f"Desarrollo de chapa D = {D:.3f} m   "
                   f"({piezas} pieza(s) por chapa de 1.22 m)")
            col = COLOR_COTA
        else:
            txt = (f"Desarrollo D = {D:.3f} m   NO modula 1.22 m   "
                   f"-> sugerido {ideal:.3f} m ({piezas} piezas)")
            col = COLOR_ALERTA
        self.create_text(w / 2, h - 12, text=txt, fill=col,
                        font=("Segoe UI", 9, "bold"))
        self._titulo(w, "Seccion rectangular")

    def _trapezoidal(self, p, w, h):
        b = float(p["base"]); y = float(p["tirante"]); Z = float(p["talud"])
        # La altura es la profundidad total del canal (borde superior). El
        # ancho superior T y el talud Z se miden a esa altura; el agua llega a
        # y (tirante de diseno) y por encima queda la revancha.
        H = float(p.get("altura", y + float(p.get("revancha", 0.03))))
        xL_top, xR_top = -Z * H, b + Z * H
        T = b + 2 * Z * H
        fx, fz, _ = self._transformacion(w, h, xL_top, xR_top, 0, H)

        self.create_polygon(fx(0), fz(0), fx(b), fz(0),
                            fx(b + Z * y), fz(y), fx(-Z * y), fz(y),
                            fill=self._ca, outline="")
        self._nivel_agua(fx(-Z * y), fx(b + Z * y), fz(y))
        self.create_line(fx(xL_top), fz(H), fx(0), fz(0), fx(b), fz(0),
                        fx(xR_top), fz(H), fill=self._cp, width=_PARED,
                        capstyle="round", joinstyle="round")
        self.create_line(fx(xL_top), fz(H), fx(xR_top), fz(H),
                        fill=COLOR_AUX, dash=(3, 3))

        self._cota_h(fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
        self._cota_h(fx(xL_top), fx(xR_top), fz(H) - 20, f"T = {T:.2f} m",
                    color=COLOR_AUX)
        self._cota_v(fx(xR_top) + 24, fz(0), fz(y), f"y = {y:.3f} m")
        self.create_text((fx(b) + fx(xR_top)) / 2 + 4, (fz(0) + fz(H)) / 2,
                        text=f"Z={Z:.2f}", fill=COLOR_TEXTO,
                        font=("Segoe UI", 8), anchor="w")
        self._titulo(w, "Seccion trapezoidal")

    def _circular(self, p, w, h):
        D = float(p["diametro"]); g = float(p["grado"])
        r = D / 2
        y = g * D
        fx, fz, esc = self._transformacion(w, h, -r, r, 0, D)
        cx, cy = fx(0), fz(r)
        rp = r * esc

        pts = self._segmento_agua(cx, cy, rp, fz(y))
        if pts:
            self.create_polygon(*pts, fill=self._ca, outline="")
        self.create_oval(cx - rp, cy - rp, cx + rp, cy + rp,
                        outline=self._cp, width=_PARED)
        half = self._semicuerda(rp, cy, fz(y))
        if half is not None:
            self.create_line(cx - half, fz(y), cx + half, fz(y),
                            fill=self._cab, width=2)

        self.create_line(cx - rp, cy, cx + rp, cy, fill=COLOR_COTA,
                        arrow="both", width=1)
        self.create_text(cx, cy - 10, text=f"D = {D:.2f} m", fill=COLOR_TEXTO,
                        font=("Segoe UI", 9, "bold"))
        self._cota_v(cx + rp + 26, fz(0), fz(y), f"y = {y:.3f} m")
        theta = 2 * math.degrees(math.acos(max(-1, min(1, 1 - 2 * g))))
        self.create_text(cx, cy + rp + 22,
                        text=f"llenado y/D = {g:.2f}   (theta = {theta:.0f} grados)",
                        fill=COLOR_TEXTO, font=("Segoe UI", 9))
        self._titulo(w, "Seccion circular")

    # ------------------------------------------------------- primitivas
    def _segmento_agua(self, cx, cy, rp, surf_py):
        pts = []
        for i in range(0, 361, 4):
            a = math.radians(i)
            px = cx + rp * math.cos(a)
            py = cy + rp * math.sin(a)
            if py >= surf_py:
                pts.extend((px, py))
        return pts if len(pts) >= 6 else []

    def _semicuerda(self, rp, cy, surf_py):
        d = surf_py - cy
        if abs(d) >= rp:
            return None
        return math.sqrt(rp * rp - d * d)

    def _nivel_agua(self, x1, x2, py):
        self.create_line(x1, py, x2, py, fill=self._cab, width=2)
        self.create_text((x1 + x2) / 2, py - 9, text="N.A.",
                        fill=self._cab, font=("Segoe UI", 8, "italic"))

    def _cota_h(self, x1, x2, py, texto, color=COLOR_COTA):
        self.create_line(x1, py, x2, py, fill=color, arrow="both", width=1)
        self.create_line(x1, py - 5, x1, py + 5, fill=color)
        self.create_line(x2, py - 5, x2, py + 5, fill=color)
        self.create_text((x1 + x2) / 2, py + 12, text=texto, fill=COLOR_TEXTO,
                        font=("Segoe UI", 9))

    def _cota_v(self, px, y1, y2, texto, lado="der"):
        self.create_line(px, y1, px, y2, fill=COLOR_COTA, arrow="both", width=1)
        self.create_line(px - 5, y1, px + 5, y1, fill=COLOR_COTA)
        self.create_line(px - 5, y2, px + 5, y2, fill=COLOR_COTA)
        # Texto rotado 90 grados (como en un plano): ocupa poco ancho.
        dx = 11 if lado == "der" else -11
        self.create_text(px + dx, (y1 + y2) / 2, text=texto, fill=COLOR_TEXTO,
                        font=("Segoe UI", 9), angle=90)

    def _titulo(self, w, texto):
        self.create_text(w / 2, 16, text=texto, fill=COLOR_PARED,
                        font=("Segoe UI", 11, "bold"))

    def _banner(self, verifica, w, h):
        if verifica is None:
            return
        txt = "VERIFICA" if verifica else "NO VERIFICA"
        col = COLOR_OK if verifica else COLOR_ALERTA
        self.create_text(w - 12, 14, text=txt, anchor="e", fill=col,
                        font=("Segoe UI", 10, "bold"))


# ======================================================================
#  Captacion: techo -> canaleta (area de influencia)
# ======================================================================
class DiagramaCaptacion(tk.Canvas):
    """Esquema (no a escala) de donde proviene el caudal a evacuar."""

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=COLOR_FONDO, highlightthickness=1,
                         highlightbackground="#d0d5da", **kw)
        self._estado = None
        self.bind("<Configure>", lambda e: self._redibujar())

    def mostrar(self, area, intensidad, n_tramos, q_total_ls, q_tramo_ls,
                verifica=None, subtitulo=None) -> None:
        self._estado = dict(area=area, I=intensidad, n=max(int(n_tramos), 1),
                            qtot=q_total_ls, qtr=q_tramo_ls, verifica=verifica,
                            subtitulo=subtitulo)
        self._redibujar()

    def limpiar(self) -> None:
        self._estado = None
        self.delete("all")

    def _redibujar(self):
        self.delete("all")
        e = self._estado
        if not e:
            return
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 60:
            return
        cp, ca, cab = _colores(e["verifica"])
        N = e["n"]

        self.create_text(w / 2, 14, text="Captacion:  techo  ->  canaleta",
                        fill=COLOR_PARED, font=("Segoe UI", 11, "bold"))

        off = 0
        if e.get("subtitulo"):
            self.create_text(w / 2, 30, text=e["subtitulo"], fill=COLOR_TEXTO,
                            font=("Segoe UI", 8))
            off = 16

        mx = 46
        left, right = mx, w - mx
        skew = min(26, (right - left) * 0.12)
        rain_top = 26 + off
        rf_y0 = 62 + off                 # borde superior (lejano) del techo
        rf_y1 = rf_y0 + max(46, (h - rf_y0 - 90) * 0.6)   # alero (borde bajo)
        gut_y0 = rf_y1 + 8
        gut_y1 = gut_y0 + 12

        # --- lluvia ---
        pasos = max(6, N * 2)
        for i in range(pasos):
            x = left + 10 + (right - left - 20) * i / (pasos - 1)
            self.create_line(x, rain_top, x, rf_y0 - 6, fill=COLOR_LLUVIA,
                            arrow="last", width=1)
        self.create_text(left, rain_top - 2, text=f"lluvia I = {e['I']:.0f} mm/h",
                        anchor="w", fill=COLOR_LLUVIA, font=("Segoe UI", 9, "bold"))

        # --- plano de techo (paralelogramo = superficie) ---
        A = (left + skew, rf_y0)
        B = (right, rf_y0)
        C = (right - skew, rf_y1)
        Dp = (left, rf_y1)
        self.create_polygon(*A, *B, *C, *Dp, fill=COLOR_TECHO, outline=cp,
                            width=2)
        self.create_text((left + right) / 2, (rf_y0 + rf_y1) / 2 - 6,
                        text="Techo", fill=COLOR_TEXTO, font=("Segoe UI", 9, "bold"))
        self.create_text((left + right) / 2, (rf_y0 + rf_y1) / 2 + 12,
                        text=f"Area de influencia A = {e['area']:.1f} m2",
                        fill=COLOR_TEXTO, font=("Segoe UI", 9))

        # --- division en tramos + flechas de escurrimiento al alero ---
        def top_x(f):
            return (left + skew) + f * (right - (left + skew))

        def bot_x(f):
            return left + f * ((right - skew) - left)

        for k in range(1, N):
            f = k / N
            self.create_line(top_x(f), rf_y0, bot_x(f), rf_y1,
                            fill=COLOR_AUX, dash=(3, 3))
        for k in range(N):
            fc = (k + 0.5) / N
            xb = bot_x(fc)
            self.create_line(xb, rf_y1 - 14, xb, gut_y0, fill=cab,
                            arrow="last", width=2)
            if N <= 12:
                self.create_text(top_x(fc), rf_y0 + 12, text=f"{k + 1}",
                                fill=COLOR_TEXTO, font=("Segoe UI", 8))

        # --- canaleta (bajo el alero), dividida en tramos ---
        self.create_rectangle(left, gut_y0, right - skew, gut_y1,
                             fill=ca, outline=cp, width=2)
        for k in range(1, N):
            xk = left + (right - skew - left) * k / N
            self.create_line(xk, gut_y0, xk, gut_y1, fill=cp)
        self.create_text(right - skew + 6, (gut_y0 + gut_y1) / 2,
                        text="canaleta", anchor="w", fill=COLOR_TEXTO,
                        font=("Segoe UI", 8, "italic"))

        # --- resumen numerico ---
        base_y = gut_y1 + 22
        self.create_text(left, base_y,
                        text=f"N tramos = {N}      Q total = {e['qtot']:.1f} l/s",
                        anchor="w", fill=COLOR_TEXTO, font=("Consolas", 10))
        col_tr = COLOR_ALERTA if e["verifica"] is False else COLOR_TEXTO
        self.create_text(left, base_y + 18,
                        text=f"Caudal a evacuar por tramo = {e['qtr']:.2f} l/s",
                        anchor="w", fill=col_tr, font=("Consolas", 10))
        if e["verifica"] is not None:
            txt = "El canal VERIFICA" if e["verifica"] else "El canal NO VERIFICA"
            col = COLOR_OK if e["verifica"] else COLOR_ALERTA
            self.create_text(right, base_y + 9, text=txt, anchor="e", fill=col,
                            font=("Segoe UI", 10, "bold"))


# ======================================================================
#  Perfil longitudinal de la red de conductales
# ======================================================================
class DiagramaConductales(tk.Canvas):
    """Perfil longitudinal de la red pluvial enterrada.

    Muestra, sobre un mismo eje de progresivas (longitud acumulada de la red),
    los datos ingresados y los calculados que definen la geometria de la red:

      - la linea de **terreno** (cota de proyecto Cp) con el relleno de suelo,
      - el **cano** de cada tramo como una banda que baja segun la pendiente
        (entre la cota de invert Cf y la clave, separadas el diametro D),
      - las **bocas de registro** (nodos) en cada empalme de tramos,
      - la **tapada** (recubrimiento) acotada en cada nodo,
      - el diametro y la eficiencia por tramo, coloreados por verificacion
        (rojo cuando el tramo NO verifica).

    La escala vertical y la horizontal son independientes (exageracion
    vertical), como en todo perfil longitudinal, para que la pendiente y la
    tapada se lean aunque el largo sea mucho mayor que el desnivel.
    """

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=COLOR_FONDO, highlightthickness=1,
                         highlightbackground="#d0d5da", **kw)
        self._res = None          # lista de ResultadoTramo
        self._datos = {}          # datos comunes ingresados (I, S, n, ...)
        self.bind("<Configure>", lambda e: self._redibujar())

    def mostrar(self, resultados, datos=None) -> None:
        """Guarda los resultados de la red (y datos comunes) y redibuja."""
        self._res = list(resultados) if resultados else None
        self._datos = dict(datos or {})
        self._redibujar()

    def limpiar(self) -> None:
        self._res = None
        self._datos = {}
        self.delete("all")

    # ------------------------------------------------------------ interno
    def _redibujar(self):
        self.delete("all")
        res = self._res
        w, h = self.winfo_width(), self.winfo_height()
        if not res or w < 120 or h < 120:
            if res:
                self.create_text(w / 2, h / 2, text="(ampliar para ver el perfil)",
                                fill=COLOR_AUX, font=("Segoe UI", 9))
            return

        # Progresivas (x) y cotas (z) de cada nodo.
        xs = [0.0]
        for r in res:
            xs.append(xs[-1] + r.longitud)
        total = xs[-1] or 1.0
        # Cota de terreno por nodo (Cp = Ci + desnivel). Se repite en el ultimo.
        cp = [r.cota_inicial + r.desnivel for r in res]
        terr = cp + [cp[-1]]
        inv = [res[0].cota_inicial] + [r.cota_final for r in res]
        diam = [r.diametro_mm / 1000.0 for r in res]
        # Rango vertical (incluye las claves de cano por si asoman del terreno).
        claves = [inv[i] + diam[i] for i in range(len(res))]
        zmax = max(max(terr), max(claves))
        zmin = min(min(inv), min(terr))
        span = max(zmax - zmin, 1e-3)
        zlo, zhi = zmin - 0.08 * span, zmax + 0.12 * span

        padL, padR, padT, padB = 58, 92, 46, 58

        def fx(x):
            return padL + x / total * (w - padL - padR)

        def fz(z):
            return (h - padB) - (z - zlo) / (zhi - zlo) * (h - padT - padB)

        # --- relleno de terreno (suelo bajo la superficie) ---
        top = []
        for i, x in enumerate(xs):
            top.extend((fx(x), fz(terr[i])))
        suelo = top + [fx(xs[-1]), h - padB, fx(0.0), h - padB]
        self.create_polygon(*suelo, fill=COLOR_SUELO, outline="")
        self.create_line(*top, fill=COLOR_SUELO_BORDE, width=2)
        self.create_text(fx(0.0) + 4, fz(terr[0]) - 10, anchor="w",
                        text=f"Terreno  Cp = {terr[0]:.2f} m", fill=COLOR_SUELO_BORDE,
                        font=("Segoe UI", 8, "bold"))

        # --- caño por tramo (banda invert -> clave) + verificacion ---
        algun_nok = False
        for i, r in enumerate(res):
            x0, x1 = xs[i], xs[i + 1]
            ci, cf, d = inv[i], inv[i + 1], diam[i]
            pared, agua, borde = _colores(r.verifica)
            if r.verifica is False:
                algun_nok = True
            self.create_polygon(fx(x0), fz(ci), fx(x1), fz(cf),
                                fx(x1), fz(cf + d), fx(x0), fz(ci + d),
                                fill=agua, outline="")
            self.create_line(fx(x0), fz(ci), fx(x1), fz(cf), fill=pared, width=3)
            self.create_line(fx(x0), fz(ci + d), fx(x1), fz(cf + d),
                            fill=borde, width=1, dash=(4, 3))
            # Etiqueta del tramo: diametro y eficiencia.
            xm = (x0 + x1) / 2
            zm = (ci + cf) / 2 + d + 0.02 * span
            self.create_text(fx(xm), fz(zm) - 2, text=f"Ø{r.diametro_mm:.0f}",
                            fill=COLOR_TEXTO, font=("Segoe UI", 8, "bold"))
            col_ef = COLOR_OK if r.verifica else COLOR_ALERTA
            self.create_text(fx(xm), fz(zm) + 12,
                            text=f"Ef={r.eficiencia:.2f}", fill=col_ef,
                            font=("Segoe UI", 8))
            # Nombre del tramo bajo el eje.
            self.create_text(fx(xm), h - padB + 22, text=r.nombre,
                            fill=COLOR_AUX, font=("Segoe UI", 8))

        # --- bocas de registro (nodos) + cotas + tapada ---
        for i, x in enumerate(xs):
            px = fx(x)
            self.create_line(px, fz(terr[i]), px, fz(inv[i]),
                            fill=COLOR_REGISTRO, width=1)
            self.create_rectangle(px - 4, fz(terr[i]) - 4, px + 4, fz(terr[i]) + 2,
                                fill="#ffffff", outline=COLOR_REGISTRO, width=1)
            # Cota de invert (Ci en los intermedios, Cf al final).
            self.create_text(px, fz(inv[i]) + 12, text=f"{inv[i]:.2f}",
                            fill=COLOR_COTA, font=("Segoe UI", 7))
            # Tapada al inicio de cada tramo (recubrimiento sobre la clave).
            if i < len(res):
                tap = res[i].tapada
                crown = inv[i] + diam[i]
                col_t = COLOR_ALERTA if tap < 0 else COLOR_COTA
                self.create_line(px + 10, fz(terr[i]), px + 10, fz(crown),
                                fill=col_t, arrow="both", width=1)
                self.create_text(px + 14, (fz(terr[i]) + fz(crown)) / 2,
                                text=f"t={tap:.2f}", anchor="w", fill=col_t,
                                font=("Segoe UI", 7))

        # --- progresivas (eje x) ---
        self.create_line(fx(0.0), h - padB, fx(total), h - padB,
                        fill=COLOR_AUX, width=1)
        self.create_text(fx(total) + 6, h - padB, anchor="w",
                        text=f"L={total:.1f} m", fill=COLOR_AUX,
                        font=("Segoe UI", 8))

        # --- titulo, datos ingresados y verificacion global ---
        self.create_text(w / 2, 16, text="Perfil longitudinal de la red",
                        fill=COLOR_PARED, font=("Segoe UI", 11, "bold"))
        d = self._datos
        pie = []
        if "I" in d:
            pie.append(f"I = {d['I']:.0f} mm/h")
        if "S" in d:
            pie.append(f"pendiente = {d['S'] * 100:.2f} %")
        if "n" in d:
            pie.append(f"n = {d['n']:.3f}")
        if "cantidad" in d and d["cantidad"] > 1:
            pie.append(f"{d['cantidad']} caños en paralelo")
        if pie:
            self.create_text(w / 2, 32, text="     ".join(pie), fill=COLOR_TEXTO,
                            font=("Consolas", 9))
        txt = "Toda la red VERIFICA" if not algun_nok else "Hay tramos que NO verifican"
        col = COLOR_OK if not algun_nok else COLOR_ALERTA
        self.create_text(w - 12, 14, text=txt, anchor="e", fill=col,
                        font=("Segoe UI", 10, "bold"))
