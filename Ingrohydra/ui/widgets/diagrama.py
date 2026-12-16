"""Dibujos esquemáticos del sistema pluvial, en PySide6 (QPainter).

Traducción directa de `gui/diagrama.py` (Canvas de Tkinter, sin tocar —
sigue usándolo la interfaz vieja): misma geometría, mismos colores, misma
API pública (`mostrar(...)`/`limpiar()`), para que enchufarlo en las
páginas de `ui/pages/` sea un reemplazo directo del widget.

Tres vistas, todas en vivo (se redibujan solas al cambiar de tamaño) y con
coloreo por verificación (rojo cuando no verifica):

  - DiagramaCanal       : sección transversal del canal, a escala.
  - DiagramaCaptacion   : esquema techo -> canaleta (área de influencia).
  - DiagramaConductales : perfil longitudinal de la red enterrada.
  - DiagramaBajantes    : bajadas verticales con su película anular (Wyly-Eaton).
  - DiagramaPresion     : tramo a presión con líneas de energía y piezométrica.
"""

from __future__ import annotations

import math

import copy

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ingrohydra.procedimientos import canales
from ingrohydra.reporte.memoria import texto_eficiencia

# ---- Paleta (idéntica a gui/diagrama.py) -----------------------------------
COLOR_FONDO = "#ffffff"
COLOR_PARED = "#3a4149"
COLOR_AGUA = "#cbe6fb"
COLOR_AGUA_BORDE = "#4a90d9"
COLOR_COTA = "#b04a2f"
COLOR_TEXTO = "#222222"
COLOR_AUX = "#9aa3ab"
COLOR_TECHO = "#e7ddd0"
COLOR_LLUVIA = "#6fa8dc"
COLOR_SUELO = "#ece1c6"
COLOR_SUELO_BORDE = "#9c8b6b"
COLOR_REGISTRO = "#7a848d"

COLOR_ALERTA = "#c0392b"
COLOR_ALERTA_AGUA = "#f4ccc5"
COLOR_OK = "#2e7d32"

_PARED = 3
_BORDE_MARCO = "#d0d5da"
_FUENTE = "Segoe UI"


def _colores(verifica):
    if verifica is False:
        return COLOR_ALERTA, COLOR_ALERTA_AGUA, COLOR_ALERTA
    return COLOR_PARED, COLOR_AGUA, COLOR_AGUA_BORDE


