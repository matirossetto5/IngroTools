"""
Esquemas y diagramas (matplotlib) de la correa: sección, elevación, pendiente, cargas,
solicitaciones y deformada.

Cada función dibuja en un `Axes` ya creado, que limpia primero; quien la llama decide si va
a la pantalla o a la memoria. Nada se recalcula: la sección es la línea media con que se
integran las propiedades (`geometria_seccion.polilineas_seccion`) y las curvas son las que
resolvió `viga_continua`.
"""

from __future__ import annotations

import math

import numpy as np

from .dominio import ConfiguracionArmado, GeometriaPortico, PerfilCZ, TipoArmado
from .geometria_seccion import polilineas_seccion
from .zonas import Rangos, x_tillas, zonas_de_solape

_AZUL = "#1a5fb4"
_ROJO = "#c01c28"
_VERDE = "#26a269"
_AMARILLO = "#f5c211"
_GRIS = "#767676"
_TEXTO = "#444"

_TITULO_ARMADO = {
    TipoArmado.ESPALDA_ESPALDA: "Sección armada espalda con espalda",
    TipoArmado.TUBO: "Sección armada tubo (dos C enfrentadas)",
}


# ===========================================================================
#  Esquemas
# ===========================================================================
def dibujar_seccion(ax, perfil: PerfilCZ, armado: ConfiguracionArmado = ConfiguracionArmado(),
                    correa_lateral: bool = False) -> None:
    """Sección transversal acotada, de un perfil o de los dos de una sección armada. La de
    una correa lateral se dibuja girada 90°, como se monta: con el alma horizontal."""
    ax.clear()
    lineas = polilineas_seccion(perfil, armado)
    if correa_lateral:
        lineas = [[(-y, x) for x, y in linea] for linea in lineas]
    for linea, color in zip(lineas, (_AZUL, _VERDE)):
        xs, ys = zip(*linea)
        ax.plot(xs, ys, color=color, linewidth=2.2, solid_joinstyle="round", zorder=2)
        ax.fill(xs, ys, color=color, alpha=0.09, zorder=1)
    ax.axis("off")
    ax.set_aspect("equal", adjustable="box")

    x0, x1 = min(x for li in lineas for x, _ in li), max(x for li in lineas for x, _ in li)
    y0, y1 = min(y for li in lineas for _, y in li), max(y for li in lineas for _, y in li)
    # Los márgenes son proporcionales al alto del perfil, para que cotas y textos no
    # dependan de qué tan ancha sea la sección.
    m = perfil.H * 0.14

    def cota(texto: str, lado: str) -> None:
        if lado in ("izquierda", "derecha"):
            x = x0 - m if lado == "izquierda" else x1 + m
            a, b, donde = (x, y0), (x, y1), (x + (-0.25 if lado == "izquierda" else 0.25) * m, (y0 + y1) / 2)
            formato = dict(ha="right" if lado == "izquierda" else "left", va="center", rotation=90)
        else:
            y = y1 + m if lado == "arriba" else y0 - m
            a, b, donde = (x0, y), (x1, y), ((x0 + x1) / 2, y + (0.25 if lado == "arriba" else -0.25) * m)
            formato = dict(ha="center", va="bottom" if lado == "arriba" else "top")
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="<->", color=_GRIS, linewidth=0.9))
        ax.text(*donde, texto, fontsize=8, color=_TEXTO, **formato)

    cota(f"H={perfil.H * 10:g} mm", "abajo" if correa_lateral else "izquierda")
    datos = [f"D={perfil.D * 10:g} mm", f"t={perfil.t * 10:g} mm", f"R={perfil.R * 10:g} mm"]
    if armado.es_armada:
        # Ahí el ancho total no es el de un ala: B va con los demás datos.
        datos.insert(0, f"B={perfil.B * 10:g} mm")
        datos.append("almas en contacto" if armado.tipo is TipoArmado.ESPALDA_ESPALDA and not armado.separacion_almas
                     else f"{armado.separacion_almas * 10:g} mm entre almas"
                     if armado.tipo is TipoArmado.ESPALDA_ESPALDA else "unidas por las alas")
    elif abs(perfil.B2 - perfil.B) < 1e-6 and perfil.tipo == "C":
        cota(f"B={perfil.B * 10:g} mm", "derecha" if correa_lateral else "arriba")
    else:
        # En la Z cada ala sale hacia un lado: el ancho dibujado es B + B2.
        datos.insert(0, f"B={perfil.B * 10:g} mm (sup.)")
        datos.insert(1, f"B2={perfil.B2 * 10:g} mm (inf.)")
    ax.text(x1 + (2.2 if correa_lateral and not armado.es_armada else 0.6) * m, (y0 + y1) / 2, "\n".join(datos),
            fontsize=8, color=_TEXTO, ha="left", va="center")

    ax.set_xlim(x0 - 2.6 * m, x1 + 5.0 * m)
    ax.set_ylim(y0 - 2.2 * m, y1 + 2.2 * m)
    titulo = _TITULO_ARMADO.get(armado.tipo, f"Sección {perfil.tipo}")
    ax.set_title(titulo + (" (correa lateral)" if correa_lateral else ""), fontsize=9)


