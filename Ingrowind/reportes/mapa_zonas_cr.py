"""Mapa 2D de zonas de C&R de una nave a dos aguas o plana (CIRSOC 102-25, Figs. 5.3-1 y 5.3-2): planta de la cubierta
y elevaciones de la pared larga y del hastial, con cada zona coloreada por su presión de diseño para el área
efectiva elegida y un cuadrado de referencia del tamaño de esa área.

Es un esquema de presentación de resultados ya calculados por ``gui.ejecutar_edificio_cr``: no agrega cálculo. La
geometría de zonas es la misma que usa ``escena_cr`` (3D): franjas de ancho ``a`` en los bordes.
Otras formas de cubierta (Figs. 5.3-3 a 5.3-8) tienen otra zonificación: ahí no se dibuja el mapa."""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import unidades as un
from .escena_3d import color_presion
from .escenas_tipologias import CASOS_CR, _cortes


@dataclass(frozen=True)
class RectanguloZona:
    vista: str        # "planta" | "pared_larga" | "hastial"
    zona: str         # "1" | "2" | "3" | "4" | "5"
    x0: float
    x1: float
    y0: float         # en planta: y; en elevaciones: z (para el hastial, la altura del polígono la recorta el dibujo)
    y1: float


def disponible(r) -> bool:
    return r is not None and r.args.forma == "dos_aguas"


def rectangulos_zonas(r) -> list[RectanguloZona]:
    """Zonas en planta (cubierta) y en elevación (pared larga y hastial) para una nave ``dos_aguas``."""
    if not disponible(r):
        return []
    a_, a = r.args, r.a
    L, W, theta = a_.cumbrera, a_.normal_cumbrera, a_.theta
    he, _ = _alturas(a_)
    out: list[RectanguloZona] = []
    cumbrera_es_borde = theta > 7
    if cumbrera_es_borde:
        tramos_d = _cortes(W / 2, a)
    else:
        corte = min(a, W / 2)
        tramos_d = [t for t in ((0.0, corte, True, False), (corte, W / 2, False, False)) if t[1] - t[0] > 1e-9]
    for lado in (0, 1):
        for xlo, xhi, xi, xf in _cortes(L, a):
            for dlo, dhi, di, df in tramos_d:
                bordes = (xi or xf) + (di or df)
                zona = "3" if bordes >= 2 else "2" if bordes == 1 else "1"
                y0, y1 = (dlo, dhi) if lado == 0 else (W - dhi, W - dlo)
                out.append(RectanguloZona("planta", zona, xlo, xhi, y0, y1))
    for lo, hi, ini, fin in _cortes(L, a):
        out.append(RectanguloZona("pared_larga", "5" if ini or fin else "4", lo, hi, 0.0, he))
    for lo, hi, ini, fin in _cortes(W, a):
        out.append(RectanguloZona("hastial", "5" if ini or fin else "4", lo, hi, 0.0, he))
    return out


def _alturas(a_) -> tuple[float, float]:
    """(altura de alero, altura de cumbrera) con la misma convención que ``escena_cr``."""
    W, h, theta = a_.normal_cumbrera, a_.altura, a_.theta
    if theta > 10:
        dz = W / 4 * math.tan(math.radians(theta))
        return h - dz, h + dz
    return h, h + W / 2 * math.tan(math.radians(theta))


def presion_de_zona(r, elemento: str, zona: str, succion: bool) -> tuple[float | None, float | None, float | None]:
    """(p de diseño, (GCp), área) de la zona, o (None, None, None) si no hay fila."""
    for f in r.filas:
        if f.elemento == elemento and f.zona == f"Zona {zona}":
            return ((f.p_negativa_dis if succion else f.p_positiva_dis),
                    (f.gcp_negativo if succion else f.gcp_positivo), f.area_m2)
    return None, None, None