class _DiagramaBase(QWidget):
    """Helpers de dibujo comunes a las 3 vistas (equivalentes a los
    primitivos `create_*` de Tkinter, sobre QPainter)."""

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent)
        if height is not None:
            self.setMinimumHeight(height)
        self.setAutoFillBackground(False)

    def paintEvent(self, event) -> None:  # noqa: N802 — override Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.fillRect(0, 0, w, h, QColor(COLOR_FONDO))
        pen = QPen(QColor(_BORDE_MARCO))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRect(0, 0, w - 1, h - 1)
        self._dibujar(painter, w, h)
        painter.end()

    def _dibujar(self, painter: QPainter, w: int, h: int) -> None:
        """Subclases: dibujar el contenido, ya con fondo/marco puestos."""
        raise NotImplementedError

    # ---- para la memoria (PDF/Word) -------------------------------------
    #: Atributos que definen lo dibujado; el primero es None/vacío cuando no hay nada que mostrar.
    _ESTADO: tuple[str, ...] = ()
    #: Tamaño (lógico, en px) con que el esquema va a la memoria.
    TAMANO_MEMORIA = (900, 360)

    def hay_datos(self) -> bool:
        return bool(self._ESTADO) and bool(getattr(self, self._ESTADO[0]))

    def copia(self) -> _DiagramaBase:
        """Otro diagrama (sin mostrar) con lo mismo dibujado: se guarda al calcular, así la memoria trae el esquema
        de ese cálculo aunque después se sigan editando los datos."""
        otro = type(self)()
        for nombre in self._ESTADO:
            setattr(otro, nombre, copy.copy(getattr(self, nombre)))
        return otro

    def imagen(self, ancho: int | None = None, alto: int | None = None, escala: int = 2) -> np.ndarray | None:
        """El esquema como arreglo RGBA (fondo blanco, sin marco) para el motor común de memorias; None si no hay
        nada dibujado."""
        if not self.hay_datos():
            return None
        ancho = ancho or self.TAMANO_MEMORIA[0]
        alto = alto or self.TAMANO_MEMORIA[1]
        img = QImage(ancho * escala, alto * escala, QImage.Format.Format_RGBA8888)
        img.setDevicePixelRatio(escala)
        img.fill(QColor(COLOR_FONDO))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        self._dibujar(p, ancho, alto)
        p.end()
        filas, ancho_px = img.height(), img.width()
        arr = np.frombuffer(img.constBits(), dtype=np.uint8, count=img.sizeInBytes())
        return arr.reshape(filas, img.bytesPerLine() // 4, 4)[:, :ancho_px, :].copy()

    # ---- primitivos -----------------------------------------------------
    @staticmethod
    def _font(size=9, bold=False, italic=False, family=_FUENTE) -> QFont:
        f = QFont(family, size)
        f.setBold(bold)
        f.setItalic(italic)
        return f

    def _linea(self, p: QPainter, x1, y1, x2, y2, color, width=1,
               dash: tuple[int, int] | None = None, arrow: str | None = None) -> None:
        pen = QPen(QColor(color), width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        if dash:
            pen.setStyle(Qt.CustomDashLine)
            pen.setDashPattern([dash[0], dash[1]])
        p.setPen(pen)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        if arrow in ("last", "both"):
            self._punta_flecha(p, x1, y1, x2, y2, color)
        if arrow == "both":
            self._punta_flecha(p, x2, y2, x1, y1, color)

    @staticmethod
    def _punta_flecha(p: QPainter, x_desde, y_desde, x_hasta, y_hasta, color) -> None:
        ang = math.atan2(y_hasta - y_desde, x_hasta - x_desde)
        largo, abre = 7, math.radians(22)
        p1 = QPointF(x_hasta - largo * math.cos(ang - abre),
                     y_hasta - largo * math.sin(ang - abre))
        p2 = QPointF(x_hasta - largo * math.cos(ang + abre),
                     y_hasta - largo * math.sin(ang + abre))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x_hasta, y_hasta), p1, p2]))

    @staticmethod
    def _poligono(p: QPainter, pts: list[float], fill: str) -> None:
        poly = QPolygonF([QPointF(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)])
        p.setBrush(QColor(fill))
        p.setPen(Qt.NoPen)
        p.drawPolygon(poly)

    def _texto(self, p: QPainter, x, y, texto, color=COLOR_TEXTO, size=9,
               bold=False, italic=False, anchor="center", angle=0,
               family=_FUENTE) -> None:
        p.save()
        p.setPen(QColor(color))
        p.setFont(self._font(size, bold, italic, family))
        metrics = p.fontMetrics()
        tw, th = metrics.horizontalAdvance(texto), metrics.height()
        p.translate(x, y)
        if angle:
            p.rotate(-angle)
        dx = {"w": 0.0, "e": -tw, "center": -tw / 2.0}.get(anchor, -tw / 2.0)
        p.drawText(QPointF(dx, th / 3.0), texto)
        p.restore()

    def _cota_h(self, p: QPainter, x1, x2, py, texto, color=COLOR_COTA) -> None:
        self._linea(p, x1, py, x2, py, color, arrow="both")
        self._linea(p, x1, py - 5, x1, py + 5, color)
        self._linea(p, x2, py - 5, x2, py + 5, color)
        self._texto(p, (x1 + x2) / 2, py + 12, texto, COLOR_TEXTO)

    def _cota_v(self, p: QPainter, px, y1, y2, texto, lado="der") -> None:
        self._linea(p, px, y1, px, y2, COLOR_COTA, arrow="both")
        self._linea(p, px - 5, y1, px + 5, y1, COLOR_COTA)
        self._linea(p, px - 5, y2, px + 5, y2, COLOR_COTA)
        dx = 11 if lado == "der" else -11
        self._texto(p, px + dx, (y1 + y2) / 2, texto, COLOR_TEXTO,
                    anchor="w" if lado == "der" else "e", angle=90)

    def _nivel_agua(self, p: QPainter, x1, x2, py, color) -> None:
        self._linea(p, x1, py, x2, py, color, width=2)
        self._texto(p, (x1 + x2) / 2, py - 9, "N.A.", color, size=8, italic=True)

    def _titulo(self, p: QPainter, w, texto) -> None:
        self._texto(p, w / 2, 16, texto, COLOR_PARED, size=11, bold=True)

    def _banner(self, p: QPainter, verifica, w) -> None:
        if verifica is None:
            return
        txt = "VERIFICA" if verifica else "NO VERIFICA"
        col = COLOR_OK if verifica else COLOR_ALERTA
        self._texto(p, w - 12, 14, txt, col, size=10, bold=True, anchor="e")