def dibujar_elevacion_correa(ax, geo: GeometriaPortico) -> None:
    """Elevación longitudinal: pórticos, apoyos, tillas y solapes."""
    ax.clear()
    n_apoyos = geo.n_apoyos
    luz = geo.separacion_porticos
    xs_apoyos = [i * luz for i in range(n_apoyos)]
    x_total = xs_apoyos[-1]

    ax.plot([0, x_total], [0, 0], color=_AZUL, linewidth=2.5, zorder=2)

    etiqueta = "pórtico" if geo.condicion_apoyo == "continua" else "apoyo"
    for i, x in enumerate(xs_apoyos):
        ax.plot(x, 0, marker="^", markersize=11, color=_ROJO, zorder=3)
        ax.annotate(f"{etiqueta} {i + 1}", xy=(x, 0), xytext=(x, -0.14 * luz),
                    ha="center", fontsize=7.5, color=_ROJO)

    for x in x_tillas(geo):
        ax.plot([x, x], [-0.05 * luz, 0.05 * luz], color=_VERDE, linewidth=1.6, zorder=3)

    for x_ini, x_fin in zonas_de_solape(geo):
        ax.axvspan(x_ini, x_fin, color=_AMARILLO, alpha=0.35, zorder=1)

    ax.axis("off")
    margen = max(x_total * 0.08, 0.2)
    ax.set_xlim(-margen, x_total + margen)
    ax.set_ylim(-0.28 * luz, 0.22 * luz)
    detalle = (f"{geo.n_tillas} tilla(s) por luz, Lu={geo.longitud_no_arriostrada:.2f} m" if geo.n_tillas
               else "sin tillas")
    ax.set_title(f"Elevación — correa {'continua' if geo.condicion_apoyo == 'continua' else 'simplemente apoyada'}, "
                 f"{n_apoyos} apoyos, {detalle}", fontsize=9)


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
#  Diagramas de una combinación
# ===========================================================================
def dibujar_carga_correa(ax, geo: GeometriaPortico, q: float,
                          reacciones, plano_label: str = "fuerte",
                          tillas_como_apoyo: bool = False,
                          q_por_luz: list[float] | None = None) -> None:
    """
    Carga distribuida `q` [kN/m] (positiva, de arriba hacia abajo) y reacciones.

    tillas_como_apoyo : plano débil; dibuja también las tillas, cuyas reacciones siguen a
                        las de los pórticos en `reacciones`.
    q_por_luz         : carga de cada luz, con sobrecarga alternada.
    """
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

    # Las reacciones, del lado contrario a la carga.
    lado = 1 if max(tramos, key=lambda t: abs(t[2]))[2] >= 0 else -1
    formato = dict(ha="center", va="top" if lado > 0 else "bottom")
    for x, r in zip(xs_apoyos, reacciones):
        ax.text(x, -lado * alto_ref * 0.6, f"R={r:.2f} kN", fontsize=7.5, color=_ROJO, **formato)
    if tillas_como_apoyo:
        for x, r in zip(x_tillas(geo), list(reacciones)[n_apoyos:]):
            ax.plot(x, 0, marker="^", markersize=7, color=_AMARILLO, markeredgecolor=_GRIS, zorder=4)
            ax.text(x, -lado * alto_ref * 0.6, f"{r:.2f}", fontsize=6.5, color=_GRIS, **formato)

    ax.axis("off")
    margen = max(x_total * 0.08, 0.2)
    ax.set_xlim(-margen, x_total + margen)
    ax.set_ylim(*sorted((-lado * alto_ref * 1.2, lado * alto_ref * 1.7)))
    if q_por_luz is None:
        ax.set_title(f"Carga distribuida — plano {plano_label} — q = {q:.3f} kN/m", fontsize=9)
    else:
        ax.set_title(f"Carga distribuida — plano {plano_label} — sobrecarga alternada por vano", fontsize=9)


