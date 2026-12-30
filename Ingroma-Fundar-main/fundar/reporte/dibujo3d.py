"""
Dibujo 3D de la zapata (compartido entre la UI interactiva y el PDF).

El dibujo anterior usaba `ax.bar3d`, que con varios prismas y transparencias
ordena mal las caras (el "painter's algorithm" de mplot3d ordena por
profundidad media de cada polígono) y, con `shade=False`, pintaba todas las
caras del mismo color plano: el modelo se veía sin volumen y con caras
"rotas" al rotar.

Acá todas las caras de la escena (zapata y columna) se meten en UNA sola
`Poly3DCollection` con `zsort="average"` — así el ordenamiento se resuelve
entre todas las caras a la vez — y cada cara lleva un sombreado propio según
su orientación (tapa más clara, laterales más oscuros), lo que devuelve la
sensación de volumen sin necesitar luces. La proyección es ortográfica
(isométrica real, sin fuga) y la caja de aspecto usa las dimensiones
VERDADERAS del modelo, para que una base de 2×3 m se vea 2×3.

No se dibuja el terreno/pozo de excavación: el modelo muestra solo los
elementos estructurales (zapata, columna y armadura), que es lo que importa
para verificar geometría y armado. Las cotas Df/h se acotan igual, como
referencia de nivel, sin necesidad de dibujar el suelo.

No fija backend de matplotlib: lo importan tanto la UI (TkAgg) como los
esquemas del PDF (Agg).
"""

from __future__ import annotations

import types

from ..calculo.estructural import _posiciones_y_diametros_barras_tronco

# Paleta (coherente con la UI y los esquemas 2D).
C_BASE = "#dbe6f7"
C_COL = "#a9c2ea"
C_LINEA = "#2b5aa8"
C_SUELO = "#efe6d2"
C_TERRENO = "#9a8a6a"
C_ARM = "#a3491f"
MUTED = "#6b7280"
TEXTO = "#1f2937"

# Factor de sombreado por orientación de cara (simula una luz cenital).
_FACTOR_CARA = {"top": 1.0, "bottom": 0.60, "y": 0.90, "x": 0.78}


class Recolector:
    """Se pasa en lugar del Axes3D para obtener la geometría (volúmenes y armadura) sin dibujarla ni cargar
    matplotlib: con ella `escena3d.py` arma el modelo que gira en la versión web."""

    def __init__(self) -> None:
        self.cajas: list[tuple] = []            # (x0, x1, y0, y1, z0, z1, color)
        self.segmentos: list[tuple[list, float]] = []   # (polilínea, grosor)


def _agregar_cajas(ax, cajas: list, alpha: float) -> None:
    if isinstance(ax, Recolector):
        ax.cajas += cajas
        return
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    caras = [c for x0, x1, y0, y1, z0, z1, color in cajas
             for c in _caras_caja(x0, x1, y0, y1, z0, z1, color, alpha=alpha)]
    ax.add_collection3d(Poly3DCollection(
        [c[0] for c in caras],
        facecolors=[c[1] for c in caras],
        edgecolors=[c[2] for c in caras],
        linewidths=0.7,
        zsort="average",
    ))


def _agregar_segmentos(ax, segmentos: list, grosor: float) -> None:
    if isinstance(ax, Recolector):
        ax.segmentos += [(s, grosor) for s in segmentos]
        return
    from mpl_toolkits.mplot3d.art3d import Line3DCollection
    ax.add_collection3d(Line3DCollection(segmentos, colors=C_ARM, linewidths=grosor))


def rgb(color: str) -> tuple[int, int, int]:
    """«#rrggbb» -> (r, g, b) de 0 a 255."""
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _sombra(color, factor: float, alpha: float = 1.0):
    r, g, b = (c / 255 for c in rgb(color))
    return (r * factor, g * factor, b * factor, alpha)