# ======================================================================
#  Sección transversal del canal
# ======================================================================
class DiagramaCanal(_DiagramaBase):
    """Sección del canal (rectangular/trapezoidal/circular) a escala."""

    _ESTADO = ("_estado",)
    TAMANO_MEMORIA = (820, 330)

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent, height)
        self._estado = None  # (tipo, params, verifica)

    def mostrar(self, tipo: str, params: dict, verifica=None) -> None:
        self._estado = (tipo, dict(params), verifica)
        self.update()

    def limpiar(self) -> None:
        self._estado = None
        self.update()

    def _dibujar(self, p: QPainter, w: int, h: int) -> None:
        if not self._estado or w < 40 or h < 40:
            return
        tipo, prm, verifica = self._estado
        self._cp, self._ca, self._cab = _colores(verifica)
        try:
            if tipo == "Canal rectangular":
                self._rectangular(p, prm, w, h)
            elif tipo == "Canal trapezoidal":
                self._trapezoidal(p, prm, w, h)
            elif tipo == "Canal circular":
                self._circular(p, prm, w, h)
        except (ValueError, ZeroDivisionError, KeyError):
            return
        self._banner(p, verifica, w)

    def _transformacion(self, w, h, xmin, xmax, zmin, zmax):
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

    def _rectangular(self, p: QPainter, prm, w, h) -> None:
        b = float(prm["base"]); y = float(prm["tirante"])
        rev = float(prm.get("revancha", 0.03))
        Hi = float(prm.get("altura_izq", y + rev))
        Hd = float(prm.get("altura_der", y + rev))
        pei = float(prm.get("pestana_izq", 0.0))
        ped = float(prm.get("pestana_der", 0.0))
        Hmax = max(Hi, Hd, y)
        fx, fz, _ = self._transformacion(w, h, -pei, b + ped, 0, Hmax)

        self._poligono(p, [fx(0), fz(0), fx(b), fz(0), fx(b), fz(y), fx(0), fz(y)], self._ca)
        self._nivel_agua(p, fx(0), fx(b), fz(y), self._cab)

        path = QPainterPath()
        path.moveTo(fx(0), fz(Hi)); path.lineTo(fx(0), fz(0))
        path.lineTo(fx(b), fz(0)); path.lineTo(fx(b), fz(Hd))
        pen = QPen(QColor(self._cp), _PARED)
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPath(path)

        if pei > 0:
            self._linea(p, fx(0), fz(Hi), fx(-pei), fz(Hi), self._cp, _PARED)
            self._texto(p, fx(-pei / 2), fz(Hi) - 8, f"{pei:.02f}", COLOR_TEXTO, size=7)
        if ped > 0:
            self._linea(p, fx(b), fz(Hd), fx(b + ped), fz(Hd), self._cp, _PARED)
            self._texto(p, fx(b + ped / 2), fz(Hd) - 8, f"{ped:.02f}", COLOR_TEXTO, size=7)

        self._cota_h(p, fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
        self._cota_v(p, fx(b) + 18, fz(0), fz(y), f"y = {y:.3f} m")
        self._cota_v(p, fx(b) + 44, fz(0), fz(Hd), f"Hd = {Hd:.3f} m")
        self._cota_v(p, fx(0) - 18, fz(0), fz(Hi), f"Hi = {Hi:.3f} m", lado="izq")

        D = pei + Hi + b + Hd + ped
        ok, ideal, piezas = canales.aprovecha_chapa(D)
        if ok:
            txt = f"Desarrollo de chapa D = {D:.3f} m   ({piezas} pieza(s) por chapa de 1.22 m)"
            col = COLOR_COTA
        else:
            txt = f"Desarrollo D = {D:.3f} m   NO modula 1.22 m   -> sugerido {ideal:.3f} m ({piezas} piezas)"
            col = COLOR_ALERTA
        self._texto(p, w / 2, h - 12, txt, col, size=9, bold=True)
        self._titulo(p, w, "Sección rectangular")

    def _trapezoidal(self, p: QPainter, prm, w, h) -> None:
        b = float(prm["base"]); y = float(prm["tirante"]); Z = float(prm["talud"])
        H = float(prm.get("altura", y + float(prm.get("revancha", 0.03))))
        xL_top, xR_top = -Z * H, b + Z * H
        T = b + 2 * Z * H
        fx, fz, _ = self._transformacion(w, h, xL_top, xR_top, 0, H)

        self._poligono(p, [fx(0), fz(0), fx(b), fz(0),
                            fx(b + Z * y), fz(y), fx(-Z * y), fz(y)], self._ca)
        self._nivel_agua(p, fx(-Z * y), fx(b + Z * y), fz(y), self._cab)

        path = QPainterPath()
        path.moveTo(fx(xL_top), fz(H)); path.lineTo(fx(0), fz(0))
        path.lineTo(fx(b), fz(0)); path.lineTo(fx(xR_top), fz(H))
        pen = QPen(QColor(self._cp), _PARED)
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPath(path)
        self._linea(p, fx(xL_top), fz(H), fx(xR_top), fz(H), COLOR_AUX, dash=(3, 3))

        self._cota_h(p, fx(0), fx(b), fz(0) + 26, f"b = {b:.2f} m")
        self._cota_h(p, fx(xL_top), fx(xR_top), fz(H) - 20, f"T = {T:.2f} m", color=COLOR_AUX)
        self._cota_v(p, fx(xR_top) + 24, fz(0), fz(y), f"y = {y:.3f} m")
        self._texto(p, (fx(b) + fx(xR_top)) / 2 + 4, (fz(0) + fz(H)) / 2,
                    f"Z={Z:.2f}", COLOR_TEXTO, size=8, anchor="w")
        self._titulo(p, w, "Sección trapezoidal")

    def _circular(self, p: QPainter, prm, w, h) -> None:
        D = float(prm["diametro"]); g = float(prm["grado"])
        r = D / 2
        y = g * D
        fx, fz, esc = self._transformacion(w, h, -r, r, 0, D)
        cx, cy = fx(0), fz(r)
        rp = r * esc

        pts = self._segmento_agua(cx, cy, rp, fz(y))
        if pts:
            self._poligono(p, pts, self._ca)
        pen = QPen(QColor(self._cp), _PARED)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(cx - rp, cy - rp, 2 * rp, 2 * rp))
        half = self._semicuerda(rp, cy, fz(y))
        if half is not None:
            self._linea(p, cx - half, fz(y), cx + half, fz(y), self._cab, width=2)

        self._linea(p, cx - rp, cy, cx + rp, cy, COLOR_COTA, arrow="both")
        self._texto(p, cx, cy - 10, f"D = {D:.2f} m", COLOR_TEXTO, size=9, bold=True)
        self._cota_v(p, cx + rp + 26, fz(0), fz(y), f"y = {y:.3f} m")
        theta = 2 * math.degrees(math.acos(max(-1, min(1, 1 - 2 * g))))
        self._texto(p, cx, cy + rp + 22, f"llenado y/D = {g:.2f}   (theta = {theta:.0f}°)",
                    COLOR_TEXTO, size=9)
        self._titulo(p, w, "Sección circular")

    @staticmethod
    def _segmento_agua(cx, cy, rp, surf_py):
        pts = []
        for i in range(0, 361, 4):
            a = math.radians(i)
            px, py = cx + rp * math.cos(a), cy + rp * math.sin(a)
            if py >= surf_py:
                pts.extend((px, py))
        return pts if len(pts) >= 6 else []

    @staticmethod
    def _semicuerda(rp, cy, surf_py):
        d = surf_py - cy
        if abs(d) >= rp:
            return None
        return math.sqrt(rp * rp - d * d)