def _sombrear_fuera(ax, x: np.ndarray, rangos_verificados: Rangos | None) -> None:
    """Sombrea lo que no cubre el reporte (p. ej. fuera de la zona de empalme)."""
    if rangos_verificados is None or not x.size:
        return
    bordes = [0.0, *(b for rango in sorted(rangos_verificados) for b in rango), float(x[-1])]
    for ini, fin in zip(bordes[::2], bordes[1::2]):
        if fin > ini:
            ax.axvspan(ini, fin, color=_GRIS, alpha=0.15, zorder=0, hatch="//")


def _curva(ax, x: np.ndarray, y: np.ndarray, color: str, alpha: float = 0.15) -> None:
    ax.axhline(0, color=_GRIS, linewidth=0.8, zorder=1)
    ax.plot(x, y, color=color, linewidth=1.6, zorder=2)
    ax.fill_between(x, y, 0, color=color, alpha=alpha, zorder=1)


def _punto(ax, x: float, y: float, texto: str, de_calculo: bool, x_total: float) -> None:
    """Marca un valor: con estrella si es el de cálculo del reporte, si no con un punto."""
    alineado = "left" if x < 0.12 * x_total else "right" if x > 0.88 * x_total else "center"     # que no se salga
    ax.plot(x, y, marker="*" if de_calculo else "o", markersize=11 if de_calculo else 4, color=_ROJO, zorder=4,
            markeredgecolor="white" if de_calculo else _ROJO, markeredgewidth=0.6)
    ax.annotate(f"{texto}  (x = {x:.2f} m)", xy=(x, y), xytext=(0, 6 if y >= 0 else -6), textcoords="offset points",
                fontsize=7.5, color=_ROJO, ha=alineado, fontweight="bold" if de_calculo else "normal",
                va="bottom" if y >= 0 else "top")


def _ejes(ax, titulo: str, ylabel: str) -> None:
    ax.margins(y=0.22)        # lugar para los valores marcados
    ax.set_title(titulo, fontsize=9)
    ax.set_xlabel("x [m]", fontsize=8)
    ax.set_ylabel(ylabel, fontsize=8)
    ax.tick_params(labelsize=7)


def _indice(x: np.ndarray, valor: float) -> int:
    return int(np.argmin(np.abs(x - valor)))


