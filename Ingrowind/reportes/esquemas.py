"""Esquemas 2D (matplotlib) del cartel y de las cubiertas curvas.

Viven fuera de ``ui/`` para que los use también la versión web (sin Qt): reciben una ``Figure`` y el resultado del
ejecutor de ``gui/`` (o ``None`` si los datos son inválidos). Son presentación: no agregan cálculo."""

from __future__ import annotations

import math

COLORES_FRANJA = ["#f4b6b6", "#f7cfa6", "#f6e3a1", "#cfe5b0", "#b4dcd0", "#b9d0ea", "#cdc3e6"]


def dibujar_cartel(fig, r) -> None:
    """Esquema: elevación (B × s a la altura h) y planta con las franjas del Caso C."""
    fig.clear()
    if r is None:
        fig.text(0.5, 0.5, "Datos incompletos o inválidos", ha="center", va="center", color="#6b7280")
        return
    B, s, h = r.args.ancho, r.args.alto, r.args.altura
    ax = fig.add_subplot(2, 1, 1)
    ax.set_title("Elevación", fontsize=10, loc="left")
    ax.fill_between([-0.05 * B, 1.05 * B], [-0.04 * h] * 2, 0, color="#d9d9d9")
    ax.plot([-0.05 * B, 1.05 * B], [0, 0], color="#555", lw=1)
    ax.plot([B / 2, B / 2], [0, h - s], color="#555", lw=3)                 # poste simbólico
    ax.fill([0, B, B, 0], [h - s, h - s, h, h], color="#9bb7d4", ec="#33475b")
    ax.annotate("", (-0.03 * B, h), (-0.03 * B, 0), arrowprops=dict(arrowstyle="<->", color="#a15c00"))
    ax.text(-0.04 * B, h / 2, f"h = {h:g} m", rotation=90, va="center", ha="right", color="#a15c00", fontsize=9)
    ax.text(B / 2, h + 0.02 * h, f"B = {B:g} m   ·   s = {s:g} m", ha="center", va="bottom", fontsize=9)
    ax.set_xlim(-0.12 * B, 1.08 * B)
    ax.set_ylim(-0.06 * h, h * 1.15)
    ax.set_aspect("equal", adjustable="datalim")
    ax.axis("off")

    ax2 = fig.add_subplot(2, 1, 2)
    ax2.set_title("Caso C — franjas desde el borde de barlovento (viento →)", fontsize=10, loc="left")
    if r.caso_c:
        for i, f in enumerate(r.caso_c):
            ax2.barh(0, f.x_hasta_m - f.x_desde_m, left=f.x_desde_m, height=0.6,
                     color=COLORES_FRANJA[i % len(COLORES_FRANJA)], ec="#33475b")
            ax2.text((f.x_desde_m + f.x_hasta_m) / 2, 0, f"{f.region}\nCf {f.cf:.2f}", ha="center",
                     va="center", fontsize=7)
        ax2.annotate("viento", (0, -0.55), (-0.1 * B, -0.55), arrowprops=dict(arrowstyle="->"),
                     va="center", fontsize=8)
        ax2.set_xlim(-0.12 * B, B * 1.02)
        ax2.set_ylim(-0.9, 0.9)
    else:
        ax2.text(0.5, 0.5, r.caso_c_nota or "No aplica (B/s < 2)", ha="center", va="center", wrap=True,
                 transform=ax2.transAxes, color="#6b7280", fontsize=9)
    ax2.axis("off")
    fig.tight_layout()


def dibujar_curvas(fig, r) -> None:
    """Perfil de la cubierta con sus puntos/zonas y el Cp de cada uno (esquemático, no es la figura del reglamento)."""
    fig.clear()
    if r is None:
        fig.text(0.5, 0.5, "Datos incompletos o inválidos", ha="center", va="center", color="#6b7280")
        return
    a = r.args
    ax = fig.add_subplot(1, 1, 1)
    L, f, base = a.luz, a.flecha, a.altura_base
    rad = (L * L / 4 + f * f) / (2 * f)
    zc = base + f - rad
    xs = [i / 80 * L for i in range(81)]
    zs = [zc + math.sqrt(max(rad * rad - (x - L / 2) ** 2, 0.0)) for x in xs]
    ax.fill_between([-0.05 * L, 1.05 * L], [-0.05 * L] * 2, 0, color="#d9d9d9")
    ax.plot([0, 0, L, L], [0, base, base, 0], color="#555", lw=1.5) if base > 0 else None
    ax.plot(xs, zs, color="#33475b", lw=2.5)
    ax.annotate("viento", (-0.02 * L, base + f * 0.6), (-0.22 * L, base + f * 0.6),
                arrowprops=dict(arrowstyle="->", color="#555"), va="center", fontsize=9)
    if r.modo == "abovedada":
        n = [f_ for f_ in r.filas if f_.grupo.startswith("Viento normal")]
        for i, etiqueta in enumerate(("I", "II", "III")):
            u = (i + 0.5) / 3
            x = u * L
            z = zc + math.sqrt(max(rad * rad - (x - L / 2) ** 2, 0.0))
            ax.annotate(f"{etiqueta}\nCp {n[i].cp:+.2f}", (x, z), (x, z + 0.12 * (f + base) + 0.5),
                        ha="center", fontsize=8, arrowprops=dict(arrowstyle="-", color="#999"))
        ax.set_title(f"Corte — bóveda, r = f/B = {r.relacion:.3f} (viento normal a la cumbrera)", fontsize=10, loc="left")
    else:
        for x, z, etiqueta, cp in ((0, base, "A", None), (L / 2, base + f, "B", None), (L, base, "C", None)):
            filas = {"A": ("Caso A — barlovento", "θ = 0°"), "B": ("Caso A — barlovento", "θ = 90°"),
                     "C": ("Caso A — sotavento", "θ = 0°")}[etiqueta]
            fila = next((fl for fl in r.filas if fl.grupo == filas[0] and fl.zona.startswith(filas[1])), None)
            if fila is not None:
                ax.plot([x], [z], "o", color="#a15c00")
                ax.annotate(f"{etiqueta}\nCp {fila.cp:+.2f}", (x, z), (x, z + 0.15 * (f + base) + 0.5), ha="center",
                            fontsize=8, arrowprops=dict(arrowstyle="-", color="#999"))
        ax.set_title(f"Corte — cúpula, f/D = {r.relacion:.3f}, hD/D = {r.hd_d:.3f} (Caso A; Cp de los puntos A, B y C)",
                     fontsize=10, loc="left")
    ax.set_xlim(-0.25 * L, 1.1 * L)
    ax.set_ylim(-0.06 * L, (base + f) * 1.6 + 1)
    ax.set_aspect("equal", adjustable="datalim")
    ax.axis("off")
    fig.tight_layout()
