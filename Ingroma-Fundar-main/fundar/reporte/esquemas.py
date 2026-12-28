"""
Esquemas gráficos de la fundación (planta, cortes X-X/Y-Y y vista 3D) para
la memoria de cálculo en PDF.

Funciones puras y headless (matplotlib, backend "Agg"): reciben un
`ResultadoZapata` ya calculado y devuelven una `matplotlib.figure.Figure`.
No dependen de la interfaz: las mismas figuras se ven en pantalla, en la web y en
las memorias.
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle, Circle

from ..core.unidades import desde_canonico
from .dibujo3d import dibujar_zapata_3d, dibujar_base_combinada_3d

# Paleta (coherente con la UI).
C_BASE = "#dbe6f7"
C_COL = "#a9c2ea"
C_LINEA = "#2b5aa8"
C_SUELO = "#efe6d2"
C_TERRENO = "#9a8a6a"
C_ARM = "#a3491f"
C_ARM_TOP = "#7a2fb0"  # armadura superior (levantamiento, B.9) — distinta de
                       # la inferior porque en planta ambas caen superpuestas
MUTED = "#6b7280"
TEXTO = "#1f2937"
ACENTO_N = "#1d4ed8"    # N en compresión (mismo azul que "compresión" en el informe)
NARANJA_N = "#b45309"   # N en tracción (mismo tono que "tracción" en el informe)


def _datos(rz):
    e = rz.entrada
    return e["base"], e["columna"], e.get("db", 0.016), rz.armaduras


def _altura_tronco(rz, Df: float) -> float:
    """Altura del tronco dibujado sobre el arranque de columna: la real, si
    se cargó (`rz.entrada["tronco"]`), o una cosmética por defecto si no."""
    tronco = rz.entrada.get("tronco")
    if tronco is not None:
        return tronco.altura
    return max(0.35, 0.25 * Df)


def _cota(ax, x0, y0, x1, y1, texto, vertical=False) -> None:
    ax.plot([x0, x1], [y0, y1], color=MUTED, linewidth=0.8)
    if vertical:
        ax.plot([x0 - 0.02, x0 + 0.02], [y0, y0], color=MUTED, linewidth=0.8)
        ax.plot([x1 - 0.02, x1 + 0.02], [y1, y1], color=MUTED, linewidth=0.8)
        ax.text(x0 - 0.06, (y0 + y1) / 2, texto, color=TEXTO, fontsize=7,
                ha="right", va="center", rotation=90)
    else:
        ax.plot([x0, x0], [y0 - 0.02, y0 + 0.02], color=MUTED, linewidth=0.8)
        ax.plot([x1, x1], [y1 - 0.02, y1 + 0.02], color=MUTED, linewidth=0.8)
        ax.text((x0 + x1) / 2, y0 - 0.08, texto, color=TEXTO, fontsize=7,
                ha="center", va="top")


def fig_planta(rz) -> Figure:
    """Vista en planta: base, columna (con excentricidad si la hay), malla
    de armadura (inferior y, punteada, superior si hubo levantamiento B.9),
    armadura longitudinal del tronco (si lo hay) y cotas L/B."""
    base, col, _db, arm = _datos(rz)
    L, B = base.L, base.B
    fig = Figure(figsize=(5.2, 5.2 * B / L if L else 5.2), dpi=150)
    ax = fig.add_subplot(111)
    ax.set_aspect("equal")
    ax.add_patch(Rectangle((-L / 2, -B / 2), L, B, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    ax.add_patch(Rectangle((col.pos_x - col.bx / 2, col.pos_y - col.by / 2),
                            col.bx, col.by, facecolor=C_COL, edgecolor=C_LINEA,
                            linewidth=1.5))
    ax.text(col.pos_x, col.pos_y, f"{col.bx:g}×{col.by:g}", color=C_LINEA,
            fontsize=6, ha="center", va="center")

    recub = base.recubrimiento
    n_x, n_y = arm.get("n_barras_x"), arm.get("n_barras_y")
    xi, xf = -L / 2 + recub, L / 2 - recub
    yi, yf = -B / 2 + recub, B / 2 - recub
    if n_x:
        for i in range(n_x):
            yy = yi + (i + 0.5) * (yf - yi) / n_x
            ax.plot([xi, xf], [yy, yy], color=C_ARM, linewidth=0.6)
    if n_y:
        for i in range(n_y):
            xx = xi + (i + 0.5) * (xf - xi) / n_y
            ax.plot([xx, xx], [yi, yf], color=C_ARM, linewidth=0.6)

    n_x_top, n_y_top = arm.get("n_barras_x_top"), arm.get("n_barras_y_top")
    if n_x_top and n_y_top:
        for i in range(n_x_top):
            yy = yi + (i + 0.5) * (yf - yi) / n_x_top
            ax.plot([xi, xf], [yy, yy], color=C_ARM_TOP, linewidth=0.6, linestyle="--")
        for i in range(n_y_top):
            xx = xi + (i + 0.5) * (xf - xi) / n_y_top
            ax.plot([xx, xx], [yi, yf], color=C_ARM_TOP, linewidth=0.6, linestyle="--")
        ax.text(0, yf, "malla superior (levantamiento, B.9)", color=C_ARM_TOP,
                fontsize=6, ha="center", va="bottom")

    tronco = rz.entrada.get("tronco")
    if tronco is not None and tronco.n_barras_long > 0:
        from ..calculo.estructural import _posiciones_y_diametros_barras_tronco
        for x, y, d in _posiciones_y_diametros_barras_tronco(tronco, col):
            ax.add_patch(Circle((col.pos_x + x, col.pos_y + y), max(d / 2, 0.004),
                                 facecolor=C_ARM, edgecolor=C_ARM))

    margen = max(L, B) * 0.18
    _cota(ax, -L / 2, -B / 2 - margen * 0.6, L / 2, -B / 2 - margen * 0.6, f"L = {L:g} m")
    _cota(ax, -L / 2 - margen * 0.6, -B / 2, -L / 2 - margen * 0.6, B / 2, f"B = {B:g} m",
          vertical=True)
    ax.set_xlim(-L / 2 - margen, L / 2 + margen)
    ax.set_ylim(-B / 2 - margen, B / 2 + margen)
    ax.set_title("Planta", fontsize=9, color=TEXTO)
    ax.axis("off")
    fig.tight_layout()
    return fig


def _dibujar_armaduras_corte(ax, base, arm, db, dim, z_fondo, z_sup_base, eje_h) -> None:
    """Armadura de flexión de la base en el corte: la barra "en el plano" del
    corte se ve de perfil con gancho a 90° en ambos extremos (capa inferior);
    las barras de la dirección perpendicular se ven de punta (círculos). Si
    hubo levantamiento (B.9), suma la capa superior (recta, cerca de la cara
    superior, con su propio diámetro `db_top` si se adoptó distinto)."""
    recub = base.recubrimiento
    perp = "y" if eje_h == "x" else "x"
    n_inplane = arm.get(f"n_barras_{eje_h}")
    if n_inplane:
        n_perp = arm.get(f"n_barras_{perp}")
        z_barra = z_fondo + recub + db / 2
        patilla = arm.get("patilla") or (12 * db)
        z_gancho = min(z_barra + patilla, z_sup_base - 0.02)
        x_ini, x_fin = -dim / 2 + recub, dim / 2 - recub
        ax.plot([x_ini, x_ini, x_fin, x_fin], [z_gancho, z_barra, z_barra, z_gancho],
                color=C_ARM, linewidth=1.1)
        if n_perp:
            for i in range(n_perp):
                xx = x_ini + (i + 0.5) * (x_fin - x_ini) / n_perp
                ax.add_patch(Circle((xx, z_barra), db / 2, facecolor=C_ARM, edgecolor=C_ARM))

    n_inplane_top = arm.get(f"n_barras_{eje_h}_top")
    if n_inplane_top:
        db_top = arm.get("db_top") or db
        n_perp_top = arm.get(f"n_barras_{perp}_top")
        z_barra_top = z_sup_base - recub - db_top / 2
        x_ini, x_fin = -dim / 2 + recub, dim / 2 - recub
        patilla_top = arm.get("patilla_top")
        if patilla_top:
            # Gancho a 90° hacia abajo (hacia adentro de la base) en ambos
            # extremos de la barra superior.
            z_gancho_top = max(z_barra_top - patilla_top, z_fondo + recub + db_top)
            ax.plot([x_ini, x_ini, x_fin, x_fin],
                    [z_gancho_top, z_barra_top, z_barra_top, z_gancho_top],
                    color=C_ARM_TOP, linewidth=1.4)
        else:
            ax.plot([x_ini, x_fin], [z_barra_top, z_barra_top], color=C_ARM_TOP, linewidth=1.4)
        if n_perp_top:
            for i in range(n_perp_top):
                xx = x_ini + (i + 0.5) * (x_fin - x_ini) / n_perp_top
                ax.add_patch(Circle((xx, z_barra_top), db_top / 2,
                                     facecolor=C_ARM_TOP, edgecolor=C_ARM_TOP))


def fig_corte(rz, eje: str) -> Figure:
    """Corte X-X (eje="x", dirección L) o Y-Y (eje="y", dirección B): terreno,
    base (con su armadura inferior —y superior, si hubo levantamiento B.9—),
    tronco de columna y cotas Df/h."""
    base, col, db, arm = _datos(rz)
    if eje == "x":
        dim, dim_etq, bcol, pos = base.L, "L", col.bx, col.pos_x
    else:
        dim, dim_etq, bcol, pos = base.B, "B", col.by, col.pos_y
    h, Df = base.h, base.Df
    col_sobre = _altura_tronco(rz, Df)
    z_fondo, z_sup_base = -Df, -Df + h
    z_tope_tronco = z_sup_base + col_sobre
    # Alto visible: del fondo de la base al punto más alto entre el tope del
    # tronco y el NTN (z=0). Con el tronco enterrado (nivel sobre NTN negativo)
    # el tope del dibujo es el propio terreno natural, no el tronco.
    alto = Df + max(z_tope_tronco, 0.0)

    fig = Figure(figsize=(5.2, 5.2 * alto / dim if dim else 5.2), dpi=150)
    ax = fig.add_subplot(111)
    ax.set_aspect("equal")

    # Relleno de suelo (backfill) desde el tope de la base hasta el NTN (z=0):
    # el tramo enterrado, medido hasta el terreno natural y no hasta el tope
    # del tronco — así, con el tronco enterrado, el suelo llega hasta el NTN y
    # no queda un hueco blanco entre el tronco y el terreno.
    ax.add_patch(Rectangle((-dim / 2, z_sup_base), dim, max(-z_sup_base, 0.0),
                            facecolor=C_SUELO, edgecolor="none"))
    ax.plot([-dim / 2 - 0.15, dim / 2 + 0.15], [0, 0], color=C_TERRENO, linewidth=1.5)
    ax.add_patch(Rectangle((-dim / 2, z_fondo), dim, h, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    ax.add_patch(Rectangle((pos - bcol / 2, z_sup_base), bcol, col_sobre,
                            facecolor=C_COL, edgecolor=C_LINEA, linewidth=1.5))

    _dibujar_armaduras_corte(ax, base, arm, db, dim, z_fondo, z_sup_base, eje)

    margen = max(dim, alto) * 0.22
    _cota(ax, -dim / 2, z_fondo - margen * 0.5, dim / 2, z_fondo - margen * 0.5,
          f"{dim_etq} = {dim:g} m")
    _cota(ax, dim / 2 + margen * 0.4, z_fondo, dim / 2 + margen * 0.4, z_sup_base,
          f"h = {h:g} m", vertical=True)
    _cota(ax, -dim / 2 - margen * 0.4, 0, -dim / 2 - margen * 0.4, z_fondo,
          f"Df = {Df:g} m", vertical=True)
    ax.text(dim / 2 + 0.15, 0.015, "NTN", color=C_TERRENO, fontsize=6,
            fontweight="bold", ha="left", va="bottom")

    tronco = rz.entrada.get("tronco")
    if tronco is not None:
        # La cota de h_tronco recorre la extensión REAL del tronco
        # (desde el tope de la base hasta su tope), no un tramo fijo desde el
        # NTN: con el tronco enterrado, su tope queda por debajo del terreno.
        _cota(ax, dim / 2 + margen * 0.7, z_sup_base, dim / 2 + margen * 0.7,
              z_tope_tronco, f"h_tronco = {col_sobre:g} m", vertical=True)

    # Tronco: cota de su cara superior respecto del terreno natural (NTN, z=0).
    if z_tope_tronco < -1e-9:
        etiq_tronco = f"tronco: se entierra {-z_tope_tronco:g} m bajo NTN"
    elif z_tope_tronco > 1e-9:
        etiq_tronco = f"tronco: sobresale {z_tope_tronco:g} m sobre NTN"
    else:
        etiq_tronco = "tronco: tope a nivel de terreno natural"
    if tronco is None:
        etiq_tronco += " (altura no definida — estimada)"
    ax.text(0, z_fondo - margen * 0.85, etiq_tronco,
            color=MUTED, fontsize=6.5, ha="center", va="top", style="italic")

    ax.set_xlim(-dim / 2 - margen, dim / 2 + margen)
    ax.set_ylim(z_fondo - margen * 1.3, max(z_tope_tronco, 0.0) + margen * 0.3)
    ax.set_title(f"Corte {eje.upper()}-{eje.upper()}", fontsize=9, color=TEXTO)
    ax.axis("off")
    fig.tight_layout()
    return fig


def _dibujar_seccion_tronco(ax, tronco, columna, titulo: str) -> None:
    """Dibuja, en un Axes 2D ya creado, la sección transversal del tronco de
    columna (hormigón + estribo + barras de esquina/cara), a partir de las
    posiciones y diámetros reales calculados por
    `calculo.estructural._posiciones_y_diametros_barras_tronco` (barra a
    barra si se cargaron `n_esquina`/`n_cara_x`/`n_cara_y` —con el diámetro
    propio de cada grupo si difieren (`d_esquina`/`d_cara_x`/`d_cara_y`)—; si
    no, distribución uniforme por el perímetro con `d_barras_long`)."""
    from ..calculo.estructural import _posiciones_y_diametros_barras_tronco

    bx, by = columna.bx, columna.by
    ax.set_aspect("equal")
    ax.add_patch(Rectangle((-bx / 2, -by / 2), bx, by, facecolor=C_COL,
                            edgecolor=C_LINEA, linewidth=1.5))

    if tronco.d_estribos > 0:
        d_prima_estribo = tronco.recubrimiento + tronco.d_estribos / 2.0
        ex = bx / 2 - d_prima_estribo
        ey = by / 2 - d_prima_estribo
        if ex > 0 and ey > 0:
            ax.add_patch(Rectangle((-ex, -ey), 2 * ex, 2 * ey, facecolor="none",
                                    edgecolor=C_ARM, linewidth=1.1))

    pts = _posiciones_y_diametros_barras_tronco(tronco, columna) if tronco.n_barras_long > 0 else []
    for x, y, d in pts:
        radio = d / 2.0 if d > 0 else 0.006
        ax.add_patch(Circle((x, y), radio, facecolor=C_ARM, edgecolor=C_ARM))

    margen = max(bx, by) * 0.35
    diametros_distintos = len(set(tronco.diametros_presentes)) > 1
    if tronco.n_esquina:
        if diametros_distintos:
            detalle = (
                f"{tronco.n_barras_long} barras — 4 esq. Ø{tronco.diametro_esquina*1000:.0f} mm"
                + (f" + {tronco.n_cara_x} c/u cara X Ø{tronco.diametro_cara_x*1000:.0f} mm"
                   if tronco.n_cara_x else "")
                + (f" + {tronco.n_cara_y} c/u cara Y Ø{tronco.diametro_cara_y*1000:.0f} mm"
                   if tronco.n_cara_y else "")
            )
        else:
            detalle = (f"{tronco.n_barras_long} Ø{tronco.d_barras_long*1000:.0f} mm "
                       f"(4 esq. + {tronco.n_cara_x} c/u cara X + "
                       f"{tronco.n_cara_y} c/u cara Y)")
    else:
        detalle = f"{tronco.n_barras_long} Ø{tronco.d_barras_long*1000:.0f} mm"
    if tronco.d_estribos > 0:
        detalle += (f" — estribos Ø{tronco.d_estribos*1000:.0f} mm "
                    f"c/{tronco.sep_estribos*1000:.0f} mm")
    ax.text(0, -by / 2 - margen * 0.35, detalle, color=TEXTO, fontsize=6.3,
            ha="center", va="top")
    ax.set_xlim(-bx / 2 - margen, bx / 2 + margen)
    ax.set_ylim(-by / 2 - margen, by / 2 + margen)
    ax.set_title(titulo, fontsize=8.5, color=TEXTO)
    ax.axis("off")


def _dibujar_elevacion_tronco(ax, tronco, columna, base, eje: str, titulo: str,
                              db_base: float = 0.016) -> None:
    """Dibuja, en un Axes 2D ya creado, un corte longitudinal (elevación) del
    tronco de columna —apoyado sobre la base— con su armadura longitudinal
    de punta a punta, mostrando la patilla (gancho estándar a 90°, altura
    12·db, art. 25.3.1) en el extremo anclado dentro de la base cuando
    `tronco.gancho_espera` es True. Las barras se proyectan sobre el plano
    del corte (una línea por cada coordenada distinta a lo largo del eje
    mostrado, con el mayor diámetro de las que coincidan en esa coordenada),
    a partir de las posiciones y diámetros reales de
    `calculo.estructural._posiciones_y_diametros_barras_tronco`."""
    from ..calculo.estructural import _posiciones_y_diametros_barras_tronco

    dim = base.L if eje == "x" else base.B
    bcol = columna.bx if eje == "x" else columna.by
    pos = columna.pos_x if eje == "x" else columna.pos_y
    h, Df = base.h, base.Df
    col_sobre = tronco.altura
    z_fondo, z_sup_base = -Df, -Df + h
    z_tope = z_sup_base + col_sobre

    ax.set_aspect("equal")
    ax.plot([-dim / 2 - 0.15, dim / 2 + 0.15], [0, 0], color=C_TERRENO, linewidth=1.5)
    ax.add_patch(Rectangle((-dim / 2, z_fondo), dim, h, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    ax.add_patch(Rectangle((pos - bcol / 2, z_sup_base), bcol, col_sobre,
                            facecolor=C_COL, edgecolor=C_LINEA, linewidth=1.5))

    pts = _posiciones_y_diametros_barras_tronco(tronco, columna) if tronco.n_barras_long > 0 else []
    idx = 0 if eje == "x" else 1
    vistas: dict[float, float] = {}
    for p in pts:
        c = round(p[idx], 6)
        if c not in vistas or p[2] > vistas[c]:
            vistas[c] = p[2]
    # Mayor |coordenada| entre las barras del corte: marca dónde está la
    # cara ±`eje` del tronco, para que `signo_patilla` distinga las barras
    # de esa cara (doblan hacia afuera) de las intermedias (hacia adentro).
    extremo = max((abs(c) for c in vistas), default=0.0)

    # Profundidad disponible dentro de la base: la barra baja recta hasta
    # apoyar apenas por encima de la parrilla inferior (canto de la base menos
    # el recubrimiento y las dos capas de la malla inferior, ~2·db_base) y ahí
    # remata la patilla, de modo que el gancho quede un poco más arriba y no se
    # mezcle con la armadura inferior de la base (art. 25.3.1).
    disponible_base = max(h - base.recubrimiento - 2 * db_base, 0.02)
    z_barra_inf = z_sup_base - disponible_base
    automatico = not tronco.direccion_patilla
    for c, d in sorted(vistas.items()):
        xb = pos + c
        ax.plot([xb, xb], [z_tope, z_barra_inf], color=C_ARM, linewidth=1.3)
        if not tronco.gancho_espera:
            continue
        patilla = tronco.patilla_efectiva(d)
        es_exterior = extremo > 0 and abs(abs(c) - extremo) < 1e-6
        if automatico and not es_exterior:
            # Barra interior (cara perpendicular al corte): su patilla dobla
            # fuera del plano y se ve de frente → se marca con un círculo
            # sobre la parrilla inferior, en lugar de una línea.
            ax.add_patch(Circle((xb, z_barra_inf), max(d / 2.0, 0.004),
                                 facecolor=C_ARM, edgecolor=C_ARM))
            continue
        # Barra sobre la cara del corte (o dirección de patilla explícita): la
        # patilla se ve de perfil, doblada a 90° sobre la parrilla inferior.
        signo = tronco.signo_patilla(eje, c, extremo)
        if signo is not None:
            largo = max(min(patilla, dim / 2 - abs(xb - pos) - 0.02), 0.0)
            ax.plot([xb, xb + signo * largo], [z_barra_inf, z_barra_inf],
                    color=C_ARM, linewidth=1.3)

    ax.text(dim / 2 + 0.15, 0.015, "NTN", color=C_TERRENO, fontsize=6,
            fontweight="bold", ha="left", va="bottom")
    margen = max(dim, Df + col_sobre) * 0.22
    _cota(ax, -dim / 2, z_fondo - margen * 0.2, dim / 2, z_fondo - margen * 0.2,
          f"{'L' if eje == 'x' else 'B'} = {dim:g} m")
    _cota(ax, dim / 2 + margen * 0.4, z_fondo, dim / 2 + margen * 0.4, z_sup_base,
          f"h = {h:g} m", vertical=True)
    _cota(ax, dim / 2 + margen * 0.9, z_sup_base, dim / 2 + margen * 0.9, z_tope,
          f"h_tronco = {col_sobre:g} m", vertical=True)
    # Nota breve y legible (el detalle de patilla/dirección/anclaje va en la
    # sección "Armaduras adoptadas" del informe, a página completa; embutir
    # todo acá, en una columna de ~78 mm, lo volvía ilegible).
    detalle = ("con gancho a 90° de anclaje" if tronco.gancho_espera
               else "recta (sin gancho)")
    ax.text(0, z_fondo - margen * 0.85,
            f"Armadura long. del tronco {detalle}.", color=MUTED,
            fontsize=8, ha="center", va="top", style="italic")
    ax.set_xlim(-dim / 2 - margen, dim / 2 + margen)
    ax.set_ylim(z_fondo - margen * 1.3, z_tope + margen * 0.3)
    ax.set_title(titulo, fontsize=8.5, color=TEXTO)
    ax.axis("off")


def fig_tronco_elevacion(rz, eje: str) -> Figure | None:
    """Corte X-X (eje="x") o Y-Y (eje="y") del tronco de columna con su
    armadura longitudinal completa y la patilla de anclaje, si corresponde.
    Devuelve None si no hay tronco o es un pedestal de hormigón simple (sin
    armar)."""
    tronco = rz.entrada.get("tronco")
    if tronco is None or tronco.n_barras_long <= 0:
        return None
    base, col, db, _arm = _datos(rz)
    dim = base.L if eje == "x" else base.B
    alto = base.Df + tronco.altura
    fig = Figure(figsize=(5.2, 5.2 * alto / dim if dim else 5.2), dpi=150)
    ax = fig.add_subplot(111)
    _dibujar_elevacion_tronco(
        ax, tronco, col, base, eje,
        f"Corte {eje.upper()}-{eje.upper()} — armadura longitudinal del tronco",
        db_base=db)
    fig.tight_layout()
    return fig


def fig_tronco_seccion(rz) -> Figure | None:
    """Sección transversal del tronco de columna con su armadura (esquinas +
    barras de cara X/Y, y estribo), si hay tronco cargado y armado. Devuelve
    None si no hay tronco o es un pedestal de hormigón simple (sin armar)."""
    tronco = rz.entrada.get("tronco")
    if tronco is None or tronco.n_barras_long <= 0:
        return None
    _base, col, _db, _arm = _datos(rz)
    fig = Figure(figsize=(3.6, 3.6 * col.by / col.bx if col.bx else 3.6), dpi=150)
    ax = fig.add_subplot(111)
    _dibujar_seccion_tronco(ax, tronco, col, "Sección tronco — armadura")
    fig.tight_layout()
    return fig


def _criticas_compresion(rz) -> dict:
    """Combinación pésima en compresión (máx N) para servicio y última —
    la misma combinación gobernante que se muestra en el informe."""
    combos = rz.combinaciones
    out = {}
    for etiqueta, filtro in (("servicio", lambda c: c.es_servicio),
                             ("ultima", lambda c: c.es_ultima)):
        grupo = [c for c in combos if filtro(c)]
        out[etiqueta] = max(grupo, key=lambda c: c.N) if grupo else None
    return out


def _flecha(ax, x0, y0, dx, dy, color, lw=2.2):
    """Flecha recta simple (para N y V)."""
    ax.annotate(
        "", xy=(x0 + dx, y0 + dy), xytext=(x0, y0),
        arrowprops=dict(arrowstyle="-|>", color=color, linewidth=lw,
                        mutation_scale=14),
    )


def _flecha_momento(ax, x0, y0, radio, sentido, color, lw=2.0):
    """Arco con punta de flecha en un extremo, para representar un momento
    (vector M según la regla de la mano derecha, visto de perfil como una
    rotación en el plano del corte). `sentido` = +1 antihorario, -1 horario."""
    from matplotlib.patches import Arc
    import numpy as np

    theta1, theta2 = (20, 250) if sentido > 0 else (-70, 160)
    arco = Arc((x0, y0), 2 * radio, 2 * radio, angle=0,
               theta1=theta1, theta2=theta2, color=color, linewidth=lw)
    ax.add_patch(arco)
    ang_punta = theta2 if sentido > 0 else theta1
    rad = np.radians(ang_punta)
    xp, yp = x0 + radio * np.cos(rad), y0 + radio * np.sin(rad)
    # Tangente al círculo en ese punto, en el sentido de recorrido del arco.
    dxp = -np.sin(rad) * (1 if sentido > 0 else -1)
    dyp = np.cos(rad) * (1 if sentido > 0 else -1)
    ax.annotate("", xy=(xp + dxp * 0.001, yp + dyp * 0.001), xytext=(xp, yp),
                arrowprops=dict(arrowstyle="-|>", color=color, linewidth=lw,
                                mutation_scale=13))


def _n_tonf(valor_kn: float) -> float:
    return desde_canonico(valor_kn, "tonf", "fuerza")


def _m_tonfm(valor_knm: float) -> float:
    return desde_canonico(valor_knm, "tonf.m", "momento")


def _panel_cargas(ax, base, col, combo, encabezado: str, subtitulo: str,
                   eje: str, col_sobre: float) -> None:
    """Dibuja, en un Axes 2D, la proyección XZ (eje="x": dirección L, con
    Vx y My) o YZ (eje="y": dirección B, con Vy y Mx) de la fundación con
    las solicitaciones de `combo` aplicadas en el arranque de columna —
    mismo esquema de corte que `fig_corte`, con flechas. Unidades en Ton
    y Ton·m, igual que el resto de la interfaz.

    El panel se dibuja sobre una "tarjeta" (fondo claro con borde sutil)
    para separarlo visualmente de los paneles vecinos, y usa `set_anchor("N")`
    para que, aun cuando `set_aspect("equal")` reduzca el área de dibujo
    respecto de la celda de la grilla que le toca, quede siempre alineado
    arriba: sin eso, cada panel se centra verticalmente en su celda con un
    margen distinto según su contenido (según lleve o no arco de M), lo que
    hacía que el título de un panel invadiera el dibujo del panel vecino."""
    if eje == "x":
        dim, bcol, pos, V_kn, M_kn = base.L, col.bx, col.pos_x, combo.Vx, combo.My
    else:
        dim, bcol, pos, V_kn, M_kn = base.B, col.by, col.pos_y, combo.Vy, combo.Mx
    h, Df = base.h, base.Df
    z_fondo, z_sup_base = -Df, -Df + h
    z_arranque = z_sup_base + col_sobre   # tope real del tronco de columna dibujado

    ax.set_aspect("equal")
    ax.set_anchor("N")
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch(
        (-0.06, -0.06), 1.12, 1.20, transform=ax.transAxes, clip_on=False,
        boxstyle="round,pad=0.01,rounding_size=0.02", linewidth=0.9,
        edgecolor="#e2e8f0", facecolor="#f8fafc", zorder=-10))
    ax.plot([-dim / 2 - 0.15, dim / 2 + 0.15], [0, 0], color=C_TERRENO, linewidth=1.5)
    ax.add_patch(Rectangle((-dim / 2, z_fondo), dim, h, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    ax.add_patch(Rectangle((pos - bcol / 2, z_sup_base), bcol, col_sobre,
                            facecolor=C_COL, edgecolor=C_LINEA, linewidth=1.5))

    x0 = pos
    N_ton, V_ton, M_tonm = _n_tonf(combo.N), _n_tonf(V_kn), _m_tonfm(M_kn)
    V, M = abs(V_ton), abs(M_tonm)
    esc_l = max(dim, Df + col_sobre) * 0.5   # longitud de referencia p/flechas

    # N: flecha vertical al eje de la columna, apoyada sobre el arranque
    # (punta hacia abajo si comprime, hacia arriba si traccion/levantamiento).
    largo_n = esc_l * 0.85
    color_n = ACENTO_N if combo.N >= 0 else NARANJA_N
    if combo.N >= 0:
        _flecha(ax, x0, z_arranque + largo_n, 0, -largo_n, color_n)
    else:
        _flecha(ax, x0, z_arranque, 0, largo_n, color_n)
    ax.text(x0 + bcol / 2 + 0.05, z_arranque + largo_n, f"N = {N_ton:.2f} Ton",
            color=color_n, fontsize=7.3, fontweight="bold", ha="left", va="center")

    # V: flecha horizontal, por encima del arranque (no se cruza con N/M).
    # Rótulo a la izquierda del eje (N queda a la derecha, ver más abajo) para
    # que no se toquen entre sí. Siempre se rotula (incluso si es ~0), para
    # que quede claro que la carga horizontal fue considerada y no omitida.
    y_v = z_arranque + largo_n * 1.18
    if V > 1e-6:
        largo_v = esc_l * 0.55 if V_ton >= 0 else -esc_l * 0.55
        _flecha(ax, x0 - largo_v / 2, y_v, largo_v, 0, MUTED, lw=2.0)
        x_v_txt = min(x0 - bcol / 2 - 0.05, x0 - abs(largo_v) / 2 - 0.05)
        ax.text(x_v_txt, y_v, f"V = {V:.2f} Ton",
                color=MUTED, fontsize=7, ha="right", va="center")
    else:
        x_v_txt = x0 - bcol / 2 - 0.05
        ax.text(x_v_txt, y_v, "V ≈ 0", color=MUTED, fontsize=7,
                ha="right", va="center", style="italic")

    # M: arco con punta, sobre el eje de la columna, por encima de N y V.
    if M > 1e-6:
        radio = esc_l * 0.20
        y_m = y_v + esc_l * 0.28 + radio
        sentido = 1 if M_tonm >= 0 else -1
        _flecha_momento(ax, x0, y_m, radio, sentido, TEXTO)
        ax.text(x0, y_m + radio + 0.06, f"M = {M:.2f} Ton·m", color=TEXTO,
                fontsize=7, ha="center", va="bottom")
        y_tope = y_m + radio + 0.22
    else:
        y_tope = y_v + esc_l * 0.12

    margen = dim * 0.30
    ax.set_xlim(-dim / 2 - margen, dim / 2 + margen)
    ax.set_ylim(z_fondo - Df * 0.22, y_tope)
    ax.set_title(encabezado, fontsize=8.8, color=TEXTO, fontweight="bold", pad=24)
    ax.annotate(subtitulo, xy=(0.5, 1.0), xycoords="axes fraction",
                xytext=(0, 6), textcoords="offset points", color=MUTED,
                fontsize=7.4, ha="center", va="bottom", style="italic")
    ax.text(0, z_fondo - Df * 0.14, f"{combo.nombre}", color=MUTED,
            fontsize=7, ha="center", va="top", style="italic")
    ax.axis("off")


def fig_cargas(rz) -> Figure:
    """Esquema con las combinaciones pésimas (mayor compresión) de servicio y
    de última, proyectadas sobre los planos XZ (dirección L: Vx, My) e YZ
    (dirección B: Vy, Mx), con sus esfuerzos (N, V, M) aplicados sobre la
    fundación en el plano de arranque de columna. Unidades: Ton y Ton·m.

    Grilla de 2 columnas (plano XZ | plano YZ) × una fila por combinación
    (servicio / última), en vez de apilar los 4 paneles en una sola columna:
    con la misma información se usa menos alto total y cada fila queda
    identificada de un vistazo. Cada panel se ancla arriba de su celda
    (`_panel_cargas` hace `set_anchor("N")`) para que la mezcla de aspecto
    fijo (`set_aspect("equal")`) y contenido de altura variable (con o sin
    arco de M) no descentre el dibujo y arrastre su título sobre el panel
    vecino, que es lo que producía el amontonamiento de texto."""
    base, col, _db, _arm = _datos(rz)
    crit = _criticas_compresion(rz)

    filas = [(k, t) for k, t in (("servicio", "Servicio"), ("ultima", "Última"))
             if crit.get(k) is not None]
    if not filas:
        fig = Figure(figsize=(9.6, 3.2), dpi=150)
        ax = fig.add_subplot(111)
        ax.text(0.5, 0.5, "Sin combinaciones cargadas todavía.",
                color=MUTED, fontsize=9, ha="center", va="center", style="italic")
        ax.axis("off")
        return fig

    col_sobre = _altura_tronco(rz, base.Df)
    nfilas = len(filas)
    alto_fila = 3.4
    fig = Figure(figsize=(10.4, alto_fila * nfilas + 0.5), dpi=150)
    gs = fig.add_gridspec(nfilas, 2, hspace=0.55, wspace=0.16,
                           left=0.05, right=0.97, top=0.90, bottom=0.04)
    planos = ("plano XZ (Vx, My)", "plano YZ (Vy, Mx)")
    for fila, (clave, etiqueta) in enumerate(filas):
        combo = crit[clave]
        encabezado = f"{etiqueta} — pésima en compresión"
        for columna, eje in enumerate(("x", "y")):
            ax = fig.add_subplot(gs[fila, columna])
            _panel_cargas(ax, base, col, combo, encabezado, planos[columna],
                          eje, col_sobre)

    fig.suptitle("N: axial · V: corte · M: momento flector, aplicados en el "
                  "arranque de columna (Ton y Ton·m)",
                  fontsize=8, color=MUTED, style="italic", y=0.985)
    return fig


def fig_3d(rz) -> Figure:
    """Vista 3D isométrica de la base, columna/tronco, terreno perimetral y
    malla de armadura (dibujo compartido con la UI, ver `dibujo3d.py`)."""
    base, col, _db, arm = _datos(rz)

    fig = Figure(figsize=(5.6, 4.4), dpi=150)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor("white")
    ax.grid(False)
    ax.set_axis_off()   # el modelo lleva sus propias cotas; sin ejes de fondo

    tronco = rz.entrada.get("tronco")
    dibujar_zapata_3d(
        ax, base.L, base.B, base.h, base.Df, col.bx, col.by,
        pos_x=col.pos_x, pos_y=col.pos_y,
        arm=arm, recub=base.recubrimiento, cotas=True,
        tronco_h=tronco.altura if tronco is not None else None,
        tronco=tronco,
    )
    ax.view_init(elev=30, azim=-60)
    ax.set_title("Vista 3D", fontsize=9, color=TEXTO, pad=0)
    fig.tight_layout()
    return fig


# ===========================================================================
# Base combinada (N columnas) — ver `fundar.calculo.combinada`.
#
# Mismos principios que arriba (funciones puras, headless, reciben un
# `ResultadoBaseCombinada` ya calculado), adaptados a N columnas: planta y
# cortes con todas las columnas, y un esquema NUEVO específico de la base
# combinada (`fig_diagramas_combinada`) con los diagramas V(x)/M(x) de la
# acción de viga longitudinal, que no tiene análogo en la zapata aislada.
# ===========================================================================
def _datos_combinada(rc):
    e = rc.entrada
    return e["base"], e["columnas"], e.get("db", 0.016), rc.armaduras


def _altura_tronco_combinada(troncos, Df: float) -> list[float]:
    return [
        (tr.altura if tr is not None else max(0.35, 0.25 * Df))
        for tr in troncos
    ]


def fig_planta_combinada(rc) -> Figure:
    """Vista en planta de la base combinada: la losa corrida, las N columnas
    y la malla de armadura (transversal por franja tributaria + longitudinal
    en todo el largo), con cotas L/B."""
    base, columnas, _db, arm = _datos_combinada(rc)
    L, B = base.L, base.B
    fig = Figure(figsize=(6.4, 6.4 * B / L if L else 6.4), dpi=150)
    ax = fig.add_subplot(111)
    ax.set_aspect("equal")
    ax.add_patch(Rectangle((-L / 2, -B / 2), L, B, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    for i, col in enumerate(columnas, start=1):
        ax.add_patch(Rectangle((col.pos_x - col.bx / 2, col.pos_y - col.by / 2),
                                col.bx, col.by, facecolor=C_COL, edgecolor=C_LINEA,
                                linewidth=1.5))
        ax.text(col.pos_x, col.pos_y, f"C{i}", color=C_LINEA,
                fontsize=6.5, fontweight="bold", ha="center", va="center")

    recub = base.recubrimiento
    n_top = arm.get("n_barras_top")
    yi, yf = -B / 2 + recub, B / 2 - recub
    xi, xf = -L / 2 + recub, L / 2 - recub
    if n_top:
        for i in range(n_top):
            yy = yi + (i + 0.5) * (yf - yi) / n_top
            ax.plot([xi, xf], [yy, yy], color=C_ARM, linewidth=0.6)

    from ..calculo.combinada import limites_tributarios as _limites_trib
    limites = _limites_trib(base, columnas)
    n_y_por_col = arm.get("n_barras_y") or [0] * len(columnas)
    for (x_lo, x_hi), n_y in zip(limites, n_y_por_col):
        x_lo_r, x_hi_r = max(x_lo, xi), min(x_hi, xf)
        if x_hi_r <= x_lo_r:
            continue
        # límite de franja tributaria (línea punteada, referencia visual).
        ax.plot([x_lo, x_lo], [yi, yf], color=MUTED, linewidth=0.4, linestyle=":")
        if n_y:
            for i in range(n_y):
                xx = x_lo_r + (i + 0.5) * (x_hi_r - x_lo_r) / n_y
                ax.plot([xx, xx], [yi, yf], color=C_ARM, linewidth=0.6)

    margen = max(L, B) * 0.18
    _cota(ax, -L / 2, -B / 2 - margen * 0.6, L / 2, -B / 2 - margen * 0.6, f"L = {L:g} m")
    _cota(ax, -L / 2 - margen * 0.6, -B / 2, -L / 2 - margen * 0.6, B / 2, f"B = {B:g} m",
          vertical=True)
    ax.set_xlim(-L / 2 - margen, L / 2 + margen)
    ax.set_ylim(-B / 2 - margen, B / 2 + margen)
    ax.set_title("Planta — base combinada", fontsize=9, color=TEXTO)
    ax.axis("off")
    fig.tight_layout()
    return fig


def _dibujar_armaduras_corte_combinada(ax, base, columnas, arm, db, eje,
                                       z_fondo, z_sup_base) -> None:
    """Armadura de flexión de la base combinada en el corte, con la MISMA
    lógica visual que la zapata aislada (`_dibujar_armaduras_corte`): la barra
    "en el plano" del corte se ve de perfil con gancho a 90° en ambos extremos
    (capa inferior) y las de la dirección perpendicular, de punta (círculos).

    Cambia solo el modelo de armado propio de la base combinada: en el corte
    X-X (a lo largo de L) la armadura en el plano es la LONGITUDINAL (capas
    inferior y superior corridas en todo el largo) y de punta la TRANSVERSAL
    por franja tributaria; en el corte Y-Y (a través de la columna 1) es al
    revés (transversal de la franja en el plano, longitudinal de punta)."""
    recub = base.recubrimiento
    z_barra = z_fondo + recub + db / 2
    z_barra_top = z_sup_base - recub - db / 2
    patilla = arm.get("patilla") or (12 * db)
    z_gancho = min(z_barra + patilla, z_sup_base - 0.02)

    def _barra_en_plano(x_ini, x_fin, con_gancho):
        if con_gancho:
            ax.plot([x_ini, x_ini, x_fin, x_fin],
                    [z_gancho, z_barra, z_barra, z_gancho], color=C_ARM, linewidth=1.1)
        else:
            ax.plot([x_ini, x_fin], [z_barra, z_barra], color=C_ARM, linewidth=1.1)

    def _barras_de_punta(x_ini, x_fin, n, z):
        if not n:
            return
        for i in range(n):
            xx = x_ini + (i + 0.5) * (x_fin - x_ini) / n
            ax.add_patch(Circle((xx, z), db / 2, facecolor=C_ARM, edgecolor=C_ARM))

    n_y_por_col = arm.get("n_barras_y") or [0] * len(columnas)
    if eje == "x":
        x_ini, x_fin = -base.L / 2 + recub, base.L / 2 - recub
        # En el plano (longitudinal L): capa inferior con gancho y superior recta.
        if arm.get("n_barras_bot"):
            _barra_en_plano(x_ini, x_fin, con_gancho=True)
        if arm.get("n_barras_top"):
            ax.plot([x_ini, x_fin], [z_barra_top, z_barra_top], color=C_ARM, linewidth=1.1)
        # De punta (transversal): un círculo por barra en su x, franja por franja.
        from ..calculo.combinada import limites_tributarios as _limites_trib
        for (x_lo, x_hi), n_y in zip(_limites_trib(base, columnas), n_y_por_col):
            x_lo_r, x_hi_r = max(x_lo, x_ini), min(x_hi, x_fin)
            if x_hi_r > x_lo_r:
                _barras_de_punta(x_lo_r, x_hi_r, n_y, z_barra)
    else:
        x_ini, x_fin = -base.B / 2 + recub, base.B / 2 - recub
        # En el plano (transversal de la franja de la columna 1): capa inferior.
        if n_y_por_col[0]:
            _barra_en_plano(x_ini, x_fin, con_gancho=True)
        # De punta (longitudinal): capa inferior cerca del fondo y superior cerca
        # de la cara superior, repartidas a lo ancho de B.
        _barras_de_punta(x_ini, x_fin, arm.get("n_barras_bot"), z_barra)
        _barras_de_punta(x_ini, x_fin, arm.get("n_barras_top"), z_barra_top)


def fig_corte_combinada(rc, eje: str) -> Figure:
    """Corte X-X (eje="x": a lo largo de L, mostrando TODAS las columnas) o
    Y-Y (eje="y": a través de la primera columna, dirección B) de la base
    combinada. Mantiene la misma visual que el corte de la zapata aislada
    (`fig_corte`): relleno de suelo hasta el NTN, armadura de flexión dibujada
    en el corte y cota del tronco de columna cuando lo hay."""
    base, columnas, db, arm = _datos_combinada(rc)
    troncos = rc.entrada.get("troncos") or [None] * len(columnas)
    alturas = _altura_tronco_combinada(troncos, base.Df)
    hay_tronco = any(tr is not None for tr in troncos)
    h, Df = base.h, base.Df
    z_fondo, z_sup_base = -Df, -Df + h

    if eje == "x":
        dim, dim_etq = base.L, "L"
        cols_dibujo = list(zip(columnas, alturas))
        col_sobre_ref = max(alturas)
        fig_ancho = 7.4
    else:
        dim, dim_etq = base.B, "B"
        cols_dibujo = [(columnas[0], alturas[0])]
        col_sobre_ref = alturas[0]
        fig_ancho = 5.2
    alto = Df + col_sobre_ref
    fig = Figure(figsize=(fig_ancho, fig_ancho * alto / dim if dim else fig_ancho), dpi=150)
    ax = fig.add_subplot(111)
    ax.set_aspect("equal")

    # Relleno de suelo (backfill) desde el tope de la base hasta el NTN (z=0),
    # igual que en la zapata aislada: sin esto quedaba un hueco blanco entre la
    # base y el terreno natural.
    ax.add_patch(Rectangle((-dim / 2, z_sup_base), dim, max(-z_sup_base, 0.0),
                            facecolor=C_SUELO, edgecolor="none"))
    ax.plot([-dim / 2 - 0.15, dim / 2 + 0.15], [0, 0], color=C_TERRENO, linewidth=1.5)
    ax.add_patch(Rectangle((-dim / 2, z_fondo), dim, h, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.5))
    for col, col_sobre in cols_dibujo:
        pos = col.pos_x if eje == "x" else col.pos_y
        bcol = col.bx if eje == "x" else col.by
        ax.add_patch(Rectangle((pos - bcol / 2, z_sup_base), bcol, col_sobre,
                                facecolor=C_COL, edgecolor=C_LINEA, linewidth=1.5))

    _dibujar_armaduras_corte_combinada(ax, base, columnas, arm, db, eje,
                                       z_fondo, z_sup_base)

    margen = max(dim, alto) * 0.22
    _cota(ax, -dim / 2, z_fondo - margen * 0.5, dim / 2, z_fondo - margen * 0.5,
          f"{dim_etq} = {dim:g} m")
    _cota(ax, dim / 2 + margen * 0.4, z_fondo, dim / 2 + margen * 0.4, z_sup_base,
          f"h = {h:g} m", vertical=True)
    _cota(ax, -dim / 2 - margen * 0.4, 0, -dim / 2 - margen * 0.4, z_fondo,
          f"Df = {Df:g} m", vertical=True)
    if hay_tronco:
        _cota(ax, dim / 2 + margen * 0.9, z_sup_base, dim / 2 + margen * 0.9,
              z_sup_base + col_sobre_ref, f"h_tronco = {col_sobre_ref:g} m",
              vertical=True)
    ax.text(dim / 2 + 0.15, 0.015, "NTN", color=C_TERRENO, fontsize=6,
            fontweight="bold", ha="left", va="bottom")

    ax.set_xlim(-dim / 2 - margen, dim / 2 + margen)
    ax.set_ylim(z_fondo - margen * 1.3, max(z_sup_base + col_sobre_ref, 0.0) + margen * 0.3)
    ax.set_title(f"Corte {eje.upper()}-{eje.upper()} — base combinada"
                 + (" (a través de columna 1)" if eje == "y" else ""),
                 fontsize=9, color=TEXTO)
    ax.axis("off")
    fig.tight_layout()
    return fig


def fig_tronco_seccion_combinada(rc) -> Figure | None:
    """Secciones transversales (una por columna) de los troncos armados de
    la base combinada. Devuelve None si ninguna columna tiene tronco armado
    (todas sin tronco cargado o pedestal de hormigón simple)."""
    base, columnas, _db, _arm = _datos_combinada(rc)
    troncos = rc.entrada.get("troncos") or [None] * len(columnas)
    pares = [
        (i, tr, col) for i, (tr, col) in enumerate(zip(troncos, columnas), start=1)
        if tr is not None and tr.n_barras_long > 0
    ]
    if not pares:
        return None

    n = len(pares)
    fig = Figure(figsize=(3.6 * n, 3.6), dpi=150)
    for k, (i, tronco, col) in enumerate(pares, start=1):
        ax = fig.add_subplot(1, n, k)
        _dibujar_seccion_tronco(ax, tronco, col, f"Tronco C{i} — armadura")
    fig.tight_layout()
    return fig


def fig_tronco_elevacion_combinada(rc, eje: str) -> Figure | None:
    """Cortes X-X (eje="x") o Y-Y (eje="y") longitudinales (uno por columna)
    de los troncos armados de la base combinada, con su armadura
    longitudinal completa y la patilla de anclaje, si corresponde. Devuelve
    None si ninguna columna tiene tronco armado."""
    base, columnas, db, _arm = _datos_combinada(rc)
    troncos = rc.entrada.get("troncos") or [None] * len(columnas)
    pares = [
        (i, tr, col) for i, (tr, col) in enumerate(zip(troncos, columnas), start=1)
        if tr is not None and tr.n_barras_long > 0
    ]
    if not pares:
        return None

    n = len(pares)
    fig = Figure(figsize=(5.2 * n, 5.2), dpi=150)
    for k, (i, tronco, col) in enumerate(pares, start=1):
        ax = fig.add_subplot(1, n, k)
        _dibujar_elevacion_tronco(
            ax, tronco, col, base, eje,
            f"Tronco C{i} — corte {eje.upper()}-{eje.upper()}", db_base=db)
    fig.tight_layout()
    return fig


def _figura_con_mensaje(texto: str) -> Figure:
    fig = Figure(figsize=(9.6, 3.0), dpi=150)
    ax = fig.add_subplot(111)
    ax.text(0.5, 0.5, texto, color=MUTED, fontsize=9, ha="center", va="center", style="italic")
    ax.axis("off")
    return fig


def fig_diagramas_combinada(rc) -> Figure:
    """Esquema propio de la base combinada, sin análogo en la zapata aislada:
    reacciones de columna (N, combinación pésima en compresión última) sobre
    una elevación de la base, y los diagramas V(x)/M(x) de la acción de viga
    longitudinal (`calculo.combinada.diagrama_longitudinal`) alineados debajo,
    en Ton y Ton·m."""
    from ..calculo import combinada as comb
    from ..calculo.traslado import referir_a_la_base

    base, columnas, _db, _arm = _datos_combinada(rc)
    combos_ultima = [c for c in rc.combinaciones if c.es_ultima]
    if not combos_ultima:
        return _figura_con_mensaje("Sin combinaciones últimas cargadas todavía.")

    nombres_gob = {}
    for c in combos_ultima:
        nombres_gob.setdefault(c.nombre, []).append(c)
    nombre_gob = max(nombres_gob, key=lambda n: sum(c.N for c in nombres_gob[n]))
    fila_gob = nombres_gob[nombre_gob]

    troncos = rc.entrada["troncos"]
    al_pie = [referir_a_la_base(c, t, col, rc.entrada["hormigon"])
              for c, t, col in zip(fila_gob, troncos, columnas)]
    campo = comb.campo_presion_mayorada_combinada(
        al_pie, base, columnas, rc.entrada["suelo"], rc.entrada["hormigon"])
    if campo is None:
        return _figura_con_mensaje("Sin presión de contacto de equilibrio: la base vuelca o se levanta.")
    diag = comb.diagrama_longitudinal(campo, base, columnas, al_pie)
    xs_ton = diag.xs
    V_ton = [_n_tonf(v) for v in diag.V]
    M_tonm = [_m_tonfm(m) for m in diag.M]

    L = base.L
    fig = Figure(figsize=(9.6, 6.4), dpi=150)
    gs = fig.add_gridspec(3, 1, height_ratios=(1.1, 1.0, 1.0), hspace=0.55,
                          left=0.09, right=0.97, top=0.90, bottom=0.08)

    ax0 = fig.add_subplot(gs[0])
    ax0.add_patch(Rectangle((-L / 2, -0.3), L, 0.3, facecolor=C_BASE,
                            edgecolor=C_LINEA, linewidth=1.2))
    for col, combo in zip(columnas, fila_gob):
        ax0.add_patch(Rectangle((col.pos_x - col.bx / 2, 0), col.bx, 0.35,
                                facecolor=C_COL, edgecolor=C_LINEA, linewidth=1.0))
        N_ton = _n_tonf(combo.N)
        color = ACENTO_N if combo.N >= 0 else NARANJA_N
        _flecha(ax0, col.pos_x, 1.05, 0, -0.6, color, lw=2.0)
        ax0.text(col.pos_x, 1.1, f"N={N_ton:.1f} T", color=color, fontsize=6.6,
                ha="center", va="bottom")
    ax0.set_xlim(-L / 2 * 1.08, L / 2 * 1.08)
    ax0.set_ylim(-0.4, 1.5)
    ax0.set_title(f"Reacciones de columna — combinación pésima en compresión "
                 f"última: {nombre_gob}", fontsize=8.5, color=TEXTO)
    ax0.axis("off")

    axV = fig.add_subplot(gs[1])
    axV.fill_between(xs_ton, V_ton, 0, color=ACENTO_N, alpha=0.25, linewidth=0)
    axV.plot(xs_ton, V_ton, color=ACENTO_N, linewidth=1.3)
    axV.axhline(0, color=MUTED, linewidth=0.6)
    axV.set_xlim(-L / 2 * 1.08, L / 2 * 1.08)
    axV.set_ylabel("V(x) [Ton]", fontsize=7.5, color=TEXTO)
    axV.tick_params(labelsize=6.5)
    axV.set_title("Corte longitudinal", fontsize=8, color=TEXTO)

    axM = fig.add_subplot(gs[2])
    axM.fill_between(xs_ton, M_tonm, 0, color=NARANJA_N, alpha=0.25, linewidth=0)
    axM.plot(xs_ton, M_tonm, color=NARANJA_N, linewidth=1.3)
    axM.axhline(0, color=MUTED, linewidth=0.6)
    axM.set_xlim(-L / 2 * 1.08, L / 2 * 1.08)
    axM.set_xlabel("x [m]", fontsize=7.5, color=TEXTO)
    axM.set_ylabel("M(x) [Ton·m]", fontsize=7.5, color=TEXTO)
    axM.tick_params(labelsize=6.5)
    axM.set_title("Momento longitudinal (+ tracciona la cara inferior)",
                 fontsize=8, color=TEXTO)

    fig.suptitle("Acción de viga longitudinal (reacción neta del suelo entre "
                "columnas)", fontsize=8, color=MUTED, style="italic", y=0.975)
    return fig


def fig_3d_combinada(rc) -> Figure:
    """Vista 3D isométrica de la base combinada, N columnas/troncos y malla
    de armadura (dibujo compartido con la UI, ver `dibujo3d.py`)."""
    from ..calculo.combinada import limites_tributarios as _limites_trib

    base, columnas, _db, arm = _datos_combinada(rc)
    troncos = rc.entrada.get("troncos") or [None] * len(columnas)

    fig = Figure(figsize=(6.4, 4.8), dpi=150)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor("white")
    ax.grid(False)
    ax.set_axis_off()

    dibujar_base_combinada_3d(
        ax, base.L, base.B, base.h, base.Df, columnas,
        limites_tributarios=_limites_trib(base, columnas),
        troncos=troncos, arm=arm, recub=base.recubrimiento, cotas=True,
    )
    ax.view_init(elev=30, azim=-60)
    ax.set_title("Vista 3D — base combinada", fontsize=9, color=TEXTO, pad=0)
    fig.tight_layout()
    return fig
