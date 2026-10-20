#!/usr/bin/env python3
"""Esquema geométrico (2D y 3D) de la nave, para uso exclusivo de
la interfaz de ``ui/`` como referencia visual mientras se cargan los
datos.

**No es un "director geométrico"** de los que prevé el roadmap del
proyecto (ESTADO_PROYECTO.md, sección 9, ítem 9): no deriva zonas de
presión ni se usa para ningún cálculo, es puramente ilustrativo. Dibuja
una nave a dos aguas simétrica (planta rectangular, cumbrera centrada)
a partir de los 4 datos geométricos que ya pide el formulario:
dimensión paralela a la cumbrera, dimensión normal a la cumbrera,
altura y ángulo de cubierta theta.

``h`` es la altura media de cubierta del Art. 1.3, la misma que usa el
núcleo de cálculo (Fig. 2.4-1, Simbología: para theta <= 10° se toma la
altura de alero). Para dibujar la nave a dos aguas se derivan de ella
el alero y la cumbrera:

- theta <= 10°: alero = h, cumbrera = h + (normal_cumbrera / 2)·tan(theta).
- theta > 10°: h es el promedio de alero y cumbrera, así que
  alero = h - (normal_cumbrera / 4)·tan(theta) y
  cumbrera = h + (normal_cumbrera / 4)·tan(theta).

Si con esos datos el alero queda a cota <= 0, la geometría no es
dibujable (h demasiado chica para esa pendiente y ese ancho).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import matplotlib
import matplotlib.patches as mpatches
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from viento102.edificio_sprfv.ensamblado import ZonaPresion
from viento102.edificio_sprfv.tipos import DireccionViento

_COLOR_PARED = "#c9d6e3"
_COLOR_TECHO = "#e3b98c"
_COLOR_BORDE = "#33475b"
_COLOR_CUMBRERA = "#c0392b"


@dataclass
class GeometriaValida:
    cumbrera: float
    normal_cumbrera: float
    altura: float
    theta: float
    altura_cumbrera: float
    altura_alero: float


def geometria_valida(cumbrera: float, normal_cumbrera: float, altura: float, theta: float) -> GeometriaValida | None:
    """Valida los 4 datos geométricos y calcula las alturas de alero y
    cumbrera a partir de la altura media ``altura`` (ver docstring del
    módulo).

    Devuelve ``None`` (en vez de levantar excepción) si algún dato no
    tiene sentido para dibujar -- pensado para llamarse en cada
    tecleo del formulario, mientras el usuario todavía está
    escribiendo un número incompleto.
    """
    if cumbrera <= 0 or normal_cumbrera <= 0 or altura <= 0:
        return None
    if not (0 <= theta < 90):
        return None
    tangente = math.tan(math.radians(theta))
    if theta <= 10:
        altura_alero = altura
        altura_cumbrera = altura + (normal_cumbrera / 2.0) * tangente
    else:
        altura_alero = altura - (normal_cumbrera / 4.0) * tangente
        altura_cumbrera = altura + (normal_cumbrera / 4.0) * tangente
    if altura_alero <= 0:
        return None
    return GeometriaValida(cumbrera, normal_cumbrera, altura, theta, altura_cumbrera, altura_alero)


_VISTA_3D_DEFECTO = (22.0, -60.0)  # (elev, azim)


def _vista_3d_previa(fig: Figure) -> tuple[float, float]:
    """Recupera el ángulo de cámara (elev, azim) del eje 3D que ya
    tenía ``fig``, si tenía uno -- para que rotar el modelo con el
    mouse no se pierda cada vez que se redibuja la figura (p. ej. al
    tipear en el formulario). Si no había eje 3D todavía, devuelve el
    ángulo por defecto."""

    for eje in fig.axes:
        if hasattr(eje, "zaxis"):
            return (eje.elev, eje.azim)
    return _VISTA_3D_DEFECTO


def dibujar(fig: Figure, geo: GeometriaValida | None) -> None:
    """Redibuja ``fig`` (in-place) con la planta, la vista de gablete
    y la vista 3D de la nave. Si ``geo`` es ``None``, deja la figura
    en blanco con un aviso en vez de dibujar geometría inválida."""

    vista_3d = _vista_3d_previa(fig)
    fig.clear()

    if geo is None:
        eje = fig.add_subplot(111)
        eje.axis("off")
        eje.text(
            0.5,
            0.5,
            "Completá cumbrera, normal a cumbrera, altura y theta con valores\npositivos (y una altura media "
            "compatible con la pendiente) para ver el esquema.",
            ha="center",
            va="center",
            fontsize=10,
            color="#666666",
        )
        return

    # El 3D es lo que se explora con el mouse: se le da más ancho que a las vistas planas.
    grilla = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.8])
    eje_planta = fig.add_subplot(grilla[0, 0])
    eje_gablete = fig.add_subplot(grilla[0, 1])
    eje_3d = fig.add_subplot(grilla[0, 2], projection="3d")

    _dibujar_planta(eje_planta, geo)
    _dibujar_gablete(eje_gablete, geo)
    _dibujar_3d(eje_3d, geo, vista_3d)

    fig.tight_layout()


def _dibujar_planta(eje, geo: GeometriaValida) -> None:
    L, W = geo.cumbrera, geo.normal_cumbrera
    eje.set_title("Planta", fontsize=9)
    eje.add_patch(
        __import__("matplotlib.patches", fromlist=["Rectangle"]).Rectangle(
            (0, 0), L, W, fill=True, facecolor=_COLOR_PARED, edgecolor=_COLOR_BORDE, linewidth=1.2
        )
    )
    eje.plot([0, L], [W / 2, W / 2], linestyle="--", color=_COLOR_CUMBRERA, linewidth=1.2, label="Cumbrera")
    eje.annotate(
        "", xy=(L * 1.02, 0), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="#555555")
    )
    eje.text(L * 1.03, 0, "cumbrera", fontsize=7, color="#555555", va="center")
    eje.annotate(
        "", xy=(0, W * 1.05), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="#555555")
    )
    eje.text(0, W * 1.08, "normal a cumbrera", fontsize=7, color="#555555", ha="left")
    eje.set_xlim(-L * 0.08, L * 1.2)
    eje.set_ylim(-W * 0.15, W * 1.25)
    eje.set_aspect("equal")
    eje.set_xticks([])
    eje.set_yticks([])
    for spine in eje.spines.values():
        spine.set_visible(False)


def _dibujar_gablete(eje, geo: GeometriaValida) -> None:
    W, h, hc = geo.normal_cumbrera, geo.altura_alero, geo.altura_cumbrera
    eje.set_title("Vista de gablete (frente)", fontsize=9)
    x = [0, W, W, W / 2, 0, 0]
    y = [0, 0, h, hc, h, 0]
    eje.fill(x, y, facecolor=_COLOR_PARED, edgecolor=_COLOR_BORDE, linewidth=1.2, zorder=2)
    eje.fill([0, W / 2, W], [h, hc, h], facecolor=_COLOR_TECHO, edgecolor=_COLOR_BORDE, linewidth=1.2, zorder=3)
    eje.plot([W / 2, W / 2], [0, hc], linestyle=":", color=_COLOR_CUMBRERA, linewidth=1)
    eje.text(W / 2, hc * 1.03, f"hc≈{hc:.2f} m", fontsize=7, color=_COLOR_CUMBRERA, ha="center")
    eje.text(-W * 0.06, h, f"alero={h:.2f} m", fontsize=7, color="#555555", ha="right", va="center")
    if geo.altura != h:
        eje.plot([0, W], [geo.altura, geo.altura], linestyle="--", color="#555555", linewidth=0.8)
        eje.text(W * 1.02, geo.altura, f"h={geo.altura:.2f} m", fontsize=7, color="#555555", ha="left", va="center")
    eje.set_xlim(-W * 0.25, W * 1.15)
    eje.set_ylim(-hc * 0.1, hc * 1.25)
    eje.set_aspect("equal")
    eje.set_xticks([])
    eje.set_yticks([])
    for spine in eje.spines.values():
        spine.set_visible(False)


def _dibujar_3d(eje, geo: GeometriaValida, vista_3d: tuple[float, float] = _VISTA_3D_DEFECTO) -> None:
    L, W, h, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_alero, geo.altura_cumbrera
    eje.set_title("Vista 3D", fontsize=9)

    # Vértices: base (z=0), aleros (z=h) y cumbrera (z=hc, en x=0 y x=L).
    b00, b10, b11, b01 = (0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)
    e00, e10, e11, e01 = (0, 0, h), (L, 0, h), (L, W, h), (0, W, h)
    c0, c1 = (0, W / 2, hc), (L, W / 2, hc)

    pared_frente = [b00, b01, e01, c0, e00]  # gablete x=0
    pared_fondo = [b10, b11, e11, c1, e10]  # gablete x=L
    pared_izq = [b00, b10, e10, e00]  # y=0
    pared_der = [b01, b11, e11, e01]  # y=W
    techo_izq = [e00, e10, c1, c0]  # y de 0 a W/2
    techo_der = [e01, e11, c1, c0]  # y de W/2 a W

    paredes = Poly3DCollection(
        [pared_frente, pared_fondo, pared_izq, pared_der],
        facecolor=_COLOR_PARED,
        edgecolor=_COLOR_BORDE,
        linewidths=0.8,
        alpha=0.85,
    )
    techos = Poly3DCollection(
        [techo_izq, techo_der],
        facecolor=_COLOR_TECHO,
        edgecolor=_COLOR_BORDE,
        linewidths=0.8,
        alpha=0.95,
    )
    eje.add_collection3d(paredes)
    eje.add_collection3d(techos)
    eje.plot([0, L], [W / 2, W / 2], [hc, hc], color=_COLOR_CUMBRERA, linewidth=1.5)

    eje.set_xlim(0, max(L, 1e-6))
    eje.set_ylim(0, max(W, 1e-6))
    eje.set_zlim(0, max(hc, 1e-6))
    try:
        eje.set_box_aspect((L, W, max(hc, 1e-6)))
    except AttributeError:
        pass  # versiones viejas de matplotlib sin set_box_aspect
    eje.view_init(elev=vista_3d[0], azim=vista_3d[1])
    eje.set_xlabel("cumbrera", fontsize=7)
    eje.set_ylabel("normal", fontsize=7)
    eje.set_zlabel("altura", fontsize=7)
    eje.tick_params(labelsize=6)


# ---------------------------------------------------------------------------
# Esquema de presiones (planta con zonas de Cp, al estilo de los diagramas
# de zonificación de viento que se usan en la práctica -- p. ej. ZondaPro).
# ---------------------------------------------------------------------------

_CMAP_PRESION = matplotlib.colormaps["RdBu_r"]
"""Rojo = presión (empuja hacia la superficie), azul = succión (tira de
la superficie) -- convención habitual en diagramas de este tipo."""

_ETIQUETAS_BANDA = ["0 a h/2", "h/2 a h", "h a 2h", "> 2h"]
"""Mismas 4 franjas que ``ensamblado._distancias_borde_por_defecto``:
un punto representativo de cada tramo de la tabla de baja pendiente
(Fig. 2.4-1). Los quiebres reales de zona (que dependen de ``a``, no
derivado geométricamente por este proyecto -- ver ESTADO_PROYECTO.md
sección 8) se aproximan acá en h/2, h y 2h solo para poder dibujar
algo; es una simplificación del mismo tipo que la altura de cumbrera
de ``geometria_valida``, no un valor normativo exacto de ancho de
zona."""


def _buscar_zona(zonas: list[ZonaPresion], sufijo_gcpi: str, *tokens: str) -> ZonaPresion | None:
    """Encuentra la ``ZonaPresion`` cuyo nombre termina en
    ``sufijo_gcpi`` (p. ej. ``"(GCpi+)"``) y contiene todos los
    ``tokens`` dados (p. ej. ``"Pared a barlovento"``). ``None`` si no
    hay ninguna que matchee -- pasa, por ejemplo, cuando el edificio es
    muy chico y una franja de baja pendiente queda vacía."""

    for z in zonas:
        if z.nombre.endswith(sufijo_gcpi) and all(t in z.nombre for t in tokens):
            return z
    return None


def _color_presion(p_neta: float, p_max_abs: float):
    if p_max_abs <= 0:
        return _CMAP_PRESION(0.5)
    norm = 0.5 + 0.5 * max(-1.0, min(1.0, p_neta / p_max_abs))
    return _CMAP_PRESION(norm)


def _etiqueta_zona(eje, x0, y0, ancho, alto, nombre_corto: str, z: ZonaPresion) -> None:
    eje.text(
        x0 + ancho / 2,
        y0 + alto / 2,
        f"{nombre_corto}\nCp={z.cp:.2f}\np={z.p_neta / 1000.0:+.3f} kN/m²",
        ha="center",
        va="center",
        fontsize=7,
        color="#1a1a1a",
    )


@dataclass
class _DatosPresion:
    pared_bl: ZonaPresion | None
    pared_sot: ZonaPresion | None
    pared_lat: ZonaPresion | None
    zonas_techo: list[tuple[str, ZonaPresion]]
    angulo_mode: bool
    eje_viento_y: bool
    p_max_abs: float


def _recolectar_datos_presion(
    geo: GeometriaValida,
    zonas: list[ZonaPresion],
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> _DatosPresion:
    sufijo_gcpi = "(GCpi+)" if caso_gcpi_positivo else "(GCpi-)"
    marca_caso = "succión" if caso_techo_succion else "presión"

    def buscar(*tokens: str) -> ZonaPresion | None:
        return _buscar_zona(zonas, sufijo_gcpi, *tokens)

    pared_bl = buscar("Pared a barlovento")
    pared_sot = buscar("Pared a sotavento")
    pared_lat = buscar("Paredes laterales")

    angulo_mode = direccion == DireccionViento.NORMAL_A_CUMBRERA and geo.theta >= 10
    zonas_techo: list[tuple[str, ZonaPresion]] = []
    if angulo_mode:
        z = buscar("Cubierta a barlovento", marca_caso)
        if z is not None:
            zonas_techo.append(("Techo\nbarlovento", z))
        z = buscar("Cubierta a sotavento")
        if z is not None:
            zonas_techo.append(("Techo\nsotavento", z))
    else:
        for etiqueta in _ETIQUETAS_BANDA:
            z = buscar(f"zona {etiqueta}", marca_caso)
            if z is not None:
                zonas_techo.append((etiqueta, z))

    todas = [z for z in [pared_bl, pared_sot, pared_lat] + [zt[1] for zt in zonas_techo] if z is not None]
    p_max_abs = max((abs(z.p_neta) for z in todas), default=1.0) or 1.0

    return _DatosPresion(
        pared_bl=pared_bl,
        pared_sot=pared_sot,
        pared_lat=pared_lat,
        zonas_techo=zonas_techo,
        angulo_mode=angulo_mode,
        eje_viento_y=direccion == DireccionViento.NORMAL_A_CUMBRERA,
        p_max_abs=p_max_abs,
    )


def dibujar_esquema_presiones(
    fig: Figure,
    geo: GeometriaValida | None,
    zonas: list[ZonaPresion] | None,
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> None:
    """Dibuja, en planta y en 3D lado a lado, las zonas de presión del
    SPRFV (paredes + cubierta) para la dirección de viento y el caso
    de carga elegidos.

    Puramente para referencia visual -- no es un cálculo nuevo, solo
    grafica los ``ZonaPresion`` que ya devolvió
    ``ensamblar_edificio`` (ver ``ejecutar_edificio_sprfv.
    calcular_resultados``), eligiendo con ``sufijo_gcpi``/
    ``marca_caso`` cuál de los 2 (paredes/GCpi) o 4 (cubierta,
    GCpi x succión/presión) casos de signo mostrar.
    """

    vista_3d = _vista_3d_previa(fig)
    fig.clear()

    if geo is None or not zonas:
        eje = fig.add_subplot(111)
        eje.axis("off")
        eje.text(
            0.5,
            0.5,
            "Completá los datos y calculá para ver el esquema de presiones.",
            ha="center",
            va="center",
            fontsize=10,
            color="#666666",
        )
        return

    datos = _recolectar_datos_presion(geo, zonas, direccion, caso_gcpi_positivo, caso_techo_succion)

    fig.suptitle(
        f"Esquema de presiones -- {'Normal' if direccion == DireccionViento.NORMAL_A_CUMBRERA else 'Paralela'} "
        f"a la cumbrera, GCpi{'+' if caso_gcpi_positivo else '-'}, cubierta en "
        f"{'succión' if caso_techo_succion else 'presión'}",
        fontsize=9,
    )

    grilla = fig.add_gridspec(1, 2, width_ratios=[1, 1.4])
    eje_planta = fig.add_subplot(grilla[0, 0])
    eje_3d = fig.add_subplot(grilla[0, 1], projection="3d")
    _dibujar_presiones_planta(eje_planta, geo, datos)
    _dibujar_presiones_3d(eje_3d, geo, datos, vista_3d)
    fig.tight_layout(rect=(0, 0, 1, 0.94))


def _dibujar_presiones_planta(eje, geo: GeometriaValida, datos: _DatosPresion) -> None:
    L, W, h = geo.cumbrera, geo.normal_cumbrera, geo.altura
    eje.set_title("Planta", fontsize=9)

    eje_viento_y = datos.eje_viento_y
    recorrido = W if eje_viento_y else L
    espesor_pared = max(0.06 * max(L, W), 0.4)

    # Zonas de cubierta (dentro del rectángulo de planta).
    if datos.angulo_mode:
        for i, (nombre_corto, z) in enumerate(datos.zonas_techo):
            if eje_viento_y:
                x0, ancho = 0, L
                y0, alto = (0, W / 2) if i == 0 else (W / 2, W / 2)
            else:
                y0, alto = 0, W
                x0, ancho = (0, L / 2) if i == 0 else (L / 2, L / 2)
            eje.add_patch(
                mpatches.Rectangle(
                    (x0, y0), ancho, alto, facecolor=_color_presion(z.p_neta, datos.p_max_abs), edgecolor=_COLOR_BORDE
                )
            )
            _etiqueta_zona(eje, x0, y0, ancho, alto, nombre_corto, z)
    else:
        cortes = [0.0, h / 2, h, 2 * h, recorrido]
        cortes = sorted({min(max(c, 0.0), recorrido) for c in cortes})
        tramos = [(a, b) for a, b in zip(cortes[:-1], cortes[1:]) if b - a > 1e-9]
        for (a, b), (nombre_corto, z) in zip(tramos, datos.zonas_techo):
            if eje_viento_y:
                x0, ancho, y0, alto = 0, L, a, b - a
            else:
                y0, alto, x0, ancho = 0, W, a, b - a
            eje.add_patch(
                mpatches.Rectangle(
                    (x0, y0), ancho, alto, facecolor=_color_presion(z.p_neta, datos.p_max_abs), edgecolor=_COLOR_BORDE
                )
            )
            _etiqueta_zona(eje, x0, y0, ancho, alto, f"Techo\nzona {nombre_corto}", z)

    eje.add_patch(mpatches.Rectangle((0, 0), L, W, fill=False, edgecolor=_COLOR_BORDE, linewidth=1.5))

    # Paredes, como franjas pegadas por fuera del rectángulo de planta.
    def _pared(x0, y0, ancho, alto, nombre_corto, z):
        if z is None:
            return
        eje.add_patch(
            mpatches.Rectangle(
                (x0, y0), ancho, alto, facecolor=_color_presion(z.p_neta, datos.p_max_abs), edgecolor=_COLOR_BORDE
            )
        )
        _etiqueta_zona(eje, x0, y0, ancho, alto, nombre_corto, z)

    if eje_viento_y:
        _pared(0, -espesor_pared, L, espesor_pared, "Barlovento", datos.pared_bl)
        _pared(0, W, L, espesor_pared, "Sotavento", datos.pared_sot)
        _pared(-espesor_pared, 0, espesor_pared, W, "Lateral", datos.pared_lat)
        _pared(L, 0, espesor_pared, W, "Lateral", datos.pared_lat)
        eje.annotate(
            "viento",
            xy=(L / 2, -espesor_pared * 1.6),
            xytext=(L / 2, -espesor_pared * 3.2),
            ha="center",
            fontsize=8,
            color="#555555",
            arrowprops=dict(arrowstyle="->", color="#555555"),
        )
    else:
        _pared(-espesor_pared, 0, espesor_pared, W, "Barlovento", datos.pared_bl)
        _pared(L, 0, espesor_pared, W, "Sotavento", datos.pared_sot)
        _pared(0, -espesor_pared, L, espesor_pared, "Lateral", datos.pared_lat)
        _pared(0, W, L, espesor_pared, "Lateral", datos.pared_lat)
        eje.annotate(
            "viento",
            xy=(-espesor_pared * 1.6, W / 2),
            xytext=(-espesor_pared * 3.2, W / 2),
            va="center",
            fontsize=8,
            color="#555555",
            arrowprops=dict(arrowstyle="->", color="#555555"),
        )

    margen = espesor_pared * 4
    eje.set_xlim(-margen, L + margen)
    eje.set_ylim(-margen, W + margen)
    eje.set_aspect("equal")
    eje.set_xticks([])
    eje.set_yticks([])
    for spine in eje.spines.values():
        spine.set_visible(False)
    eje.text(
        0.0,
        -0.06,
        "Rojo = presión (hacia la superficie)   Azul = succión (alejándose de la superficie)",
        transform=eje.transAxes,
        fontsize=7,
        color="#555555",
    )


def _dividir_en_cumbrera(a: float, b: float, mitad: float) -> list[tuple[float, float]]:
    """Si el tramo [a,b] cruza el quiebre de pendiente en ``mitad``
    (la cumbrera), lo parte en 2 -- una franja de baja pendiente puede
    caer a ambos lados de la cumbrera, y cada lado es un plano
    distinto en 3D (no se puede dibujar como un único polígono
    plano)."""

    if a < mitad < b:
        return [(a, mitad), (mitad, b)]
    return [(a, b)]


def _centroide(poligono: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    n = len(poligono)
    return (sum(p[0] for p in poligono) / n, sum(p[1] for p in poligono) / n, sum(p[2] for p in poligono) / n)


def _etiqueta_3d(eje, poligono: list[tuple[float, float, float]], nombre_corto: str, z: ZonaPresion) -> None:
    """Magnitud (Cp y p) centrada sobre la cara 3D -- mismo contenido
    que ``_etiqueta_zona`` en la vista en planta, para que el esquema
    3D sea igual de legible en cuanto a valores, no solo de color."""

    x, y, zc = _centroide(poligono)
    eje.text(
        x,
        y,
        zc,
        f"{nombre_corto}\nCp={z.cp:.2f}\np={z.p_neta / 1000.0:+.2f} kN/m²",
        ha="center",
        va="center",
        fontsize=6,
        color="#111111",
    )


def _dibujar_techo_bandas_3d(
    eje, L: float, W: float, h: float, he: float, hc: float, eje_viento_y: bool, datos
) -> None:
    """Cubierta en modo "franjas por distancia al borde" (theta<10° o
    viento paralelo a cumbrera): subdivide cada faldón en las mismas
    franjas que la vista en planta, siguiendo la pendiente real en 3D
    (cada franja pasa a ser un cuadrilátero plano, partido en la
    cumbrera si la cruza). ``h`` (altura media) define los cortes de
    las franjas; ``he`` es la cota del alero."""

    def z_faldon_izq(y: float) -> float:
        return he + (y / (W / 2)) * (hc - he) if W > 0 else he

    def z_faldon_der(y: float) -> float:
        return hc - ((y - W / 2) / (W / 2)) * (hc - he) if W > 0 else he

    recorrido = W if eje_viento_y else L
    cortes = sorted({min(max(c, 0.0), recorrido) for c in [0.0, h / 2, h, 2 * h, recorrido]})
    tramos = [(a, b) for a, b in zip(cortes[:-1], cortes[1:]) if b - a > 1e-9]

    poligonos: list[list[tuple[float, float, float]]] = []
    colores: list = []
    etiquetas: list[tuple[str, ZonaPresion]] = []
    for (a, b), (nombre_corto, z) in zip(tramos, datos.zonas_techo):
        color = _color_presion(z.p_neta, datos.p_max_abs)
        if eje_viento_y:
            # La franja corre en y (transversal a la cumbrera): puede caer
            # en el faldón izquierdo, el derecho, o cruzar la cumbrera.
            for y_a, y_b in _dividir_en_cumbrera(a, b, W / 2):
                if y_b <= W / 2 + 1e-9:
                    za, zb = z_faldon_izq(y_a), z_faldon_izq(y_b)
                else:
                    za, zb = z_faldon_der(y_a), z_faldon_der(y_b)
                poligonos.append([(0, y_a, za), (L, y_a, za), (L, y_b, zb), (0, y_b, zb)])
                colores.append(color)
                etiquetas.append((nombre_corto, z))
        else:
            # La franja corre en x (paralela a la cumbrera): la misma
            # franja aparece en los 2 faldones (Fig. 2.4-1 no distingue
            # faldón para esta tabla, solo distancia al borde de barlovento).
            poligonos.append([(a, 0, he), (b, 0, he), (b, W / 2, hc), (a, W / 2, hc)])
            colores.append(color)
            etiquetas.append((nombre_corto, z))
            poligonos.append([(a, W, he), (b, W, he), (b, W / 2, hc), (a, W / 2, hc)])
            colores.append(color)
            etiquetas.append((nombre_corto, z))

    if poligonos:
        eje.add_collection3d(
            Poly3DCollection(poligonos, facecolor=colores, edgecolor=_COLOR_BORDE, linewidths=0.6, alpha=0.95)
        )
        for poligono, (nombre_corto, z) in zip(poligonos, etiquetas):
            _etiqueta_3d(eje, poligono, nombre_corto, z)


def _dibujar_presiones_3d(
    eje, geo: GeometriaValida, datos: _DatosPresion, vista_3d: tuple[float, float] = _VISTA_3D_DEFECTO
) -> None:
    L, W, h, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura, geo.altura_cumbrera
    he = geo.altura_alero
    eje.set_title("Vista 3D", fontsize=9)
    eje_viento_y = datos.eje_viento_y

    b00, b10, b11, b01 = (0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)
    e00, e10, e11, e01 = (0, 0, he), (L, 0, he), (L, W, he), (0, W, he)
    c0, c1 = (0, W / 2, hc), (L, W / 2, hc)

    pared_gablete_x0 = [b00, b01, e01, c0, e00]
    pared_gablete_xL = [b10, b11, e11, c1, e10]
    pared_larga_y0 = [b00, b10, e10, e00]
    pared_larga_yW = [b01, b11, e11, e01]

    # Qué cara física corresponde a cada zona depende de la dirección
    # de viento (ver ``geometria_para_direccion`` en tipos.py): con
    # viento normal a cumbrera, barlovento/sotavento son las paredes
    # LARGAS; con viento paralelo, son los gabletes.
    if eje_viento_y:
        caras_paredes = [
            (pared_larga_y0, "Barlovento", datos.pared_bl),
            (pared_larga_yW, "Sotavento", datos.pared_sot),
            (pared_gablete_x0, "Lateral", datos.pared_lat),
            (pared_gablete_xL, "Lateral", datos.pared_lat),
        ]
    else:
        caras_paredes = [
            (pared_gablete_x0, "Barlovento", datos.pared_bl),
            (pared_gablete_xL, "Sotavento", datos.pared_sot),
            (pared_larga_y0, "Lateral", datos.pared_lat),
            (pared_larga_yW, "Lateral", datos.pared_lat),
        ]

    for poligono, nombre_corto, z in caras_paredes:
        color = _color_presion(z.p_neta, datos.p_max_abs) if z is not None else _COLOR_PARED
        eje.add_collection3d(
            Poly3DCollection([poligono], facecolor=color, edgecolor=_COLOR_BORDE, linewidths=0.8, alpha=0.9)
        )
        if z is not None:
            _etiqueta_3d(eje, poligono, nombre_corto, z)

    if datos.angulo_mode:
        techo_izq = [e00, e10, c1, c0]
        techo_der = [e01, e11, c1, c0]
        etq_bl, z_bl = datos.zonas_techo[0] if len(datos.zonas_techo) > 0 else ("Techo\nbarlovento", None)
        etq_sot, z_sot = datos.zonas_techo[1] if len(datos.zonas_techo) > 1 else ("Techo\nsotavento", None)
        for poligono, nombre_corto, z in [(techo_izq, etq_bl, z_bl), (techo_der, etq_sot, z_sot)]:
            color = _color_presion(z.p_neta, datos.p_max_abs) if z is not None else _COLOR_TECHO
            eje.add_collection3d(
                Poly3DCollection([poligono], facecolor=color, edgecolor=_COLOR_BORDE, linewidths=0.8, alpha=0.95)
            )
            if z is not None:
                _etiqueta_3d(eje, poligono, nombre_corto, z)
    else:
        _dibujar_techo_bandas_3d(eje, L, W, h, he, hc, eje_viento_y, datos)

    eje.plot([0, L], [W / 2, W / 2], [hc, hc], color=_COLOR_CUMBRERA, linewidth=1.2)

    eje.set_xlim(0, max(L, 1e-6))
    eje.set_ylim(0, max(W, 1e-6))
    eje.set_zlim(0, max(hc, 1e-6))
    try:
        eje.set_box_aspect((L, W, max(hc, 1e-6)))
    except AttributeError:
        pass  # versiones viejas de matplotlib sin set_box_aspect
    eje.view_init(elev=vista_3d[0], azim=vista_3d[1])
    eje.set_xlabel("cumbrera", fontsize=7)
    eje.set_ylabel("normal", fontsize=7)
    eje.set_zlabel("altura", fontsize=7)
    eje.tick_params(labelsize=6)
