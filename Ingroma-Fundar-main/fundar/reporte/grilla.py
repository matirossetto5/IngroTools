"""
Plano de replanteo de fundaciones (grilla de ejes) para la memoria del
proyecto.

Función pura y headless (matplotlib, backend "Agg"): recibe una
`fundar.core.proyecto.Grilla` y dibuja los ejes ortogonales X (rotulados
A, B, C…) e Y (rotulados 1, 2, 3…) con sus separaciones acotadas, y en
cada intersección la fundación asignada. No depende de Tkinter ni de
ningún widget — es independiente del panel interactivo de la UI
(`fundar/ui/proyectos.py`).
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.transforms import blended_transform_factory

from ..core.proyecto import Grilla, etiqueta_eje_x, etiqueta_eje_y

# Paleta (coherente con esquemas.py / la UI).
C_EJE = "#9aa3af"       # líneas de eje
C_ROTULO = "#1b1d14"    # burbujas de rótulo de eje
C_COTA = "#475569"      # líneas y texto de cota
MUTED = "#6b7280"
TEXTO = "#1f2937"
ACENTO = "#4b5a28"      # verde oliva (marca)

# Tamaños en unidades de pantalla (puntos), NO en unidades de dato. Al no
# depender de las dimensiones del plano ni del zoom, los marcadores conservan
# un tamaño constante y legible y nunca se superponen en planos muy anchos o
# muy chatos (donde una fracción de `max(ancho, alto)` desbordaba la separación
# entre ejes y fundía las burbujas en manchas negras).
_S_BURBUJA = 340.0      # área (pt²) del marcador circular de rótulo de eje
_S_FUND = 220.0         # área (pt²) del marcador cuadrado de fundación
# Inset (fracción de los ejes) al que se anclan rótulos y cotas respecto del
# borde del encuadre visible.
_INSET = 0.05

# Paleta cíclica para distinguir cada fundación por color (marcador + etiqueta).
_COLORES_FUND = [
    "#4b5a28", "#1d4ed8", "#b45309", "#7a2fb0", "#0e7490",
    "#b91c1c", "#15803d", "#a16207", "#9d174d", "#374151",
]


def _mapa_colores(nombres: list[str]) -> dict[str, str]:
    return {n: _COLORES_FUND[i % len(_COLORES_FUND)] for i, n in enumerate(nombres)}


def mapa_colores_grilla(grilla: Grilla, nombres_validos: list[str]) -> dict[str, str]:
    """Color asignado a cada fundación que aparece en la grilla (en el orden
    de `nombres_validos`)."""
    usados = [n for n in nombres_validos if n in set(grilla.asignaciones.values())]
    return _mapa_colores(usados)


def dibujar_grilla(ax, grilla: Grilla, nombres_validos: list[str] | None = None,
                   con_leyenda: bool = True,
                   vista: tuple[float, float, float, float] | None = None) -> None:
    """Dibuja el plano de la grilla sobre los ejes matplotlib `ax` (ya sea de
    una figura headless para el informe o del canvas interactivo de la UI):
    ejes X/Y con rótulos y separaciones acotadas, y la fundación asignada en
    cada nudo.

    `nombres_validos`: orden/lista de fundaciones del proyecto usada para el
    mapa de colores y la referencia; si es None se infiere de las
    asignaciones existentes. Los nudos que apuntan a fundaciones fuera de esa
    lista se ignoran.

    `vista`: rectángulo visible actual `(x0, x1, y0, y1)` cuando el plano se
    dibuja con zoom/paneo en la UI. Los rótulos de eje (burbujas) y las cotas
    se anclan a los bordes de ese rectángulo con transformaciones mixtas
    (una coordenada en datos, la otra en fracción de los ejes), de modo que
    quedan pegados al borde visible sin importar el encuadre. Si es None
    (informe headless) se encuadra el plano completo con un margen chico.

    En todos los casos las burbujas, los cuadrados de fundación y las cotas se
    dimensionan en unidades de pantalla (puntos), así que conservan un tamaño
    constante y legible al acercar/alejar y no se superponen aunque el plano
    sea muy ancho o muy chato.
    """
    xs = grilla.posiciones_x()
    ys = grilla.posiciones_y()
    ancho = xs[-1] if xs[-1] > 0 else 1.0
    alto = ys[-1] if ys[-1] > 0 else 1.0

    if nombres_validos is None:
        nombres_validos = sorted(set(grilla.asignaciones.values()))
    validos = set(nombres_validos)
    colores = mapa_colores_grilla(grilla, nombres_validos)

    ax.clear()
    ax.set_aspect("equal")
    ax.axis("off")

    # Encuadre: el rectángulo visible (zoom/paneo en la UI) o el plano completo
    # con un margen chico (informe). Los rótulos/cotas se anclan a sus bordes.
    if vista is not None:
        fx0, fx1, fy0, fy1 = vista
    else:
        margen = 0.08 * max(ancho, alto)
        fx0, fx1 = -margen, ancho + margen
        fy0, fy1 = -margen, alto + margen

    # Transformaciones mixtas: X/Y en datos (sigue al eje correspondiente) y la
    # otra coordenada en fracción de los ejes (0..1 → borde del encuadre).
    tx = blended_transform_factory(ax.transData, ax.transAxes)   # x en datos
    ty = blended_transform_factory(ax.transAxes, ax.transData)   # y en datos

    # --- líneas de eje (abarcan todo el plano en coordenadas de mundo) --
    for x in xs:
        ax.plot([x, x], [0, alto], color=C_EJE, linewidth=0.9, linestyle=(0, (6, 4)),
                zorder=1)
    for y in ys:
        ax.plot([0, ancho], [y, y], color=C_EJE, linewidth=0.9, linestyle=(0, (6, 4)),
                zorder=1)

    # Rótulos y cotas se dibujan solo para los ejes que caen dentro del
    # encuadre visible: al hacer zoom/paneo en la UI, los que quedan fuera no
    # deben derramarse por el resto del lienzo (las burbujas van con
    # `clip_on=False` para no recortarse contra el borde perpendicular).
    xb = [(i, x) for i, x in enumerate(xs) if fx0 <= x <= fx1]
    yb = [(j, y) for j, y in enumerate(ys) if fy0 <= y <= fy1]

    # --- rótulos de eje (burbujas), anclados a los bordes del encuadre ---
    y_rot = 1.0 - _INSET                 # franja superior (X: A, B, C…)
    if xb:
        ax.scatter([x for _, x in xb], [y_rot] * len(xb), s=_S_BURBUJA,
                   marker="o", c=C_ROTULO, edgecolors="none", transform=tx,
                   zorder=5, clip_on=False)
        for i, x in xb:
            ax.text(x, y_rot, etiqueta_eje_x(i), transform=tx, ha="center",
                    va="center", fontsize=9, fontweight="bold", color="white",
                    zorder=6, clip_on=False)
    x_rot = _INSET                       # franja izquierda (Y: 1, 2, 3…)
    if yb:
        ax.scatter([x_rot] * len(yb), [y for _, y in yb], s=_S_BURBUJA,
                   marker="o", c=C_ROTULO, edgecolors="none", transform=ty,
                   zorder=5, clip_on=False)
        for j, y in yb:
            ax.text(x_rot, y, etiqueta_eje_y(j), transform=ty, ha="center",
                    va="center", fontsize=9, fontweight="bold", color="white",
                    zorder=6, clip_on=False)

    # --- cotas de separación, ancladas a los bordes del encuadre ---------
    for i, s in enumerate(grilla.sep_x):
        if xs[i] <= fx1 and xs[i + 1] >= fx0:               # tramo visible
            _cota_h(ax, xs[i], xs[i + 1], _INSET, _fmt(s))  # franja inferior
    for j, s in enumerate(grilla.sep_y):
        if ys[j] <= fy1 and ys[j + 1] >= fy0:               # tramo visible
            _cota_v(ax, ys[j], ys[j + 1], 1.0 - _INSET, _fmt(s))  # franja derecha

    # --- fundaciones en los nudos ---------------------------------------
    # Un cuadrado de color por nudo asignado; el nombre de la fundación NO se
    # rotula en cada nudo (se superponía en planos densos): la referencia de
    # colores de la leyenda alcanza para identificarlas.
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            nombre = grilla.asignada(i, j)
            if not nombre or nombre not in validos:
                continue
            col = colores.get(nombre, ACENTO)
            ax.scatter([x], [y], s=_S_FUND, marker="s", c=col,
                       edgecolors="white", linewidths=1.2, zorder=4)

    # --- referencia (leyenda) -------------------------------------------
    conteo = grilla.conteo(validos)
    if con_leyenda and conteo:
        from matplotlib.lines import Line2D
        handles = [
            Line2D([0], [0], marker="s", linestyle="none", markersize=8,
                   markerfacecolor=colores.get(n, ACENTO), markeredgecolor="white",
                   label=f"{n}  (×{c})")
            for n, c in conteo.items()
        ]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.02, 1.0),
                  fontsize=8, frameon=False, title="Fundaciones",
                  title_fontsize=8.5, alignment="left")

    ax.set_xlim(fx0, fx1)
    ax.set_ylim(fy0, fy1)


def fig_grilla(grilla: Grilla, nombres_validos: list[str] | None = None,
               figsize: tuple[float, float] | None = None) -> Figure:
    """Figura headless (para el informe PDF/Word) del plano de la grilla."""
    xs = grilla.posiciones_x()
    ys = grilla.posiciones_y()
    ancho = xs[-1] if xs[-1] > 0 else 1.0
    alto = ys[-1] if ys[-1] > 0 else 1.0
    if figsize is None:
        rel = alto / ancho if ancho else 1.0
        w = 7.2
        h = max(3.2, min(9.0, w * rel + 1.4))
        figsize = (w, h)
    fig = Figure(figsize=figsize, dpi=100, facecolor="white")
    ax = fig.add_subplot(111)
    dibujar_grilla(ax, grilla, nombres_validos)
    fig.tight_layout()
    return fig


def _fmt(v: float) -> str:
    """Formatea una separación en metros, sin ceros sobrantes."""
    return f"{float(v):.2f}".rstrip("0").rstrip(".") + " m"


def _cota_h(ax, x0: float, x1: float, y_frac: float, texto: str) -> None:
    """Cota horizontal entre las abscisas `x0`–`x1` (en datos), apoyada sobre
    la franja `y_frac` (fracción de los ejes) del borde inferior del encuadre.
    La flecha y el texto quedan a tamaño de pantalla constante."""
    trans = blended_transform_factory(ax.transData, ax.transAxes)
    ax.annotate("", xy=(x1, y_frac), xytext=(x0, y_frac),
                xycoords=trans, textcoords=trans,
                arrowprops=dict(arrowstyle="<->", color=C_COTA, linewidth=0.8))
    ax.annotate(texto, ((x0 + x1) / 2, y_frac), xycoords=trans,
                textcoords="offset points", xytext=(0, 3), ha="center",
                va="bottom", fontsize=7, color=C_COTA)


def _cota_v(ax, y0: float, y1: float, x_frac: float, texto: str) -> None:
    """Cota vertical entre las ordenadas `y0`–`y1` (en datos), apoyada sobre la
    franja `x_frac` (fracción de los ejes) del borde derecho del encuadre."""
    trans = blended_transform_factory(ax.transAxes, ax.transData)
    ax.annotate("", xy=(x_frac, y1), xytext=(x_frac, y0),
                xycoords=trans, textcoords=trans,
                arrowprops=dict(arrowstyle="<->", color=C_COTA, linewidth=0.8))
    ax.annotate(texto, (x_frac, (y0 + y1) / 2), xycoords=trans,
                textcoords="offset points", xytext=(-3, 0), ha="right",
                va="center", rotation=90, fontsize=7, color=C_COTA)
