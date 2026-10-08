"""Esquema en elevación de un cartel libre lleno (matplotlib, sin dependencia de Qt): el cartel
con sus cotas B, s y h, y —cuando corresponde— las franjas del Caso C con su Cf y la fuerza F.

Se dibuja con el viento entrando por la izquierda (borde de barlovento en x = 0)."""

from __future__ import annotations

from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, Rectangle

COLOR_CARTEL = "#cfd8e3"
COLOR_BORDE = "#33475b"
COLORES_FRANJA = ("#f6c9c9", "#f8dfc4", "#f6ecb8", "#d9ecc4", "#c8e6e0", "#cddcf0", "#e0d4f0")


def dibujar(fig: Figure, resultado) -> None:
    """Dibuja en ``fig`` el esquema de ``resultado`` (un ``ResultadoCartel``), o un aviso si es None."""
    fig.clear()
    ax = fig.add_subplot(111)
    if resultado is None:
        ax.text(0.5, 0.5, "Completá datos válidos para ver el esquema", ha="center", va="center",
                color="#6b7280", transform=ax.transAxes)
        ax.set_axis_off()
        return
    a = resultado.args
    B, s, h = a.ancho, a.altura_cartel, a.altura_superior
    base = h - s

    ax.add_patch(Rectangle((0, base), B, s, facecolor=COLOR_CARTEL, edgecolor=COLOR_BORDE, lw=1.5))
    franjas = [f for f in resultado.filas if f.caso == "C"]
    for i, f in enumerate(franjas):
        ax.add_patch(Rectangle((f.x0_m, base), f.x1_m - f.x0_m, s,
                               facecolor=COLORES_FRANJA[i % len(COLORES_FRANJA)],
                               edgecolor=COLOR_BORDE, lw=0.8, alpha=0.9))
        etiqueta = "s/d" if f.cf is None else f"Cf {f.cf:.2f}\n{f.fuerza_kn:.1f} kN"
        ax.text((f.x0_m + f.x1_m) / 2, base + s / 2, etiqueta, ha="center", va="center",
                fontsize=7, clip_on=True)
    if base > 0:                                            # postes y suelo
        for x in (0.1 * B, 0.9 * B):
            ax.plot([x, x], [0, base], color=COLOR_BORDE, lw=3)
    ax.axhline(0, color="#7a6a53", lw=2)

    # Viento (de izquierda a derecha) y fuerza del caso A/B en el centro.
    ax.add_patch(FancyArrowPatch((-0.12 * B, h - s / 2), (-0.01 * B, h - s / 2),
                                 arrowstyle="-|>", mutation_scale=18, color="#1a3b5d"))
    ax.text(-0.12 * B, h - s / 2 + 0.04 * h, "viento", fontsize=8, color="#1a3b5d")
    if not franjas:
        fa = resultado.filas[0]
        ax.text(B / 2, base + s / 2, f"Cf {fa.cf:.2f}\nF = {fa.fuerza_kn:.1f} kN",
                ha="center", va="center", fontsize=9)

    # Cotas.
    ax.annotate("", (B, base - 0.06 * h), (0, base - 0.06 * h),
                arrowprops=dict(arrowstyle="<->", color="#555"))
    ax.text(B / 2, base - 0.11 * h, f"B = {B:g} m", ha="center", fontsize=8)
    ax.annotate("", (1.03 * B, h), (1.03 * B, base), arrowprops=dict(arrowstyle="<->", color="#555"))
    ax.text(1.04 * B, base + s / 2, f"s = {s:g} m", rotation=90, va="center", fontsize=8)
    ax.annotate("", (1.10 * B, h), (1.10 * B, 0), arrowprops=dict(arrowstyle="<->", color="#555"))
    ax.text(1.11 * B, h / 2, f"h = {h:g} m", rotation=90, va="center", fontsize=8)

    ax.set_xlim(-0.16 * B, 1.18 * B)
    ax.set_ylim(-0.16 * h, 1.1 * h)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()
    ax.set_title("Elevación del cartel" + (" — Caso C (franjas desde barlovento)" if franjas else ""),
                 fontsize=10)
    fig.tight_layout()