# ======================================================================
#  Captación: techo -> canaleta (área de influencia)
# ======================================================================
class DiagramaCaptacion(_DiagramaBase):
    """Esquema (no a escala) de dónde proviene el caudal a evacuar."""

    _ESTADO = ("_estado",)
    TAMANO_MEMORIA = (900, 300)

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent, height)
        self._estado = None

    def mostrar(self, area, intensidad, n_tramos, q_total_ls, q_tramo_ls,
                verifica=None, subtitulo=None) -> None:
        self._estado = dict(area=area, I=intensidad, n=max(int(n_tramos), 1),
                            qtot=q_total_ls, qtr=q_tramo_ls, verifica=verifica,
                            subtitulo=subtitulo)
        self.update()

    def limpiar(self) -> None:
        self._estado = None
        self.update()

    def _dibujar(self, p: QPainter, w: int, h: int) -> None:
        e = self._estado
        if not e or w < 60 or h < 60:
            return
        cp, ca, cab = _colores(e["verifica"])
        N = e["n"]

        self._texto(p, w / 2, 14, "Captación:  techo  ->  canaleta", COLOR_PARED, size=11, bold=True)

        off = 0
        if e.get("subtitulo"):
            self._texto(p, w / 2, 30, e["subtitulo"], COLOR_TEXTO, size=8)
            off = 16

        mx = 46
        left, right = mx, w - mx
        skew = min(26, (right - left) * 0.12)
        rain_top = 26 + off
        rf_y0 = 62 + off
        rf_y1 = rf_y0 + max(46, (h - rf_y0 - 90) * 0.6)
        gut_y0 = rf_y1 + 8
        gut_y1 = gut_y0 + 12

        pasos = max(6, N * 2)
        for i in range(pasos):
            x = left + 10 + (right - left - 20) * i / (pasos - 1)
            self._linea(p, x, rain_top, x, rf_y0 - 6, COLOR_LLUVIA, arrow="last")
        self._texto(p, left, rain_top - 2, f"lluvia I = {e['I']:.0f} mm/h",
                    COLOR_LLUVIA, size=9, bold=True, anchor="w")

        A = (left + skew, rf_y0)
        B = (right, rf_y0)
        C = (right - skew, rf_y1)
        Dp = (left, rf_y1)
        self._poligono(p, [*A, *B, *C, *Dp], COLOR_TECHO)
        self._linea(p, *A, *B, cp, width=2)
        self._linea(p, *B, *C, cp, width=2)
        self._linea(p, *C, *Dp, cp, width=2)
        self._linea(p, *Dp, *A, cp, width=2)
        self._texto(p, (left + right) / 2, (rf_y0 + rf_y1) / 2 - 6, "Techo", COLOR_TEXTO, size=9, bold=True)
        self._texto(p, (left + right) / 2, (rf_y0 + rf_y1) / 2 + 12,
                    f"Área de influencia A = {e['area']:.1f} m²", COLOR_TEXTO, size=9)

        def top_x(f):
            return (left + skew) + f * (right - (left + skew))

        def bot_x(f):
            return left + f * ((right - skew) - left)

        for k in range(1, N):
            f = k / N
            self._linea(p, top_x(f), rf_y0, bot_x(f), rf_y1, COLOR_AUX, dash=(3, 3))
        for k in range(N):
            fc = (k + 0.5) / N
            xb = bot_x(fc)
            self._linea(p, xb, rf_y1 - 14, xb, gut_y0, cab, width=2, arrow="last")
            if N <= 12:
                self._texto(p, top_x(fc), rf_y0 + 12, f"{k + 1}", COLOR_TEXTO, size=8)

        p.setBrush(QColor(ca))
        p.setPen(QPen(QColor(cp), 2))
        p.drawRect(QRectF(left, gut_y0, (right - skew) - left, gut_y1 - gut_y0))
        for k in range(1, N):
            xk = left + (right - skew - left) * k / N
            self._linea(p, xk, gut_y0, xk, gut_y1, cp)
        self._texto(p, right - skew + 6, (gut_y0 + gut_y1) / 2, "canaleta",
                    COLOR_TEXTO, size=8, italic=True, anchor="w")

        base_y = gut_y1 + 22
        self._texto(p, left, base_y, f"N tramos = {N}      Q total = {e['qtot']:.1f} l/s",
                    COLOR_TEXTO, size=10, anchor="w", family="Consolas")
        col_tr = COLOR_ALERTA if e["verifica"] is False else COLOR_TEXTO
        self._texto(p, left, base_y + 18, f"Caudal a evacuar por tramo = {e['qtr']:.2f} l/s",
                    col_tr, size=10, anchor="w", family="Consolas")
        if e["verifica"] is not None:
            txt = "El canal VERIFICA" if e["verifica"] else "El canal NO VERIFICA"
            col = COLOR_OK if e["verifica"] else COLOR_ALERTA
            self._texto(p, right, base_y + 9, txt, col, size=10, bold=True, anchor="e")