def dibujar_mapa_zonas_cr(figura, r, caso: str = CASOS_CR[0]) -> None:
    """Dibuja el mapa en ``figura`` (matplotlib.figure.Figure); si no es posible deja un mensaje."""
    from matplotlib.patches import Polygon, Rectangle

    figura.clear()
    if not disponible(r):
        ax = figura.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, "El mapa de zonas está disponible para cubiertas a dos aguas o planas.\n"
                "Las demás formas tienen otra zonificación (Figs. 5.3-3 a 5.3-8): ver la tabla de presiones.",
                ha="center", va="center", wrap=True)
        return
    a_, a = r.args, r.a
    L, W = a_.cumbrera, a_.normal_cumbrera
    he, hc = _alturas(a_)
    succion = caso.startswith("Succión")
    rects = rectangulos_zonas(r)
    valores = {("Cubierta", z): presion_de_zona(r, "Cubierta", z, succion)[0] for z in "123"}
    valores.update({("Pared", z): presion_de_zona(r, "Pared", z, succion)[0] for z in "45"})
    pmax = max([abs(p) for p in valores.values() if p is not None] or [1.0])

    def color(elemento: str, zona: str):
        p = valores.get((elemento, zona))
        return (0.85, 0.85, 0.85) if p is None else tuple(c / 255 for c in color_presion(p, pmax))

    def rotulo(elemento: str, zona: str) -> str:
        p = presion_de_zona(r, elemento, zona, succion)[0]
        return f"Z{zona}" if p is None else f"Z{zona}\n{un.fmt(p, 2)}"

    gs = figura.add_gridspec(2, 2, height_ratios=[1.35, 1], hspace=0.38, wspace=0.18, bottom=0.14)
    ax_p = figura.add_subplot(gs[0, :])
    ax_l = figura.add_subplot(gs[1, 0])
    ax_h = figura.add_subplot(gs[1, 1])

    def poner_rect(ax, rc: RectanguloZona, elemento: str, poligono=None) -> None:
        zona = rc.zona
        if poligono is None:
            parche = Rectangle((rc.x0, rc.y0), rc.x1 - rc.x0, rc.y1 - rc.y0, fc=color(elemento, zona),
                               ec="#1e293b", lw=0.8)
        else:
            parche = Polygon(poligono, closed=True, fc=color(elemento, zona), ec="#1e293b", lw=0.8)
        ax.add_patch(parche)

    def etiqueta(ax, x: float, y: float, elemento: str, zona: str, ancho: float, alto: float, tam: float) -> None:
        if ancho > 0.04 * ax.get_xlim()[1] and alto > 0.04 * ax.get_ylim()[1]:
            ax.text(x, y, rotulo(elemento, zona), ha="center", va="center", fontsize=tam)

    # Planta de la cubierta
    ax_p.set_xlim(0, L)
    ax_p.set_ylim(0, W)
    for rc in (x for x in rects if x.vista == "planta"):
        poner_rect(ax_p, rc, "Cubierta")
        etiqueta(ax_p, (rc.x0 + rc.x1) / 2, (rc.y0 + rc.y1) / 2, "Cubierta", rc.zona, rc.x1 - rc.x0, rc.y1 - rc.y0, 7)
    ax_p.axhline(W / 2, color="#64748b", lw=1.2, ls="--")
    lado = min(math.sqrt(a_.area), L, W)
    ax_p.add_patch(Rectangle((0, 0), lado, lado, fc="none", ec="#0f172a", lw=1.6, hatch="////"))
    ax_p.annotate(f"A = {a_.area:g} m²", (lado, lado), (lado + 0.02 * L, lado + 0.05 * W), fontsize=7,
                  arrowprops={"arrowstyle": "-", "lw": 0.6})
    ax_p.set_aspect("equal")
    ax_p.set_title(f"Cubierta en planta (θ = {a_.theta:g}°, a = {a:.2f} m)", fontsize=9)
    ax_p.set_xlabel("dirección de la cumbrera [m]   (línea de trazos = cumbrera)", fontsize=8)
    ax_p.set_ylabel("normal a la cumbrera [m]", fontsize=8)

    # Pared larga
    ax_l.set_xlim(0, L)
    ax_l.set_ylim(0, he)
    for rc in (x for x in rects if x.vista == "pared_larga"):
        poner_rect(ax_l, rc, "Pared")
        etiqueta(ax_l, (rc.x0 + rc.x1) / 2, he / 2, "Pared", rc.zona, rc.x1 - rc.x0, he, 7)
    ax_l.set_aspect("equal")
    ax_l.set_title("Pared larga", fontsize=9)

    # Hastial (la parte superior sigue el perfil de la cubierta)
    ax_h.set_xlim(0, W)
    ax_h.set_ylim(0, hc)

    def ztop(y: float) -> float:
        return he + (hc - he) * (1 - abs(y - W / 2) / (W / 2)) if W > 0 else he

    for rc in (x for x in rects if x.vista == "hastial"):
        pts = [(rc.x0, 0.0), (rc.x1, 0.0), (rc.x1, ztop(rc.x1))]
        if rc.x0 < W / 2 < rc.x1:
            pts.append((W / 2, hc))
        pts.append((rc.x0, ztop(rc.x0)))
        poner_rect(ax_h, rc, "Pared", poligono=pts)
        etiqueta(ax_h, (rc.x0 + rc.x1) / 2, he / 2, "Pared", rc.zona, rc.x1 - rc.x0, he, 7)
    ax_h.set_aspect("equal")
    ax_h.set_title("Hastial", fontsize=9)
    for ax in (ax_l, ax_h):
        ax.tick_params(labelsize=7)
    ax_p.tick_params(labelsize=7)
    lineas = []
    for elemento, zonas in (("Cubierta", "123"), ("Pared", "45")):
        for z in zonas:
            p, gcp, area = presion_de_zona(r, elemento, z, succion)
            if p is not None:
                lineas.append(f"{elemento} Z{z}: (GCp) = {gcp:+.2f} · p = {un.fmt(p, 3)} {un.actual()}")
    figura.text(0.5, 0.01, "   |   ".join(lineas[:3]) + "\n" + "   |   ".join(lineas[3:])
                + f"\nÁrea efectiva A = {a_.area:g} m² (cuadrado rayado a escala). Esquemático: franjas de ancho a.",
                ha="center", va="bottom", fontsize=7, color="#334155")
    figura.suptitle(f"Zonas de C&R — {'succión' if succion else 'presión'} de diseño [{un.actual()}]", fontsize=10)