def _caras_caja(x0, x1, y0, y1, z0, z1, color, borde=True, alpha: float = 1.0):
    """Las 6 caras de un prisma recto como (vértices, color_sombreado, borde).

    `alpha` < 1 deja el volumen semitransparente — así la armadura que va
    "dentro" (zsort de mplot3d no hace un z-buffer real entre distintas
    colecciones) se ve a través del hormigón, como en un visor de armado.
    """
    caras = [
        ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], "top"),
        ([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], "bottom"),
        ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], "y"),
        ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], "y"),
        ([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], "x"),
        ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], "x"),
    ]
    return [(v, _sombra(color, _FACTOR_CARA[o], alpha), C_LINEA if borde else "none")
            for v, o in caras]


def _segmentos_armadura_tronco(
    tronco, bx: float, by: float, pos_x: float, pos_y: float,
    z_bottom: float, z_col_base: float, z_top: float, recub_base: float,
) -> tuple[list, list]:
    """Segmentos 3D de la armadura del tronco (barras longitudinales +
    estribos), en las posiciones reales de `tronco` si tiene armadura barra
    a barra cargada (n_esquina/n_cara_x/n_cara_y), o en las 4 esquinas de la
    columna si no. Las barras longitudinales bajan hasta `z_bottom` (nivel
    de la parrilla inferior de la base, art. 25.3.1: apoyan sobre ella,
    igual que en el corte 2D `esquemas._dibujar_elevacion_tronco`) y, si
    `tronco.gancho_espera`, rematan en una patilla a 90° (tramo recto de
    longitud `patilla_efectiva`, doblada a la altura de la parrilla inferior
    hacia afuera por la cara más cercana, apoyando sobre la malla); los
    estribos se ubican solo dentro de la columna, entre `z_col_base`
    (tope de la base) y `z_top`.

    Devuelve (segmentos_longitudinales, segmentos_estribos)."""
    if tronco is not None and tronco.n_barras_long > 0:
        try:
            columna_dummy = types.SimpleNamespace(bx=bx, by=by)
            pts = _posiciones_y_diametros_barras_tronco(tronco, columna_dummy)
        except ValueError:
            pts = []
    else:
        pts = []
    gancho = tronco is not None and tronco.gancho_espera
    if pts:
        longitudinales = []
        for x, y, d in pts:
            px, py = pos_x + x, pos_y + y
            longitudinales.append([(px, py, z_bottom), (px, py, z_top)])
            if gancho:
                leg = tronco.patilla_efectiva(d)
                # La patilla dobla 90° a la altura de la parrilla inferior,
                # hacia afuera por la cara más cercana de la sección (la que
                # tiene mayor proporción de invasión respecto de su semilado),
                # de modo que su tramo recto quede apoyado sobre la malla.
                rx_n = abs(x) / (bx / 2) if bx else 0.0
                ry_n = abs(y) / (by / 2) if by else 0.0
                if rx_n >= ry_n:
                    ex, ey = px + (leg if x >= 0 else -leg), py
                else:
                    ex, ey = px, py + (leg if y >= 0 else -leg)
                longitudinales.append([(px, py, z_bottom), (ex, ey, z_bottom)])
    else:
        longitudinales = [
            [(pos_x + sx * (bx / 2 - recub_base - 0.01),
              pos_y + sy * (by / 2 - recub_base - 0.01), z_bottom),
             (pos_x + sx * (bx / 2 - recub_base - 0.01),
              pos_y + sy * (by / 2 - recub_base - 0.01), z_top)]
            for sx in (-1, 1) for sy in (-1, 1)
        ]

    estribos: list = []
    if tronco is not None and tronco.d_estribos > 0 and tronco.sep_estribos > 0:
        d_prima = tronco.recubrimiento + tronco.d_estribos / 2.0
        ex, ey = bx / 2 - d_prima, by / 2 - d_prima
        if ex > 0 and ey > 0:
            n_estribos = max(int((z_top - z_col_base) // tronco.sep_estribos) + 1, 1)
            for i in range(n_estribos + 1):
                z = z_col_base + i * tronco.sep_estribos
                if z > z_top:
                    break
                x0, x1 = pos_x - ex, pos_x + ex
                y0, y1 = pos_y - ey, pos_y + ey
                estribos.append([(x0, y0, z), (x1, y0, z), (x1, y1, z),
                                  (x0, y1, z), (x0, y0, z)])
    return longitudinales, estribos


def dibujar_zapata_3d(
    ax,
    L: float, B: float, h: float, Df: float,
    bx: float, by: float,
    pos_x: float = 0.0, pos_y: float = 0.0,
    arm: dict | None = None,
    recub: float = 0.05,
    cotas: bool = True,
    tronco_h: float | None = None,
    tronco=None,
) -> None:
    """Dibuja el modelo 3D (terreno, zapata, columna/tronco y armadura) sobre
    un Axes3D ya creado. No toca la vista (elev/azim) del eje.

    arm: dict con n_barras_x / n_barras_y (armadura del último cálculo), o None.
    cotas: rotula L, B, h y Df junto al modelo.
    tronco_h: altura real del tronco de columna, si está cargada; si es None
        se usa una altura cosmética por defecto (0.25·Df, mínimo 0.35 m).
    tronco: `core.geometria.Tronco` del último cálculo, para dibujar su
        armadura longitudinal y estribos en sus posiciones reales; si es
        None (o sin armadura barra a barra cargada) se dibujan solo las 4
        varillas de espera de las esquinas, como antes.
    """
    # Altura del tronco medida desde el arranque de columna (tope de la base):
    # la real (`tronco.altura`) si se cargó, si no la que llegue por `tronco_h`
    # o una cosmética por defecto. El tope se ubica a esa altura SOBRE el tope
    # de la base — no sobre el NTN—, para que el tronco quede correctamente
    # enterrado o sobresaliente respecto del terreno natural (z=0).
    if tronco is not None and getattr(tronco, "altura", 0.0) > 0:
        col_sobre, tronco_definido = tronco.altura, True
    elif tronco_h and tronco_h > 0:
        col_sobre, tronco_definido = tronco_h, True
    else:
        col_sobre, tronco_definido = max(0.35, 0.25 * Df), False
    z_fondo, z_top_zap = -Df, -Df + h
    z_top_col = z_top_zap + col_sobre
    margen = max(L, B) * 0.28   # aire alrededor del modelo para cotas/rótulos
    rx = L / 2 + margen
    ry = B / 2 + margen

    cajas: list = []

    # Zapata y columna/tronco (únicos volúmenes de la escena: sin terreno).
    # Semitransparentes para que la armadura se vea "dentro" del hormigón.
    # mplot3d ordena todas las caras (una sola colección) contra cada
    # colección de armadura como un bloque, así que cuando el hormigón "gana"
    # el orden queda pintado sobre las barras: con un alpha más bajo la
    # armadura del tronco sigue leyéndose a través del hormigón y no se
    # "oculta".
    alpha_horm = 0.42 if arm else 1.0
    cajas.append((-L / 2, L / 2, -B / 2, B / 2, z_fondo, z_top_zap, C_BASE))
    cajas.append((pos_x - bx / 2, pos_x + bx / 2, pos_y - by / 2, pos_y + by / 2,
                  z_top_zap, z_top_col, C_COL))

    _agregar_cajas(ax, cajas, alpha_horm)

    # Nivel de terreno natural (z=0): solo una línea de referencia fina, sin
    # el volumen de suelo, para poder ubicar Df/h de un vistazo.
    if not isinstance(ax, Recolector):
        ax.plot([-rx, rx, rx, -rx, -rx], [-ry, -ry, ry, ry, -ry], [0, 0, 0, 0, 0],
                color=C_TERRENO, linewidth=1.0, linestyle=(0, (5, 4)))

    # Malla de armadura inferior (parrilla en ambas direcciones) + superior
    # (levantamiento, B.9, si se adoptó) + armadura del tronco, si ya hay un
    # cálculo.
    if arm:
        db_base = arm.get("d_x") or arm.get("d_y") or 0.016
        z_barra_x = z_fondo + recub
        z_barra_y = z_fondo + recub + 0.012   # separa visualmente la capa cruzada
        # Patilla (gancho a 90°) de la malla inferior: sube desde la barra
        # hasta 12·db (o la patilla adoptada), sin pasar el recubrimiento
        # superior de la base.
        patilla_base = arm.get("patilla") or (12 * db_base)
        xi, xf = -L / 2 + recub, L / 2 - recub
        yi, yf = -B / 2 + recub, B / 2 - recub
        n_x, n_y = arm.get("n_barras_x"), arm.get("n_barras_y")
        segs_x, segs_y = [], []
        if n_x:
            z_gancho_x = min(z_barra_x + patilla_base, z_top_zap - recub)
            for i in range(n_x):
                yy = yi + (i + 0.5) * (B - 2 * recub) / n_x
                segs_x.append([(xi, yy, z_barra_x), (xf, yy, z_barra_x)])
                # gancho a 90° hacia arriba en ambos extremos de la barra
                segs_x.append([(xi, yy, z_barra_x), (xi, yy, z_gancho_x)])
                segs_x.append([(xf, yy, z_barra_x), (xf, yy, z_gancho_x)])
        if n_y:
            z_gancho_y = min(z_barra_y + patilla_base, z_top_zap - recub)
            for i in range(n_y):
                xx = xi + (i + 0.5) * (L - 2 * recub) / n_y
                segs_y.append([(xx, yi, z_barra_y), (xx, yf, z_barra_y)])
                segs_y.append([(xx, yi, z_barra_y), (xx, yi, z_gancho_y)])
                segs_y.append([(xx, yf, z_barra_y), (xx, yf, z_gancho_y)])
        if segs_x or segs_y:
            _agregar_segmentos(ax, segs_x + segs_y, 1.6)

        # Malla superior (armadura de levantamiento, B.9): solo si se
        # adoptó (n_barras_x_top/n_barras_y_top > 0).
        n_x_top = arm.get("n_barras_x_top")
        n_y_top = arm.get("n_barras_y_top")
        if n_x_top or n_y_top:
            z_barra_x_top = z_top_zap - recub
            z_barra_y_top = z_top_zap - recub - 0.012
            segs_x_top, segs_y_top = [], []
            if n_x_top:
                for i in range(n_x_top):
                    yy = -B / 2 + recub + (i + 0.5) * (B - 2 * recub) / n_x_top
                    segs_x_top.append([(-L / 2 + recub, yy, z_barra_x_top),
                                        (L / 2 - recub, yy, z_barra_x_top)])
            if n_y_top:
                for i in range(n_y_top):
                    xx = -L / 2 + recub + (i + 0.5) * (L - 2 * recub) / n_y_top
                    segs_y_top.append([(xx, -B / 2 + recub, z_barra_y_top),
                                        (xx, B / 2 - recub, z_barra_y_top)])
            _agregar_segmentos(ax, segs_x_top + segs_y_top, 1.6)

        # Armadura del tronco: barras longitudinales (desde la parrilla
        # inferior, sobre la que apoyan, hasta el tope de la columna) +
        # estribos, en sus posiciones reales si se cargó la armadura barra a
        # barra; si no, 4 varillas de espera en las esquinas (comportamiento
        # previo).
        # Las barras del tronco apoyan apenas por encima de la malla inferior
        # (deja pasar sus dos capas, ~2·db_base) para que su patilla no se
        # mezcle con la armadura inferior de la base.
        z_apoyo_tronco = min(z_fondo + recub + 2 * db_base, z_top_zap - 0.01)
        longitudinales, estribos = _segmentos_armadura_tronco(
            tronco, bx, by, pos_x, pos_y, z_apoyo_tronco, z_top_zap, z_top_col, recub)
        if longitudinales:
            _agregar_segmentos(ax, longitudinales, 1.6)
        if estribos:
            _agregar_segmentos(ax, estribos, 1.0)

    if isinstance(ax, Recolector):
        return

    if cotas:
        dz = 0.06 * (Df + col_sobre)
        ax.text(0, -B / 2 - margen * 0.35, z_fondo - dz, f"L = {L:g} m",
                color=TEXTO, fontsize=7, ha="center", va="top")
        ax.text(-L / 2 - margen * 0.35, 0, z_fondo - dz, f"B = {B:g} m",
                color=TEXTO, fontsize=7, ha="center", va="top")
        ax.text(L / 2 + margen * 0.18, B / 2 + margen * 0.18,
                (z_fondo + z_top_zap) / 2, f"h = {h:g} m",
                color=TEXTO, fontsize=7, ha="left", va="center")
        ax.text(-L / 2 - margen * 0.18, -B / 2 - margen * 0.18, z_fondo / 2,
                f"Df = {Df:g} m", color=MUTED, fontsize=7, ha="right",
                va="center")

        # Relación del tope del tronco con el terreno natural (NTN, z=0):
        # cuánto se entierra o sobresale, para que sea explícito en el 3D.
        if z_top_col < -1e-9:
            nota = f"tronco: {-z_top_col:.2f} m bajo NTN"
        elif z_top_col > 1e-9:
            nota = f"tronco: {z_top_col:.2f} m sobre NTN"
        else:
            nota = "tronco: tope a NTN"
        if not tronco_definido:
            nota += " (estimado)"
        ax.text(pos_x + bx / 2 + 0.03, pos_y, max(z_top_col, 0.0) + 0.04, nota,
                color=MUTED, fontsize=6.5, ha="left", va="bottom")

    # Encuadre con proporciones REALES (una base 2×3 se ve 2×3) y proyección
    # ortográfica: vista isométrica sin deformación de fuga. El tope del
    # encuadre nunca baja del NTN (z=0), aun con el tronco enterrado, para no
    # recortar la línea de terreno ni la nota.
    z0, z1 = z_fondo - 0.15, max(z_top_col, 0.0) + 0.15
    ax.set_xlim(-rx, rx)
    ax.set_ylim(-ry, ry)
    ax.set_zlim(z0, z1)
    try:
        ax.set_box_aspect((2 * rx, 2 * ry, z1 - z0))
    except AttributeError:
        pass   # matplotlib viejo sin set_box_aspect
    try:
        ax.set_proj_type("ortho")
    except AttributeError:
        pass


def dibujar_base_combinada_3d(
    ax,
    L: float, B: float, h: float, Df: float,
    columnas: list,
    limites_tributarios: list[tuple[float, float]] | None = None,
    troncos: list | None = None,
    arm: dict | None = None,
    recub: float = 0.05,
    cotas: bool = True,
) -> None:
    """Como `dibujar_zapata_3d`, generalizado a una base combinada de N
    columnas: una única losa/zapata corrida con N prismas de columna/tronco.

    columnas: lista de `core.geometria.Columna` (bx, by, pos_x, pos_y).
    limites_tributarios: (x_lo, x_hi) por columna (ver
        `calculo.combinada.limites_tributarios`), para bandear la armadura
        transversal de cada columna en su franja; si es None, se dibuja solo
        la armadura longitudinal.
    troncos: `core.geometria.Tronco` por columna (o None), en el mismo orden
        que `columnas`.
    arm: `ResultadoBaseCombinada.armaduras` del último cálculo, o None.
    """
    troncos = troncos or [None] * len(columnas)
    alturas_tronco = [
        (tr.altura if tr is not None and tr.altura > 0 else max(0.35, 0.25 * Df))
        for tr in troncos
    ]
    col_sobre_max = max(alturas_tronco) if alturas_tronco else max(0.35, 0.25 * Df)
    z_fondo, z_top_zap = -Df, -Df + h
    margen = max(L, B) * 0.28
    rx = L / 2 + margen
    ry = B / 2 + margen

    cajas: list = []
    alpha_horm = 0.42 if arm else 1.0
    cajas.append((-L / 2, L / 2, -B / 2, B / 2, z_fondo, z_top_zap, C_BASE))
    for col, col_sobre in zip(columnas, alturas_tronco):
        z_top_col = z_top_zap + col_sobre
        cajas.append((col.pos_x - col.bx / 2, col.pos_x + col.bx / 2,
                      col.pos_y - col.by / 2, col.pos_y + col.by / 2,
                      z_top_zap, z_top_col, C_COL))

    _agregar_cajas(ax, cajas, alpha_horm)

    if not isinstance(ax, Recolector):
        ax.plot([-rx, rx, rx, -rx, -rx], [-ry, -ry, ry, ry, -ry], [0, 0, 0, 0, 0],
                color=C_TERRENO, linewidth=1.0, linestyle=(0, (5, 4)))

    if arm:
        db_base = arm.get("d_x") or arm.get("d_y") or 0.016
        z_barra_long = z_fondo + recub       # capa inferior: armadura longitudinal (x)
        z_barra_trans = z_fondo + recub + 0.012  # capa superior: transversal (y), por columna
        patilla_base = arm.get("patilla") or (12 * db_base)
        xi, xf = -L / 2 + recub, L / 2 - recub
        yi, yf = -B / 2 + recub, B / 2 - recub
        z_gancho_long = min(z_barra_long + patilla_base, z_top_zap - recub)
        z_gancho_trans = min(z_barra_trans + patilla_base, z_top_zap - recub)
        n_top = arm.get("n_barras_top")
        segs_long, segs_trans = [], []
        if n_top:
            for i in range(n_top):
                yy = yi + (i + 0.5) * (B - 2 * recub) / n_top
                segs_long.append([(xi, yy, z_barra_long), (xf, yy, z_barra_long)])
                # gancho a 90° hacia arriba en ambos extremos
                segs_long.append([(xi, yy, z_barra_long), (xi, yy, z_gancho_long)])
                segs_long.append([(xf, yy, z_barra_long), (xf, yy, z_gancho_long)])
        if limites_tributarios is not None:
            n_y_por_col = arm.get("n_barras_y") or [0] * len(columnas)
            for (x_lo, x_hi), n_y in zip(limites_tributarios, n_y_por_col):
                if not n_y:
                    continue
                x_lo_r = max(x_lo, -L / 2 + recub)
                x_hi_r = min(x_hi, L / 2 - recub)
                if x_hi_r <= x_lo_r:
                    continue
                for i in range(n_y):
                    xx = x_lo_r + (i + 0.5) * (x_hi_r - x_lo_r) / n_y
                    segs_trans.append([(xx, yi, z_barra_trans), (xx, yf, z_barra_trans)])
                    segs_trans.append([(xx, yi, z_barra_trans), (xx, yi, z_gancho_trans)])
                    segs_trans.append([(xx, yf, z_barra_trans), (xx, yf, z_gancho_trans)])
        if segs_long or segs_trans:
            _agregar_segmentos(ax, segs_long + segs_trans, 1.6)

        z_apoyo_tronco = min(z_fondo + recub + 2 * db_base, z_top_zap - 0.01)
        for col, tr, col_sobre in zip(columnas, troncos, alturas_tronco):
            longitudinales, estribos = _segmentos_armadura_tronco(
                tr, col.bx, col.by, col.pos_x, col.pos_y,
                z_apoyo_tronco, z_top_zap, z_top_zap + col_sobre, recub)
            if longitudinales:
                _agregar_segmentos(ax, longitudinales, 1.6)
            if estribos:
                _agregar_segmentos(ax, estribos, 1.0)

    if isinstance(ax, Recolector):
        return

    if cotas:
        dz = 0.06 * (Df + col_sobre_max)
        ax.text(0, -B / 2 - margen * 0.35, z_fondo - dz, f"L = {L:g} m",
                color=TEXTO, fontsize=7, ha="center", va="top")
        ax.text(-L / 2 - margen * 0.35, 0, z_fondo - dz, f"B = {B:g} m",
                color=TEXTO, fontsize=7, ha="center", va="top")
        ax.text(L / 2 + margen * 0.18, B / 2 + margen * 0.18,
                (z_fondo + z_top_zap) / 2, f"h = {h:g} m",
                color=TEXTO, fontsize=7, ha="left", va="center")
        ax.text(-L / 2 - margen * 0.18, -B / 2 - margen * 0.18, z_fondo / 2,
                f"Df = {Df:g} m", color=MUTED, fontsize=7, ha="right",
                va="center")

    z0, z1 = z_fondo - 0.15, max(z_top_zap + col_sobre_max, 0.0) + 0.15
    ax.set_xlim(-rx, rx)
    ax.set_ylim(-ry, ry)
    ax.set_zlim(z0, z1)
    try:
        ax.set_box_aspect((2 * rx, 2 * ry, z1 - z0))
    except AttributeError:
        pass
    try:
        ax.set_proj_type("ortho")
    except AttributeError:
        pass