# ======================================================================
#  Perfil longitudinal de la red de conductales
# ======================================================================
class DiagramaConductales(_DiagramaBase):
    """Perfil longitudinal de la red pluvial enterrada."""

    _ESTADO = ("_res", "_datos")
    TAMANO_MEMORIA = (1000, 380)

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent, height)
        self._res = None
        self._datos = {}

    def mostrar(self, resultados, datos=None) -> None:
        self._res = list(resultados) if resultados else None
        self._datos = dict(datos or {})
        self.update()

    def limpiar(self) -> None:
        self._res = None
        self._datos = {}
        self.update()

    def _dibujar(self, p: QPainter, w: int, h: int) -> None:
        res = self._res
        if not res or w < 120 or h < 120:
            if res:
                self._texto(p, w / 2, h / 2, "(ampliar para ver el perfil)", COLOR_AUX, size=9)
            return

        xs = [0.0]
        for r in res:
            xs.append(xs[-1] + r.longitud)
        total = xs[-1] or 1.0
        cp = [r.cota_inicial + r.desnivel for r in res]
        terr = cp + [cp[-1]]
        inv = [res[0].cota_inicial] + [r.cota_final for r in res]
        diam = [r.diametro_mm / 1000.0 for r in res]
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

        top = []
        for i, x in enumerate(xs):
            top.extend((fx(x), fz(terr[i])))
        suelo = top + [fx(xs[-1]), h - padB, fx(0.0), h - padB]
        self._poligono(p, suelo, COLOR_SUELO)
        path = QPainterPath()
        path.moveTo(top[0], top[1])
        for i in range(2, len(top), 2):
            path.lineTo(top[i], top[i + 1])
        p.setPen(QPen(QColor(COLOR_SUELO_BORDE), 2))
        p.drawPath(path)
        self._texto(p, fx(0.0) + 4, fz(terr[0]) - 10, f"Terreno  Cp = {terr[0]:.2f} m",
                    COLOR_SUELO_BORDE, size=8, bold=True, anchor="w")

        algun_nok = False
        for i, r in enumerate(res):
            x0, x1 = xs[i], xs[i + 1]
            ci, cf, d = inv[i], inv[i + 1], diam[i]
            pared, agua, borde = _colores(r.verifica)
            if r.verifica is False:
                algun_nok = True
            self._poligono(p, [fx(x0), fz(ci), fx(x1), fz(cf),
                               fx(x1), fz(cf + d), fx(x0), fz(ci + d)], agua)
            self._linea(p, fx(x0), fz(ci), fx(x1), fz(cf), pared, width=3)
            self._linea(p, fx(x0), fz(ci + d), fx(x1), fz(cf + d), borde, dash=(4, 3))
            xm = (x0 + x1) / 2
            zm = (ci + cf) / 2 + d + 0.02 * span
            self._texto(p, fx(xm), fz(zm) - 2, f"Ø{r.diametro_mm:.0f}", COLOR_TEXTO, size=8, bold=True)
            col_ef = COLOR_OK if r.verifica else COLOR_ALERTA
            self._texto(p, fx(xm), fz(zm) + 12, f"Ef={texto_eficiencia(r.eficiencia)}", col_ef, size=8)
            self._texto(p, fx(xm), h - padB + 22, r.nombre, COLOR_AUX, size=8)

        for i, x in enumerate(xs):
            px = fx(x)
            self._linea(p, px, fz(terr[i]), px, fz(inv[i]), COLOR_REGISTRO)
            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(QColor(COLOR_REGISTRO), 1))
            p.drawRect(QRectF(px - 4, fz(terr[i]) - 4, 8, 6))
            self._texto(p, px, fz(inv[i]) + 12, f"{inv[i]:.2f}", COLOR_COTA, size=7)
            if i < len(res):
                tap = res[i].tapada
                crown = inv[i] + diam[i]
                col_t = COLOR_ALERTA if tap < 0 else COLOR_COTA
                self._linea(p, px + 10, fz(terr[i]), px + 10, fz(crown), col_t, arrow="both")
                self._texto(p, px + 14, (fz(terr[i]) + fz(crown)) / 2, f"t={tap:.2f}",
                            col_t, size=7, anchor="w")

        self._linea(p, fx(0.0), h - padB, fx(total), h - padB, COLOR_AUX)
        self._texto(p, fx(total) + 6, h - padB, f"L={total:.1f} m", COLOR_AUX, size=8, anchor="w")

        self._texto(p, w / 2, 16, "Perfil longitudinal de la red", COLOR_PARED, size=11, bold=True)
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
            self._texto(p, w / 2, 32, "     ".join(pie), COLOR_TEXTO, size=9, family="Consolas")
        txt = "Toda la red VERIFICA" if not algun_nok else "Hay tramos que NO verifican"
        col = COLOR_OK if not algun_nok else COLOR_ALERTA
        self._texto(p, w - 12, 14, txt, col, size=10, bold=True, anchor="e")


