"""Esquema de una cubierta aislada (matplotlib, sin Qt): elevación normal a la cumbrera con CNW/CNL
de la mitad de barlovento/sotavento, o planta con las franjas de distancia del viento paralelo.

La cubierta se dibuja siempre subiendo hacia la derecha en la vertiente única; el sentido real de
γ debe leerse en las Figs. 2.4-4/5/6/7 (el esquema es ilustrativo, no un plano)."""

from __future__ import annotations

import math

from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle

AZUL, GRIS = "#1a3b5d", "#33475b"
COLORES = ("#f6c9c9", "#f8dfc4", "#d9ecc4")


def direcciones(resultado) -> list[str]:
    """Direcciones de viento disponibles en el resultado, en orden."""
    vistas: list[str] = []
    for f in resultado.sprfv:
        if f.direccion not in vistas:
            vistas.append(f.direccion)
    return vistas


def dibujar(fig: Figure, resultado, direccion: str | None = None, caso: str = "A") -> None:
    fig.clear()
    ax = fig.add_subplot(111)
    if resultado is None:
        ax.text(0.5, 0.5, "Completá datos válidos para ver el esquema", ha="center", va="center",
                color="#6b7280", transform=ax.transAxes)
        ax.set_axis_off()
        return
    direccion = direccion or direcciones(resultado)[0]
    filas = [f for f in resultado.sprfv if f.direccion == direccion and f.caso == caso]
    if "paralelo" in direccion:
        _planta(ax, resultado, filas)
    else:
        _elevacion(ax, resultado, filas, direccion)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()
    ax.set_title(f"{direccion} — Caso {caso}", fontsize=10)
    fig.tight_layout()


def _elevacion(ax, r, filas, direccion: str) -> None:
    a = r.args
    L, h, t = a.L, a.h, math.tan(math.radians(a.theta))
    if a.forma == "vertiente_unica":
        pts = [(0, h - L / 2 * t), (L, h + L / 2 * t)]
    elif a.forma == "dos_aguas":
        alero = h - L / 4 * t
        pts = [(0, alero), (L / 2, alero + L / 2 * t), (L, alero)]
    else:
        borde = h + L / 4 * t
        pts = [(0, borde), (L / 2, borde - L / 2 * t), (L, borde)]
    for x, y in (pts[0], pts[-1]):
        ax.plot([x, x], [0, y], color=GRIS, lw=3)
    ax.plot(*zip(*pts), color=GRIS, lw=4)
    ax.axhline(0, color="#7a6a53", lw=2)

    desde_derecha = direccion.startswith("γ = 180°") and "/" not in direccion
    y_flecha = max(y for _, y in pts) * 1.25
    x0, x1 = (1.15 * L, 1.02 * L) if desde_derecha else (-0.15 * L, -0.02 * L)
    ax.add_patch(FancyArrowPatch((x0, y_flecha), (x1, y_flecha), arrowstyle="-|>",
                                 mutation_scale=18, color=AZUL))
    ax.text(x0, y_flecha * 1.03, "viento", color=AZUL, fontsize=8)
    for f in filas:
        barlovento = f.componente == "CNW"
        izquierda = barlovento != desde_derecha
        xc = L * (0.25 if izquierda else 0.75)
        yc = max(y for _, y in pts) + 0.1 * h
        ax.text(xc, yc, f"{f.componente}\n{f.cn:+.2f}\n{f.p_n_m2:+.0f} N/m²", ha="center",
                va="bottom", fontsize=8, color="#7a1f1f" if f.cn > 0 else "#1f3a7a")
    ax.annotate("", (-0.05 * L, h), (-0.05 * L, 0), arrowprops=dict(arrowstyle="<->", color="#555"))
    ax.text(-0.07 * L, h / 2, f"h = {h:g} m", rotation=90, va="center", ha="right", fontsize=8)
    ax.annotate("", (L, -0.1 * h), (0, -0.1 * h), arrowprops=dict(arrowstyle="<->", color="#555"))
    ax.text(L / 2, -0.16 * h, f"L = {L:g} m   (θ = {a.theta:g}°)", ha="center", fontsize=8)
    ax.set_xlim(-0.2 * L, 1.2 * L)
    ax.set_ylim(-0.25 * h, y_flecha + 0.35 * h)


def _planta(ax, r, filas) -> None:
    a = r.args
    L, B, h = a.L, a.B, a.h
    ax.add_patch(Rectangle((0, 0), B, L, facecolor="#eef2f7", edgecolor=GRIS, lw=1.5))
    cortes = [0.0] + [x for x in (h, 2 * h) if x < B] + [B]
    for i, (x0, x1) in enumerate(zip(cortes, cortes[1:])):
        ax.add_patch(Rectangle((x0, 0), x1 - x0, L, facecolor=COLORES[i], edgecolor=GRIS, lw=0.8))
        f = filas[i] if i < len(filas) else None
        if f is not None:
            ax.text((x0 + x1) / 2, L / 2, f"{f.detalle}\nCN {f.cn:+.2f}\n{f.p_n_m2:+.0f} N/m²",
                    ha="center", va="center", fontsize=8)
    ax.add_patch(FancyArrowPatch((-0.12 * B, L / 2), (-0.01 * B, L / 2), arrowstyle="-|>",
                                 mutation_scale=18, color=AZUL))
    ax.text(-0.12 * B, L / 2 + 0.05 * L, "viento", color=AZUL, fontsize=8)
    ax.text(B / 2, -0.12 * L, f"Planta: B = {B:g} m (paralela a la cumbrera), L = {L:g} m",
            ha="center", fontsize=8)
    ax.set_xlim(-0.16 * B, 1.05 * B)
    ax.set_ylim(-0.2 * L, 1.15 * L)
