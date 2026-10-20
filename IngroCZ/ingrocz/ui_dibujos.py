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
from .geometria_seccion import tramos_perfil, tramos_espalda_espalda, tramos_tubo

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


def _rotar_90(nodos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Rota los nodos 90° (x, y) -> (-y, x): usado para dibujar la sección de
    una correa LATERAL, donde el perfil se monta con el alma (eje H) horizontal
    en vez de vertical (resiste el viento, perpendicular al paramento, con el
    eje fuerte) — ver `dominio.GeometriaPortico.correa_lateral`. Es un giro
    puramente gráfico: no cambia ninguna propiedad de sección ni de cálculo."""
    return [(-y, x) for x, y in nodos]


def dibujar_seccion(ax, perfil: PerfilCZ, correa_lateral: bool = False) -> None:
    """Sección transversal del perfil C/Z, acotada (H, B, B2, D, t, R).

    Si `correa_lateral` es True, la sección se dibuja rotada 90° respecto del
    caso cubierta: en una correa de pared el perfil se monta con el alma
    horizontal (el eje fuerte enfrenta el viento, perpendicular al paramento)
    en vez de vertical como en cubierta. Puramente visual.
    """
    ax.clear()
    nodos = _nodos_linea_media(perfil)
    if correa_lateral:
        nodos = _rotar_90(nodos)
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

    if not correa_lateral:
        # H: altura del alma (cota vertical a la izquierda del perfil).
        _cota_vertical(x_min - ancho * 0.18, y_min, y_max, f"H={perfil.H * 10:.0f} mm")
        # B: ancho del ala superior (cota horizontal arriba).
        _cota_horizontal(y_max + alto * 0.18, x_min, x_max, f"B={perfil.B * 10:.0f} mm")
        # B2: ancho del ala inferior, solo si difiere de B (perfiles Z anidables).
        if abs(perfil.B2 - perfil.B) > 1e-6:
            _cota_horizontal(y_min - alto * 0.18, x_min, x_max, f"B2={perfil.B2 * 10:.0f} mm")
    else:
        # Rotado 90°: lo que era vertical (H) ahora es horizontal, y lo que
        # era horizontal (B/B2) ahora es vertical.
        _cota_horizontal(y_min - alto * 0.18, x_min, x_max, f"H={perfil.H * 10:.0f} mm")
        _cota_vertical(x_max + ancho * 0.18, y_min, y_max, f"B={perfil.B * 10:.0f} mm")
        if abs(perfil.B2 - perfil.B) > 1e-6:
            _cota_vertical(x_min - ancho * 0.18, y_min, y_max, f"B2={perfil.B2 * 10:.0f} mm")

    texto_dtr = f"D={perfil.D * 10:.0f} mm\nt={perfil.t * 10:.1f} mm\nR={perfil.R * 10:.1f} mm"
    if not correa_lateral:
        ax.text(x_max + ancho * 0.06, (y_min + y_max) / 2, texto_dtr,
                 fontsize=8, color="#444", ha="left", va="center")
    else:
        # A la derecha ya está la cota de B — el texto D/t/R va debajo.
        ax.text((x_min + x_max) / 2, y_min - alto * 0.34, texto_dtr,
                 fontsize=8, color="#444", ha="center", va="top")

    margen_x = ancho * 0.45
    margen_y = alto * 0.45 if correa_lateral else alto * 0.35
    ax.set_xlim(x_min - margen_x, x_max + margen_x)
    ax.set_ylim(y_min - margen_y, y_max + margen_y)
    titulo = f"Sección {perfil.tipo}" + (" (correa lateral, rotada 90°)" if correa_lateral else "")
    ax.set_title(titulo, fontsize=9)


def _nodos_desde_tramos(tramos: dict[str, list[tuple[float, float]]]) -> list[tuple[float, float]]:
    nodos: list[tuple[float, float]] = []
    for pts in tramos.values():
        if nodos and nodos[-1] == pts[0]:
            nodos.extend(pts[1:])
        else:
            nodos.extend(pts)
    return nodos


def dibujar_seccion_espalda_espalda(ax, perfil: PerfilCZ, separacion_almas: float = 0.0,
                                     correa_lateral: bool = False) -> None:
    """
    Sección transversal de la sección ARMADA "espalda con espalda" (dos
    perfiles idénticos a `perfil`, unidos alma con alma — ver
    `geometria_seccion.tramos_espalda_espalda`). Dibuja ambos canales con
    el mismo trazado que usa el motor de cálculo, para verificar
    visualmente que las almas queden bien ubicadas (contacto o separadas
    según `separacion_almas`) y las alas hacia afuera, formando la I.

    `correa_lateral` rota el dibujo 90° (ver `dibujar_seccion`) — puramente
    visual, sin efecto en el cálculo.
    """
    ax.clear()
    tramos = tramos_espalda_espalda(perfil, separacion_almas)
    tramos_A = {k: v for k, v in tramos.items() if k.startswith("A_")}
    tramos_B = {k: v for k, v in tramos.items() if k.startswith("B_")}
    nodos_A = _nodos_desde_tramos(tramos_A)
    nodos_B = _nodos_desde_tramos(tramos_B)
    if correa_lateral:
        nodos_A = _rotar_90(nodos_A)
        nodos_B = _rotar_90(nodos_B)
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

    sep_txt = ("almas en contacto" if separacion_almas == 0.0
               else f"separación entre almas={separacion_almas * 10:.0f} mm")
    texto_t = f"t={perfil.t * 10:.1f} mm\ncanal A (azul) + canal B (verde)\n{sep_txt}"

    if not correa_lateral:
        ax.annotate(
            "", xy=(x_min - ancho * 0.18, y_max), xytext=(x_min - ancho * 0.18, y_min),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text(x_min - ancho * 0.22, (y_min + y_max) / 2, f"H={perfil.H * 10:.0f} mm",
                fontsize=8, color="#444", ha="right", va="center", rotation=90)
        ax.text(x_max + ancho * 0.06, (y_min + y_max) / 2, texto_t,
                fontsize=8, color="#444", ha="left", va="center")
    else:
        ax.annotate(
            "", xy=(x_max, y_min - alto * 0.18), xytext=(x_min, y_min - alto * 0.18),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text((x_min + x_max) / 2, y_min - alto * 0.22, f"H={perfil.H * 10:.0f} mm",
                fontsize=8, color="#444", ha="center", va="top")
        ax.text((x_min + x_max) / 2, y_max + alto * 0.08, texto_t,
                fontsize=8, color="#444", ha="center", va="bottom")

    margen_x = ancho * 0.35
    margen_y = alto * 0.45 if correa_lateral else alto * 0.35
    ax.set_xlim(x_min - margen_x, x_max + margen_x)
    ax.set_ylim(y_min - margen_y, y_max + margen_y)
    titulo = f"Sección armada espalda-con-espalda ({perfil.tipo}+{perfil.tipo})"
    if correa_lateral:
        titulo += " (correa lateral, rotada 90°)"
    ax.set_title(titulo, fontsize=9)


def dibujar_seccion_tubo(ax, perfil: PerfilCZ, correa_lateral: bool = False) -> None:
    """
    Sección transversal de la sección ARMADA "tubo" (celda CERRADA, dos
    perfiles C idénticos a `perfil` enfrentados por las alas — ver
    `geometria_seccion.tramos_tubo`). Solo válido para perfiles C
    (`ValueError` si `perfil.tipo != "C"`, ver `geometria_seccion.reflejo_canal_b_tubo`).

    `correa_lateral` rota el dibujo 90° (ver `dibujar_seccion`) — puramente
    visual, sin efecto en el cálculo.
    """
    ax.clear()
    tramos = tramos_tubo(perfil)
    tramos_A = {k: v for k, v in tramos.items() if k.startswith("A_")}
    tramos_B = {k: v for k, v in tramos.items() if k.startswith("B_")}
    nodos_A = _nodos_desde_tramos(tramos_A)
    nodos_B = _nodos_desde_tramos(tramos_B)
    if correa_lateral:
        nodos_A = _rotar_90(nodos_A)
        nodos_B = _rotar_90(nodos_B)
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

    texto_t = f"t={perfil.t * 10:.1f} mm\ncanal A (azul) + canal B (verde)\nenfrentados por las alas"

    if not correa_lateral:
        ax.annotate(
            "", xy=(x_min - ancho * 0.10, y_max), xytext=(x_min - ancho * 0.10, y_min),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text(x_min - ancho * 0.14, (y_min + y_max) / 2, f"H={perfil.H * 10:.0f} mm",
                fontsize=8, color="#444", ha="right", va="center", rotation=90)
        ax.text((x_min + x_max) / 2, y_max + alto * 0.08, texto_t,
                fontsize=8, color="#444", ha="center", va="bottom")
    else:
        ax.annotate(
            "", xy=(x_max, y_min - alto * 0.10), xytext=(x_min, y_min - alto * 0.10),
            arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9),
        )
        ax.text((x_min + x_max) / 2, y_min - alto * 0.14, f"H={perfil.H * 10:.0f} mm",
                fontsize=8, color="#444", ha="center", va="top")
        ax.text(x_max + ancho * 0.06, (y_min + y_max) / 2, texto_t,
                fontsize=8, color="#444", ha="left", va="center")

    margen_x = alto * 0.35 if correa_lateral else ancho * 0.15
    margen_y = ancho * 0.15 if correa_lateral else alto * 0.20
    ax.set_xlim(x_min - margen_x, x_max + margen_x)
    ax.set_ylim(y_min - margen_y, y_max + margen_y)
    titulo = "Sección armada tubo (celda cerrada, C+C enfrentados por las alas)"
    if correa_lateral:
        titulo += " (correa lateral, rotada 90°)"
    ax.set_title(titulo, fontsize=9)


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
def x_tillas(geo: GeometriaPortico) -> list[float]:
    """Posiciones [m] de todas las tillas de la correa, en el mismo orden en
    que `viga_continua.construir_malla_correa` agrega sus apoyos en el plano
    débil (luz por luz, de izquierda a derecha)."""
    L = geo.separacion_porticos
    return [luz * L + k * L / (geo.n_tillas + 1)
            for luz in range(geo.n_luces) for k in range(1, geo.n_tillas + 1)]


def dibujar_carga_correa(ax, geo: GeometriaPortico, q: float,
                          reacciones, plano_label: str = "fuerte",
                          tillas_como_apoyo: bool = False,
                          q_por_luz: list[float] | None = None) -> None:
    """Carga uniformemente distribuida `q` [kN/m] a lo largo de la correa,
    con flechas indicando sentido (q>0 empuja hacia el eje desde arriba —
    convención habitual de diagrama de cargas; q<0 empuja desde abajo,
    succión) y las reacciones de apoyo (de `ResultadoVigaContinua.reacciones`,
    mismo orden que los apoyos de `geo`). `tillas_como_apoyo` (plano débil):
    dibuja también un apoyo con su reacción en cada tilla — sus reacciones
    van después de las de los pórticos en `reacciones`. `q_por_luz`
    (sobrecarga alternada, `Combinacion.q_por_luz`): carga de cada luz."""
    ax.clear()
    n_apoyos = geo.n_apoyos
    luz = geo.separacion_porticos
    xs_apoyos = [i * luz for i in range(n_apoyos)]
    x_total = xs_apoyos[-1]

    ax.plot([0, x_total], [0, 0], color=_AZUL, linewidth=2.2, zorder=3)
    for x in xs_apoyos:
        ax.plot(x, 0, marker="^", markersize=10, color=_ROJO, zorder=4)

    alto_ref = max(0.16 * luz, 1e-6)
    tramos = ([(0.0, x_total, q)] if q_por_luz is None else
              [(i * luz, (i + 1) * luz, qi) for i, qi in enumerate(q_por_luz)])
    q_ref = max((abs(t[2]) for t in tramos), default=0.0)
    for xa, xb, qi in tramos:
        if abs(qi) <= 1e-9:
            continue
        alto_flecha = (alto_ref if qi > 0 else -alto_ref) * (abs(qi) / q_ref if q_ref else 1.0)
        n_flechas = max(int((xb - xa) / (luz * 0.18)), 6 if q_por_luz is None else 4)
        for k in range(n_flechas + 1):
            xf = xa + (xb - xa) * k / n_flechas
            ax.annotate("", xy=(xf, 0), xytext=(xf, alto_flecha),
                        arrowprops=dict(arrowstyle="->", color=_VERDE, linewidth=1.1), zorder=2)
        ax.plot([xa, xb], [alto_flecha, alto_flecha], color=_VERDE, linewidth=1.0, zorder=2)
        ax.text((xa + xb) / 2, alto_flecha * 1.2, f"q = {qi:.3f} kN/m", color=_VERDE,
                fontsize=8 if q_por_luz is None else 7, ha="center", va="bottom" if qi > 0 else "top")

    for x, r in zip(xs_apoyos, reacciones):
        ax.annotate(f"R={r:.2f} kN", xy=(x, 0), xytext=(x, -alto_ref * 1.15),
                    ha="center", va="top", fontsize=7.5, color=_ROJO)
    if tillas_como_apoyo:
        for x, r in zip(x_tillas(geo), list(reacciones)[n_apoyos:]):
            ax.plot(x, 0, marker="^", markersize=7, color=_AMARILLO, markeredgecolor=_GRIS, zorder=4)
            ax.annotate(f"{r:.2f}", xy=(x, 0), xytext=(x, -alto_ref * 1.15),
                        ha="center", va="top", fontsize=6.5, color=_GRIS)

    ax.axis("off")
    margen = max(x_total * 0.08, 0.2)
    ax.set_xlim(-margen, x_total + margen)
    ax.set_ylim(-alto_ref * 1.9, alto_ref * 1.7)
    if q_por_luz is None:
        ax.set_title(f"Carga distribuida — plano {plano_label} — q = {q:.3f} kN/m", fontsize=9)
    else:
        ax.set_title(f"Carga distribuida — plano {plano_label} — sobrecarga alternada por vano", fontsize=9)


def _sombrear_zonas_fuera(ax, x_total: float, rangos_verificados: list[tuple[float, float]] | None,
                           y0: float, y1: float) -> None:
    """Sombrea (achurado gris) los tramos de la correa que NO forman parte
    de `rangos_verificados` — usado para dejar visualmente claro que el
    reporte mostrado (p.ej. "tramo con empalme"/"tramo sin empalme", o un
    vano extremo/intermedio) solo verifica una PARTE de la correa completa
    que se está graficando. `None` = toda la correa está en alcance, no
    sombrea nada."""
    if rangos_verificados is None:
        return
    cursor = 0.0
    for x_ini, x_fin in sorted(rangos_verificados):
        if x_ini > cursor:
            ax.axvspan(cursor, x_ini, color=_GRIS, alpha=0.15, zorder=0, hatch="//")
        cursor = max(cursor, x_fin)
    if cursor < x_total:
        ax.axvspan(cursor, x_total, color=_GRIS, alpha=0.15, zorder=0, hatch="//")


def dibujar_diagrama_momento(ax, x, M, plano_label: str = "fuerte",
                              x_diseno_pos: float | None = None,
                              x_diseno_neg: float | None = None,
                              rangos_verificados: list[tuple[float, float]] | None = None) -> None:
    """Diagrama M(x), dibujado del lado de la fibra TRACCIONADA (convención
    habitual de ingeniería civil/estructuras, no la matemática): M>0
    (sagging, tracciona la fibra inferior, ver convención de signo de
    `viga_continua.py`) se dibuja HACIA ABAJO del eje, M<0 (hogging,
    tracciona la fibra superior) hacia arriba — para eso se grafica `-M`
    en el eje y, aunque las etiquetas siguen mostrando el valor real de M.

    `x_diseno_pos`/`x_diseno_neg` (opcionales, de `ReporteCorrea.x_M_pos`/
    `x_M_neg`): posición real donde el motor tomó el momento de CÁLCULO
    (gobernante) para ESTE reporte — puede no coincidir con el máximo/mínimo
    de la curva que se está mostrando (p.ej. si `M` corresponde a una
    combinación distinta de la gobernante, o si el reporte solo verifica un
    subtramo — vano extremo/intermedio, zona de empalme). Si no se pasan, se
    marca el máximo/mínimo de la curva mostrada (comportamiento original).
    `rangos_verificados` sombrea la parte de la correa fuera del alcance de
    este reporte (ver `_sombrear_zonas_fuera`)."""
    ax.clear()
    x = np.asarray(x)
    M = np.asarray(M)
    M_graf = -M  # lado de la fibra traccionada: invierte el eje y matemático

    _sombrear_zonas_fuera(ax, float(x[-1]) if x.size else 0.0, rangos_verificados,
                           float(np.min(M_graf)) if M.size else 0.0,
                           float(np.max(M_graf)) if M.size else 0.0)

    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, M_graf, color=_AZUL, linewidth=1.6, zorder=2)
    ax.fill_between(x, M_graf, 0, color=_AZUL, alpha=0.15, zorder=1)

    if x_diseno_pos is None and x_diseno_neg is None:
        i_max, i_min = int(np.argmax(M)), int(np.argmin(M))
        puntos = [(x[i_max], M[i_max]), (x[i_min], M[i_min])]
    else:
        puntos = []
        if x_diseno_pos is not None:
            i = int(np.argmin(np.abs(x - x_diseno_pos)))
            puntos.append((x[i], M[i]))
        if x_diseno_neg is not None:
            i = int(np.argmin(np.abs(x - x_diseno_neg)))
            puntos.append((x[i], M[i]))

    vistos = set()
    for xi, mi in puntos:
        if (xi, mi) in vistos or abs(mi) < 1e-9:
            continue
        vistos.add((xi, mi))
        mi_graf = -mi
        ax.plot(xi, mi_graf, marker="*", markersize=11, color=_ROJO, zorder=4,
                markeredgecolor="white", markeredgewidth=0.6)
        ax.annotate(f"M cálculo = {mi:.3f} kN·m\nx={xi:.2f} m", xy=(xi, mi_graf),
                    xytext=(0, 11 if mi_graf >= 0 else -11), textcoords="offset points",
                    fontsize=7.5, color=_ROJO, ha="center", fontweight="bold",
                    va="bottom" if mi_graf >= 0 else "top")

    ax.set_title(f"Diagrama de momento M(x) — plano {plano_label} "
                 "(dibujado del lado de la fibra traccionada)", fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel("M [kN·m]", fontsize=8)
    ax.tick_params(labelsize=7)


def dibujar_diagrama_corte(ax, x, V, plano_label: str = "fuerte",
                            x_diseno: float | None = None,
                            rangos_verificados: list[tuple[float, float]] | None = None) -> None:
    """Diagrama V(x). `x_diseno` (opcional, de `ReporteCorrea.x_V`) marca la
    posición real donde el motor tomó el corte de CÁLCULO (gobernante) para
    este reporte — ver `dibujar_diagrama_momento` para el mismo criterio.
    Sin `x_diseno`, marca el máximo |V| de la curva mostrada (comportamiento
    original). `rangos_verificados` sombrea la parte de la correa fuera del
    alcance de este reporte."""
    ax.clear()
    x = np.asarray(x)
    V = np.asarray(V)

    _sombrear_zonas_fuera(ax, float(x[-1]) if x.size else 0.0, rangos_verificados,
                           float(np.min(V)) if V.size else 0.0, float(np.max(V)) if V.size else 0.0)

    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, V, color=_AMARILLO, linewidth=1.6, zorder=2)
    ax.fill_between(x, V, 0, color=_AMARILLO, alpha=0.20, zorder=1)

    if x_diseno is None:
        i_ext = int(np.argmax(np.abs(V)))
    else:
        i_ext = int(np.argmin(np.abs(x - x_diseno)))
    if abs(V[i_ext]) > 1e-9:
        marker = "*" if x_diseno is not None else "o"
        size = 11 if x_diseno is not None else 4
        ax.plot(x[i_ext], V[i_ext], marker=marker, markersize=size, color=_ROJO, zorder=4,
                markeredgecolor="white" if x_diseno is not None else None, markeredgewidth=0.6)
        etiqueta = "V cálculo" if x_diseno is not None else f"{V[i_ext]:.3f} kN"
        texto = f"{etiqueta} = {V[i_ext]:.3f} kN\nx={x[i_ext]:.2f} m" if x_diseno is not None \
            else f"{V[i_ext]:.3f} kN\nx={x[i_ext]:.2f} m"
        ax.annotate(texto, xy=(x[i_ext], V[i_ext]),
                    xytext=(0, 9 if V[i_ext] >= 0 else -9), textcoords="offset points",
                    fontsize=7.5, color=_ROJO, ha="center", fontweight="bold" if x_diseno is not None else "normal",
                    va="bottom" if V[i_ext] >= 0 else "top")

    ax.set_title(f"Diagrama de corte V(x) — plano {plano_label}", fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel("V [kN]", fontsize=8)
    ax.tick_params(labelsize=7)


def dibujar_diagrama_flecha(ax, x, v_diag, plano_label: str = "fuerte",
                             flecha_admisible: float | None = None,
                             combinacion: str = "") -> None:
    """Deformada δ(x) [mm] de UNA combinación (de servicio, típicamente), en
    el sentido de la carga: `v_diag` del motor sale con signo OPUESTO a `q`
    (ver `viga_continua.ResultadoVigaContinua`), así que se grafica `-v`, y
    hacia abajo para que una carga hacia la cubierta se vea como la
    deformada física. `flecha_admisible` [m] dibuja el límite ±δadm."""
    ax.clear()
    x = np.asarray(x)
    d_mm = -np.asarray(v_diag) * 1000.0
    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, -d_mm, color=_VERDE, linewidth=1.6, zorder=2)
    ax.fill_between(x, -d_mm, 0, color=_VERDE, alpha=0.15, zorder=1)
    if flecha_admisible is not None:
        lim = flecha_admisible * 1000.0
        d_max = float(np.max(np.abs(d_mm))) if d_mm.size else 0.0
        if d_max >= 0.25 * lim:
            for y in (lim, -lim):
                ax.axhline(y, color=_ROJO, linewidth=0.8, linestyle="--", zorder=1)
            ax.text(x[-1] if x.size else 0.0, -lim, f"δadm = {lim:.1f} mm", fontsize=7,
                    color=_ROJO, ha="right", va="top")
        else:
            # Límite muy lejos de la deformada: solo se informa, para no aplastar la curva.
            ax.text(0.99, 0.95, f"δadm = {lim:.1f} mm (fuera de escala)", transform=ax.transAxes,
                    fontsize=7, color=_ROJO, ha="right", va="top")
    if d_mm.size:
        i = int(np.argmax(np.abs(d_mm)))
        if abs(d_mm[i]) > 1e-9:
            ax.plot(x[i], -d_mm[i], marker="o", markersize=4, color=_ROJO, zorder=4)
            ax.annotate(f"δ = {abs(d_mm[i]):.2f} mm\nx={x[i]:.2f} m", xy=(x[i], -d_mm[i]),
                        xytext=(0, -9 if d_mm[i] >= 0 else 9), textcoords="offset points",
                        fontsize=7.5, color=_ROJO, ha="center",
                        va="top" if d_mm[i] >= 0 else "bottom")
    titulo = f"Deformada δ(x) — plano {plano_label}"
    if combinacion:
        titulo += f" — {combinacion}"
    ax.set_title(titulo, fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel("δ [mm] (sentido de la carga)", fontsize=8)
    ax.tick_params(labelsize=7)