# ======================================================================
#  Bajantes verticales (flujo anular)
# ======================================================================
class DiagramaBajantes(_DiagramaBase):
    """Elevación esquemática de las bajadas (una por tramo) y sección de la
    bajante crítica con la película de agua anular que ocupa la fracción f del
    área (Wyly-Eaton): radio libre interior r_i = r·sqrt(1 - f)."""

    MAX_BAJADAS = 8

    _ESTADO = ("_res", "_f")
    TAMANO_MEMORIA = (900, 340)

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent, height)
        self._res = None
        self._f = 0.33

    def mostrar(self, resultados, factor_llenado: float) -> None:
        self._res = list(resultados) if resultados else None
        self._f = float(factor_llenado)
        self.update()

    def limpiar(self) -> None:
        self._res = None
        self.update()

    def _dibujar(self, p: QPainter, w: int, h: int) -> None:
        res = self._res
        if not res or w < 160 or h < 140:
            return
        self._texto(p, w / 2, 16, "Bajantes pluviales (flujo anular)", COLOR_PARED, size=11, bold=True)
        todas_ok = all(r.verifica for r in res)
        self._texto(p, w - 12, 14, "Todas VERIFICAN" if todas_ok else "Hay bajadas que NO verifican",
                    COLOR_OK if todas_ok else COLOR_ALERTA, size=10, bold=True, anchor="e")

        # --- Sección de la bajante crítica (menor eficiencia), a la izquierda
        critica = min(res, key=lambda r: r.eficiencia)
        ancho_sec = min(220.0, w * 0.34)
        cx, cy = ancho_sec / 2 + 10, h / 2 + 4
        rp = max(min(ancho_sec / 2 - 26, (h - 110) / 2), 18)
        pared, agua, borde = _colores(critica.verifica)
        ri = rp * math.sqrt(max(0.0, 1.0 - min(self._f, 1.0)))
        anillo = QPainterPath()
        anillo.addEllipse(QPointF(cx, cy), rp, rp)
        anillo.addEllipse(QPointF(cx, cy), ri, ri)
        anillo.setFillRule(Qt.OddEvenFill)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(agua))
        p.drawPath(anillo)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(borde), 1, Qt.DashLine))
        p.drawEllipse(QPointF(cx, cy), ri, ri)
        p.setPen(QPen(QColor(pared), _PARED))
        p.drawEllipse(QPointF(cx, cy), rp, rp)
        self._texto(p, cx, cy, "aire", COLOR_AUX, size=8, italic=True)
        self._linea(p, cx - rp, cy + rp + 14, cx + rp, cy + rp + 14, COLOR_COTA, arrow="both")
        self._texto(p, cx, cy + rp + 26, f"Ø int. {critica.diametro_mm:.1f} mm", COLOR_TEXTO, size=9, bold=True)
        self._texto(p, cx, cy - rp - 28, f"Sección crítica: {critica.tramo}", COLOR_PARED, size=9, bold=True)
        self._texto(p, cx, cy - rp - 14, f"película anular f = {self._f:.2f}", borde, size=8)

        # --- Elevación: una bajada por tramo
        visibles = res[: self.MAX_BAJADAS]
        x0 = ancho_sec + 30
        x1 = w - 20
        y_top, y_bot = 58, h - 64
        if x1 - x0 < 60 or y_bot - y_top < 40:
            return
        p.setBrush(QColor(COLOR_TECHO))
        p.setPen(QPen(QColor(COLOR_PARED), 1))
        p.drawRect(QRectF(x0, y_top - 14, x1 - x0, 10))
        self._texto(p, x0 + 4, y_top - 24, "canaleta", COLOR_TEXTO, size=8, italic=True, anchor="w")
        d_max = max(r.diametro_mm for r in visibles) or 1.0
        paso = (x1 - x0) / len(visibles)
        for i, r in enumerate(visibles):
            pared, agua, borde = _colores(r.verifica)
            xc = x0 + paso * (i + 0.5)
            ancho = max(10.0, min(paso * 0.42, 44.0) * r.diametro_mm / d_max)
            pel = max(2.0, ancho / 2 * (1 - math.sqrt(max(0.0, 1 - min(self._f, 1.0)))))
            self._poligono(p, [xc - ancho / 2, y_top, xc - ancho / 2 + pel, y_top,
                               xc - ancho / 2 + pel, y_bot, xc - ancho / 2, y_bot], agua)
            self._poligono(p, [xc + ancho / 2 - pel, y_top, xc + ancho / 2, y_top,
                               xc + ancho / 2, y_bot, xc + ancho / 2 - pel, y_bot], agua)
            self._linea(p, xc - ancho / 2, y_top - 4, xc - ancho / 2, y_bot, pared, width=2)
            self._linea(p, xc + ancho / 2, y_top - 4, xc + ancho / 2, y_bot, pared, width=2)
            self._linea(p, xc, y_top + 6, xc, y_top + 30, COLOR_LLUVIA, arrow="last")
            aporte = r.detalle.get("aporte_ls", r.aporte_m3s * 1000.0)
            self._texto(p, xc + ancho / 2 + 4, y_top + 20, f"{aporte:.2f} l/s", COLOR_LLUVIA, size=8, anchor="w")
            self._texto(p, xc, y_bot + 12, r.tramo, COLOR_TEXTO, size=8, bold=True)
            self._texto(p, xc, y_bot + 26, f"Ø{r.nominal or '—'}", COLOR_TEXTO, size=8)
            self._texto(p, xc, y_bot + 40, f"Ef={texto_eficiencia(r.eficiencia)}", COLOR_OK if r.verifica else COLOR_ALERTA,
                        size=8)
        if len(res) > len(visibles):
            self._texto(p, x1, h - 10, f"(+{len(res) - len(visibles)} bajadas más en la tabla)", COLOR_AUX,
                        size=8, anchor="e")