def dibujar_diagrama_momento(ax, x, M, plano_label: str = "fuerte", x_diseno_pos: float | None = None,
                             x_diseno_neg: float | None = None, rangos_verificados: Rangos | None = None) -> None:
    """
    M(x), del lado de la fibra TRACCIONADA: M > 0 hacia abajo (las etiquetas llevan el
    signo real).

    x_diseno_pos, x_diseno_neg : dónde tomó el motor los momentos de cálculo, cuando la
        curva es la de la combinación que los dio; sin ellos se marcan el máximo y el
        mínimo de la curva.
    rangos_verificados : zona que cubre el reporte; el resto se sombrea.
    """
    ax.clear()
    x, M = np.asarray(x), np.asarray(M)
    _sombrear_fuera(ax, x, rangos_verificados)
    _curva(ax, x, -M, _AZUL)
    de_calculo = x_diseno_pos is not None or x_diseno_neg is not None
    indices = ([_indice(x, v) for v in (x_diseno_pos, x_diseno_neg) if v is not None] if de_calculo
               else [int(np.argmax(M)), int(np.argmin(M))])
    for i in dict.fromkeys(indices):
        if abs(M[i]) > 1e-9:
            _punto(ax, x[i], -M[i], f"{'M cálculo = ' if de_calculo else ''}{M[i]:.3f} kN·m", de_calculo, x[-1])
    _ejes(ax, f"Diagrama de momento M(x) — plano {plano_label} (del lado de la fibra traccionada)", "M [kN·m]")
    ax.yaxis.set_major_formatter(lambda valor, _pos: f"{0.0 - valor:g}")       # la escala, con el signo real de M


def dibujar_diagrama_corte(ax, x, V, plano_label: str = "fuerte", x_diseno: float | None = None,
                           rangos_verificados: Rangos | None = None) -> None:
    """V(x); `x_diseno` y `rangos_verificados`, como en `dibujar_diagrama_momento`."""
    ax.clear()
    x, V = np.asarray(x), np.asarray(V)
    _sombrear_fuera(ax, x, rangos_verificados)
    _curva(ax, x, V, _AMARILLO, alpha=0.2)
    i = int(np.argmax(np.abs(V)))
    if x_diseno is not None:
        cerca = np.flatnonzero(np.abs(x - x_diseno) < 1e-6)      # en un apoyo hay dos valores: antes y después
        i = int(cerca[np.argmax(np.abs(V[cerca]))]) if cerca.size else _indice(x, x_diseno)
    if abs(V[i]) > 1e-9:
        _punto(ax, x[i], V[i], f"{'V cálculo = ' if x_diseno is not None else ''}{V[i]:.3f} kN", x_diseno is not None,
               x[-1])
    _ejes(ax, f"Diagrama de corte V(x) — plano {plano_label}", "V [kN]")


def dibujar_diagrama_flecha(ax, x, v_diag, plano_label: str = "fuerte", flecha_admisible: float | None = None,
                            combinacion: str = "") -> None:
    """Deformada [mm] como se ve: hacia abajo con carga hacia abajo. `v_diag` [m], positivo
    hacia arriba; `flecha_admisible` [m] dibuja el límite, si no queda fuera de escala."""
    ax.clear()
    x, v_mm = np.asarray(x), np.asarray(v_diag) * 1000.0
    _curva(ax, x, v_mm, _VERDE)
    i = int(np.argmax(np.abs(v_mm)))
    if flecha_admisible is not None:
        limite = flecha_admisible * 1000.0
        if abs(v_mm[i]) >= 0.25 * limite:
            for y in (limite, -limite):
                ax.axhline(y, color=_ROJO, linewidth=0.8, linestyle="--", zorder=1)
            ax.text(x[-1], -limite, f"δadm = {limite:.1f} mm", fontsize=7, color=_ROJO, ha="right", va="top")
        else:
            ax.text(0.99, 0.95, f"δadm = {limite:.1f} mm (fuera de escala)", transform=ax.transAxes, fontsize=7,
                    color=_ROJO, ha="right", va="top")
    if abs(v_mm[i]) > 1e-9:
        _punto(ax, x[i], v_mm[i], f"δ = {abs(v_mm[i]):.2f} mm", de_calculo=False, x_total=x[-1])
    _ejes(ax, f"Deformada δ(x) — plano {plano_label}" + (f" — {combinacion}" if combinacion else ""), "δ [mm]")
