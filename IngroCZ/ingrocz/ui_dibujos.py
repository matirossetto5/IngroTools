"""
Esquemas técnicos (matplotlib) de la correa — sección, elevación y pendiente.

Bloque 2 del rediseño de UI: funciones PURAS, cada una recibe un `Axes` de
matplotlib ya creado (`ax.clear()` lo deja limpio antes de dibujar) y los
objetos de dominio (`PerfilCZ`, `GeometriaPortico`) — no crean figuras, no
llaman `plt.show()`, no saben nada de Tkinter. Quien las invoca decide dónde
embeber el `Axes` (hoy: `EditorCorreaFrame` vía `FigureCanvasTkAgg`; a
futuro: la memoria de cálculo en PDF, Bloque 5), sin duplicar el trazado.

`dibujar_seccion` reutiliza `geometria_seccion.tramos_perfil`, la MISMA línea
media que usa el motor de cálculo para las propiedades de sección — así el
dibujo es trazable: lo que se ve en pantalla es geométricamente lo mismo que
se integra en `propiedades_brutas`, no una aproximación aparte.
"""

from __future__ import annotations

import math

import numpy as np

from .dominio import GeometriaPortico, PerfilCZ
from .geometria_seccion import tramos_perfil, tramos_espalda_espalda

_AZUL = "#1a5fb4"
_ROJO = "#c01c28"
_VERDE = "#26a269"
_AMARILLO = "#f5c211"
_GRIS = "#767676"


def _nodos_linea_media(perfil: PerfilCZ) -> list[tuple[float, float]]:
    tramos = tramos_perfil(perfil)
    nodos: list[tuple[float, float]] = []
    for pts in tramos.values():
        if nodos and nodos[-1] == pts[0]:
            nodos.extend(pts[1:])
        else:
            nodos.extend(pts)
    return nodos