# ======================================================================
#  Conducción a presión: líneas de energía y piezométrica
# ======================================================================
class DiagramaPresion(_DiagramaBase):
    """Esquema (no a escala) de un tramo a presión: caño de largo L con la
    línea de energía (cae hm en los accesorios y hf a lo largo, con pendiente J)
    y la piezométrica, V²/2g por debajo."""

    _ESTADO = ("_res", "_cumple")
    TAMANO_MEMORIA = (900, 320)

    def __init__(self, parent=None, height: int | None = None):
        super().__init__(parent, height)
        self._res = None
        self._cumple = None

    def mostrar(self, resultado, cumple=None) -> None:
        self._res = resultado
        self._cumple = cumple
        self.update()

    def limpiar(self) -> None:
        self._res = None
        self.update()

    def _dibujar(self, p: QPainter, w: int, h: int) -> None:
        r = self._res
        if r is None or w < 220 or h < 160:
            return
        g = 9.81
        cv = r.velocidad ** 2 / (2 * g)
        self._titulo(p, w, "Conducción a presión — líneas de energía")
        if self._cumple is not None:  # misma palabra que el resumen de la página
            # angosto: debajo del título, para no pisarlo
            self._texto(p, w - 12, 14 if w >= 640 else 34, "CUMPLE" if self._cumple else "NO CUMPLE",
                        COLOR_OK if self._cumple else COLOR_ALERTA, size=10, bold=True, anchor="e")

        # A la derecha van los rótulos de las líneas y, aparte, la cota H: se reserva lugar para que
        # no se pisen aunque la fuente del sistema sea más ancha (Segoe UI en Windows).
        padL, padR = 70, 160
        xa, xb = padL, w - padR
        y_tubo = h - 74
        y_ref = 50                          # energía disponible al inicio
        total = max(r.perdida_total + cv, 1e-9)
        escala = (y_tubo - 30 - y_ref) / total

        def yz(caida: float) -> float:      # caída de energía medida desde el inicio
            return y_ref + caida * escala

        pared, agua, borde = _colores(self._cumple)
        alto_tubo = 18
        self._poligono(p, [xa, y_tubo - alto_tubo / 2, xb, y_tubo - alto_tubo / 2,
                           xb, y_tubo + alto_tubo / 2, xa, y_tubo + alto_tubo / 2], agua)
        self._linea(p, xa, y_tubo - alto_tubo / 2, xb, y_tubo - alto_tubo / 2, pared, width=2)
        self._linea(p, xa, y_tubo + alto_tubo / 2, xb, y_tubo + alto_tubo / 2, pared, width=2)
        for xf in (0.3, 0.55, 0.8):
            x = xa + (xb - xa) * xf
            self._linea(p, x - 14, y_tubo, x + 10, y_tubo, borde, width=2, arrow="last")
        self._cota_h(p, xa, xb, y_tubo + alto_tubo / 2 + 14, f"L = {r.longitud:.1f} m")
        self._texto(p, xa - 8, y_tubo, f"Ø {r.diametro * 1000:g}", COLOR_TEXTO, size=9, bold=True, anchor="e")

        # Línea de energía: cae hm en la entrada (accesorios concentrados) y hf a lo largo.
        x_acc = xa + min(24.0, (xb - xa) * 0.08)
        e0, e1, e2 = yz(0.0), yz(r.perdida_localizada), yz(r.perdida_total)
        self._linea(p, xa, e0, x_acc, e0, COLOR_COTA, width=2)
        self._linea(p, x_acc, e0, x_acc, e1, COLOR_COTA, width=2, dash=(3, 2))
        self._linea(p, x_acc, e1, xb, e2, COLOR_COTA, width=2)
        self._texto(p, xb + 6, e2, "L. energía", COLOR_COTA, size=8, bold=True, anchor="w")
        # Piezométrica: V²/2g por debajo.
        dv = cv * escala
        self._linea(p, xa, e0 + dv, x_acc, e0 + dv, COLOR_AGUA_BORDE, width=2, dash=(6, 3))
        self._linea(p, x_acc, e1 + dv, xb, e2 + dv, COLOR_AGUA_BORDE, width=2, dash=(6, 3))
        self._texto(p, xb + 6, e2 + dv, "L. piezométrica", COLOR_AGUA_BORDE, size=8, bold=True, anchor="w")
        self._linea(p, xa, y_ref - 12, xb, y_ref - 12, COLOR_AUX, dash=(2, 4))
        self._texto(p, xa, y_ref - 20, "energía en el origen", COLOR_AUX, size=8, italic=True, anchor="w")

        if r.perdida_localizada > 0:
            self._texto(p, x_acc + 6, (e0 + e1) / 2, f"hm = {r.perdida_localizada:.2f} m", COLOR_TEXTO, size=8,
                        anchor="w")
        xm = (x_acc + xb) / 2
        self._texto(p, xm, (e1 + e2) / 2 - 12, f"hf = {r.perdida_friccion:.2f} m  (J = {r.gradiente:.4f})",
                    COLOR_TEXTO, size=8)
        self._cota_v(p, w - 22, e0, e2, f"H = {r.perdida_total:.2f} m", lado="izq")
        datos = [f"Q = {r.caudal * 1000:.2f} l/s   V = {r.velocidad:.2f} m/s   V²/2g = {cv:.3f} m",
                 f"Re = {r.reynolds:,.0f}   f = {r.factor_friccion:.4f}"]
        p.setFont(self._font(9, family="Consolas"))
        if p.fontMetrics().horizontalAdvance("   ".join(datos)) <= w - 24:
            self._texto(p, w / 2, h - 14, "   ".join(datos), COLOR_TEXTO, size=9, family="Consolas")
        else:  # no entra en una línea: se parte en dos
            self._texto(p, w / 2, h - 24, datos[0], COLOR_TEXTO, size=9, family="Consolas")
            self._texto(p, w / 2, h - 10, datos[1], COLOR_TEXTO, size=9, family="Consolas")