def dibujar_seccion(ax, perfil: PerfilCZ) -> None:
    """Sección transversal del perfil C/Z, acotada (H, B, B2, D, t, R)."""
    ax.clear()
    nodos = _nodos_linea_media(perfil)
    xs, ys = zip(*nodos)

    ax.plot(xs, ys, color=_AZUL, linewidth=2.2, solid_joinstyle="round", zorder=2)
    ax.fill(xs, ys, color=_AZUL, alpha=0.08, zorder=1)
    ax.axis("off")
    ax.set_aspect("equal", adjustable="box")

    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    ancho = (x_max - x_min) or 1.0
    alto = (y_max - y_min) or 1.0

    def _cota_vertical(x, y0, y1, texto):
        ax.annotate(
            "", xy=(x, y1), xytext=(x, y0),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text(x - ancho * 0.04, (y0 + y1) / 2, texto, fontsize=8, color="#444",
                 ha="right", va="center", rotation=90)

    def _cota_horizontal(y, x0, x1, texto):
        ax.annotate(
            "", xy=(x1, y), xytext=(x0, y),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text((x0 + x1) / 2, y + alto * 0.04, texto, fontsize=8, color="#444",
                 ha="center", va="bottom")

    # H: altura del alma (cota vertical a la izquierda del perfil).
    _cota_vertical(x_min - ancho * 0.18, y_min, y_max, f"H={perfil.H * 10:.0f} mm")
    # B: ancho del ala superior (cota horizontal arriba).
    _cota_horizontal(y_max + alto * 0.18, x_min, x_max, f"B={perfil.B * 10:.0f} mm")
    # B2: ancho del ala inferior, solo si difiere de B (perfiles Z anidables).
    if abs(perfil.B2 - perfil.B) > 1e-6:
        _cota_horizontal(y_min - alto * 0.18, x_min, x_max, f"B2={perfil.B2 * 10:.0f} mm")

    ax.text(
        x_max + ancho * 0.06, (y_min + y_max) / 2,
        f"D={perfil.D * 10:.0f} mm\nt={perfil.t * 10:.1f} mm\nR={perfil.R * 10:.1f} mm",
        fontsize=8, color="#444", ha="left", va="center",
    )

    margen_x = ancho * 0.45
    margen_y = alto * 0.35
    ax.set_xlim(x_min - margen_x, x_max + margen_x)
    ax.set_ylim(y_min - margen_y, y_max + margen_y)
    ax.set_title(f"Sección {perfil.tipo}", fontsize=9)


def _nodos_desde_tramos(tramos: dict[str, list[tuple[float, float]]]) -> list[tuple[float, float]]:
    nodos: list[tuple[float, float]] = []
    for pts in tramos.values():
        if nodos and nodos[-1] == pts[0]:
            nodos.extend(pts[1:])
        else:
            nodos.extend(pts)
    return nodos


def dibujar_seccion_espalda_espalda(ax, perfil: PerfilCZ, separacion_almas: float = 0.0) -> None:
    """
    Sección transversal de la sección ARMADA "espalda con espalda" (dos
    perfiles idénticos a `perfil`, unidos alma con alma — ver
    `geometria_seccion.tramos_espalda_espalda`). Dibuja ambos canales con
    el mismo trazado que usa el motor de cálculo, para verificar
    visualmente que las almas queden bien ubicadas (contacto o separadas
    según `separacion_almas`) y las alas hacia afuera, formando la I.
    """
    ax.clear()
    tramos = tramos_espalda_espalda(perfil, separacion_almas)
    tramos_A = {k: v for k, v in tramos.items() if k.startswith("A_")}
    tramos_B = {k: v for k, v in tramos.items() if k.startswith("B_")}
    nodos_A = _nodos_desde_tramos(tramos_A)
    nodos_B = _nodos_desde_tramos(tramos_B)
    xs_A, ys_A = zip(*nodos_A)
    xs_B, ys_B = zip(*nodos_B)

    ax.plot(xs_A, ys_A, color=_AZUL, linewidth=2.2, solid_joinstyle="round", zorder=2)
    ax.fill(xs_A, ys_A, color=_AZUL, alpha=0.10, zorder=1)
    ax.plot(xs_B, ys_B, color=_VERDE, linewidth=2.2, solid_joinstyle="round", zorder=2)
    ax.fill(xs_B, ys_B, color=_VERDE, alpha=0.10, zorder=1)
    ax.axis("off")
    ax.set_aspect("equal", adjustable="box")

    xs = xs_A + xs_B
    ys = ys_A + ys_B
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    ancho = (x_max - x_min) or 1.0
    alto = (y_max - y_min) or 1.0

    ax.annotate(
        "", xy=(x_min - ancho * 0.18, y_max), xytext=(x_min - ancho * 0.18, y_min),
        arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
    )
    ax.text(x_min - ancho * 0.22, (y_min + y_max) / 2, f"H={perfil.H * 10:.0f} mm",
            fontsize=8, color="#444", ha="right", va="center", rotation=90)

    sep_txt = ("almas en contacto" if separacion_almas == 0.0
               else f"separación entre almas={separacion_almas * 10:.0f} mm")
    ax.text(
        x_max + ancho * 0.06, (y_min + y_max) / 2,
        f"t={perfil.t * 10:.1f} mm\ncanal A (azul) + canal B (verde)\n{sep_txt}",
        fontsize=8, color="#444", ha="left", va="center",
    )

    margen_x = ancho * 0.35
    margen_y = alto * 0.35
    ax.set_xlim(x_min - margen_x, x_max + margen_x)
    ax.set_ylim(y_min - margen_y, y_max + margen_y)
    ax.set_title(f"Sección armada espalda-con-espalda ({perfil.tipo}+{perfil.tipo})", fontsize=9)


def dibujar_elevacion_correa(ax, geo: GeometriaPortico) -> None:
    """Elevación longitudinal: pórticos, apoyos, tillas y solapes."""
    ax.clear()
    n_apoyos = geo.n_apoyos
    luz = geo.separacion_porticos
    xs_apoyos = [i * luz for i in range(n_apoyos)]
    x_total = xs_apoyos[-1]
    lu = geo.longitud_no_arriostrada

    ax.plot([0, x_total], [0, 0], color=_AZUL, linewidth=2.5, zorder=2)

    etiqueta = "pórtico" if geo.condicion_apoyo == "continua" else "apoyo"
    for i, x in enumerate(xs_apoyos):
        ax.plot(x, 0, marker="^", markersize=11, color=_ROJO, zorder=3)
        ax.annotate(f"{etiqueta} {i + 1}", xy=(x, 0), xytext=(x, -0.14 * luz),
                    ha="center", fontsize=7.5, color=_ROJO)

    if geo.n_tillas > 0:
        for tramo in range(n_apoyos - 1):
            x0 = xs_apoyos[tramo]
            for k in range(1, geo.n_tillas + 1):
                xt = x0 + k * lu
                ax.plot([xt, xt], [-0.05 * luz, 0.05 * luz], color=_VERDE, linewidth=1.6, zorder=3)

    for s in geo.solapes:
        if 0 <= s.apoyo_id < n_apoyos:
            xa = xs_apoyos[s.apoyo_id]
            ax.axvspan(xa - s.longitud / 2, xa + s.longitud / 2, color=_AMARILLO, alpha=0.35, zorder=1)

    ax.axis("off")
    margen = max(x_total * 0.08, 0.2)
    ax.set_xlim(-margen, x_total + margen)
    ax.set_ylim(-0.28 * luz, 0.22 * luz)
    ax.set_title(f"Elevación — {geo.condicion_apoyo}, {n_apoyos} apoyos, "
                 f"separación de tillas Lu={lu:.2f} m", fontsize=9)


def dibujar_pendiente(ax, geo: GeometriaPortico) -> None:
    """Corte transversal de cubierta mostrando la pendiente ingresada."""
    ax.clear()
    angulo = math.radians(geo.pendiente_grados)
    base = 1.0
    altura = base * math.tan(angulo)

    ax.plot([0, base], [0, 0], color=_GRIS, linewidth=1, linestyle="--", zorder=1)
    ax.plot([base, base], [0, altura], color=_GRIS, linewidth=1, linestyle="--", zorder=1)
    ax.plot([0, base], [0, altura], color=_AZUL, linewidth=2.5, zorder=2)

    radio = base * 0.22
    n = 24
    arco_x = [radio * math.cos(angulo * k / n) for k in range(n + 1)]
    arco_y = [radio * math.sin(angulo * k / n) for k in range(n + 1)]
    ax.plot(arco_x, arco_y, color=_ROJO, linewidth=1.2, zorder=2)
    ax.text(radio * 1.25, radio * math.sin(angulo / 2) * 1.1, f"{geo.pendiente_grados:.1f}°",
            fontsize=8, color=_ROJO, ha="left", va="center")

    ax.axis("off")
    ax.set_aspect("equal", adjustable="box")
    margen = base * 0.25
    ax.set_xlim(-margen, base + margen)
    ax.set_ylim(-margen, max(altura, radio) + margen)
    ax.set_title("Corte — pendiente de cubierta", fontsize=9)


# ===========================================================================
#  Diagramas de carga y de solicitaciones de UNA combinación (Bloque 4 de la
#  UI). Reutilizan `GeometriaPortico` (posición de apoyos) y los arrays
#  x/M/V/reacciones que ya calcula `viga_continua.resolver_viga_continua` —
#  no se recalcula nada acá, solo se grafica lo que el motor ya resolvió.
# ===========================================================================
def dibujar_carga_correa(ax, geo: GeometriaPortico, q: float,
                          reacciones, plano_label: str = "fuerte") -> None:
    """Carga uniformemente distribuida `q` [kN/m] a lo largo de la correa,
    con flechas indicando sentido (q>0 empuja hacia el eje desde arriba —
    convención habitual de diagrama de cargas; q<0 empuja desde abajo,
    succión) y las reacciones de apoyo (de `ResultadoVigaContinua.reacciones`,
    mismo orden que los apoyos de `geo`)."""
    ax.clear()
    n_apoyos = geo.n_apoyos
    luz = geo.separacion_porticos
    xs_apoyos = [i * luz for i in range(n_apoyos)]
    x_total = xs_apoyos[-1]

    ax.plot([0, x_total], [0, 0], color=_AZUL, linewidth=2.2, zorder=3)
    for x in xs_apoyos:
        ax.plot(x, 0, marker="^", markersize=10, color=_ROJO, zorder=4)

    alto_ref = max(0.16 * luz, 1e-6)
    if abs(q) > 1e-9:
        alto_flecha = alto_ref if q > 0 else -alto_ref
        n_flechas = max(int(x_total / (luz * 0.18)), 6)
        for k in range(n_flechas + 1):
            xf = x_total * k / n_flechas
            ax.annotate("", xy=(xf, 0), xytext=(xf, alto_flecha),
                        arrowprops=dict(arrowstyle="->", color=_VERDE, linewidth=1.1), zorder=2)
        ax.plot([0, x_total], [alto_flecha, alto_flecha], color=_VERDE, linewidth=1.0, zorder=2)
        ax.text(x_total / 2, alto_flecha * 1.2, f"q = {q:.3f} kN/m", color=_VERDE,
                 fontsize=8, ha="center", va="bottom" if q > 0 else "top")

    for x, r in zip(xs_apoyos, reacciones):
        ax.annotate(f"R={r:.2f} kN", xy=(x, 0), xytext=(x, -alto_ref * 1.15),
                    ha="center", va="top", fontsize=7.5, color=_ROJO)

    ax.axis("off")
    margen = max(x_total * 0.08, 0.2)
    ax.set_xlim(-margen, x_total + margen)
    ax.set_ylim(-alto_ref * 1.9, alto_ref * 1.7)
    ax.set_title(f"Carga distribuida — plano {plano_label} — q = {q:.3f} kN/m", fontsize=9)


def dibujar_diagrama_momento(ax, x, M, plano_label: str = "fuerte") -> None:
    """Diagrama M(x), dibujado del lado de la fibra TRACCIONADA (convención
    habitual de ingeniería civil/estructuras, no la matemática): M>0
    (sagging, tracciona la fibra inferior, ver convención de signo de
    `viga_continua.py`) se dibuja HACIA ABAJO del eje, M<0 (hogging,
    tracciona la fibra superior) hacia arriba — para eso se grafica `-M`
    en el eje y, aunque las etiquetas siguen mostrando el valor real de M.
    Máximo positivo y mínimo (más negativo) marcados — mismos arrays que
    `ResultadoVigaContinua.x`/`M`."""
    ax.clear()
    x = np.asarray(x)
    M = np.asarray(M)
    M_graf = -M  # lado de la fibra traccionada: invierte el eje y matemático

    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, M_graf, color=_AZUL, linewidth=1.6, zorder=2)
    ax.fill_between(x, M_graf, 0, color=_AZUL, alpha=0.15, zorder=1)

    i_max, i_min = int(np.argmax(M)), int(np.argmin(M))
    for i in {i_max, i_min}:
        if abs(M[i]) < 1e-9:
            continue
        ax.plot(x[i], M_graf[i], marker="o", markersize=4, color=_ROJO, zorder=3)
        ax.annotate(f"{M[i]:.3f} kN·m\nx={x[i]:.2f} m", xy=(x[i], M_graf[i]),
                    xytext=(0, 9 if M_graf[i] >= 0 else -9), textcoords="offset points",
                    fontsize=7.5, color=_ROJO, ha="center",
                    va="bottom" if M_graf[i] >= 0 else "top")

    ax.set_title(f"Diagrama de momento M(x) — plano {plano_label} "
                 "(dibujado del lado de la fibra traccionada)", fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel("M [kN·m]", fontsize=8)
    ax.tick_params(labelsize=7)


def dibujar_diagrama_corte(ax, x, V, plano_label: str = "fuerte") -> None:
    """Diagrama V(x), con el máximo |V| marcado."""
    ax.clear()
    x = np.asarray(x)
    V = np.asarray(V)
    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, V, color=_AMARILLO, linewidth=1.6, zorder=2)
    ax.fill_between(x, V, 0, color=_AMARILLO, alpha=0.20, zorder=1)

    i_ext = int(np.argmax(np.abs(V)))
    if abs(V[i_ext]) > 1e-9:
        ax.plot(x[i_ext], V[i_ext], marker="o", markersize=4, color=_ROJO, zorder=3)
        ax.annotate(f"{V[i_ext]:.3f} kN\nx={x[i_ext]:.2f} m", xy=(x[i_ext], V[i_ext]),
                    xytext=(0, 9 if V[i_ext] >= 0 else -9), textcoords="offset points",
                    fontsize=7.5, color=_ROJO, ha="center",
                    va="bottom" if V[i_ext] >= 0 else "top")

    ax.set_title(f"Diagrama de corte V(x) — plano {plano_label}", fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel("V [kN]", fontsize=8)
    ax.tick_params(labelsize=7)
