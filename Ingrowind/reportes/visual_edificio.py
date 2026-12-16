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

import matplotlib.patches as mpatches
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from viento102.edificio_sprfv.ensamblado import ZonaPresion
from viento102.edificio_sprfv.tipos import DireccionViento

from . import unidades as un
from viento102.orientacion import eje_viento, vector_norte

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


def dibujar_planta_gablete(fig: Figure, geo: GeometriaValida | None) -> None:
    """Redibuja ``fig`` con la planta y la vista de gablete de la nave, lado a lado (las mismas vistas planas que
    la hoja «Geometría de la nave» del PDF). Sin ``geo`` válida deja un aviso."""

    fig.clear()
    if geo is None:
        eje = fig.add_subplot(111)
        eje.axis("off")
        eje.text(0.5, 0.5, "Completá cumbrera, normal a cumbrera, altura y theta con valores\npositivos (y una "
                 "altura media compatible con la pendiente) para ver el esquema.",
                 ha="center", va="center", fontsize=10, color="#666666")
        return
    grilla = fig.add_gridspec(1, 2)
    _dibujar_planta(fig.add_subplot(grilla[0, 0]), geo)
    _dibujar_gablete(fig.add_subplot(grilla[0, 1]), geo)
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
    # Misma paleta fría/cálida (neutra en 0) que la vista 3D, para que planta, 3D y PDF se lean igual.
    return color_presion_3d(p_neta, p_max_abs)


def _texto_zona(nombre_corto: str, z: ZonaPresion) -> str:
    return f"{nombre_corto}\nCp={z.cp:.2f}\np={un.fmt(z.p_neta, 3)} {un.actual()}"


def _etiqueta_zona(eje, x0, y0, ancho, alto, nombre_corto: str, z: ZonaPresion) -> None:
    """Rótulo centrado dentro de la zona. Si la zona es angosta (menos del 45 % de su alto) el texto se gira 90°
    y va en un solo renglón, para que no invada a las vecinas; lo mismo con las franjas muy bajas, en horizontal."""
    angosta = ancho < 0.45 * alto
    baja = alto < 0.22 * ancho            # franja ancha y de poco alto: una sola línea horizontal
    texto = _texto_zona(nombre_corto, z)
    eje.text(
        x0 + ancho / 2,
        y0 + alto / 2,
        texto.replace("\n", " · ") if (angosta or baja) else texto,
        ha="center",
        va="center",
        rotation=90 if angosta else 0,
        fontsize=7.4 if (angosta or baja) else 8.5,
        color="#1a1a1a",
        linespacing=1.15,
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.85),
    )


# Lado de la planta por el que se coloca el rótulo de una pared: (corrimiento en puntos, alineaciones).
_LADOS_PARED = {
    "abajo": ((0, -4), "center", "top"),
    "arriba": ((0, 4), "center", "bottom"),
    "izquierda": ((-4, 0), "right", "center"),
    "derecha": ((4, 0), "left", "center"),
}


def _etiqueta_pared(eje, xy: tuple[float, float], lado: str, nombre_corto: str, z: ZonaPresion) -> None:
    """Rótulo de una pared FUERA de su franja (la franja es demasiado fina para contener el texto), pegado al borde
    exterior y sin tapar la cubierta ni a los demás rótulos."""
    corrimiento, ha, va = _LADOS_PARED[lado]
    eje.annotate(_texto_zona(nombre_corto, z), xy=xy, xytext=corrimiento, textcoords="offset points", ha=ha, va=va,
                 fontsize=8.5, color="#1a1a1a", linespacing=1.15, annotation_clip=False)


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
    con_3d: bool = True,
    rect: tuple[float, float, float, float] | None = None,
    solo_3d: bool = False,
    rumbo_cumbrera: float | None = None,
) -> None:
    """``rumbo_cumbrera`` (° desde el Norte hacia el Este, opcional) agrega a la planta la flecha del Norte y rotula
    el eje cardinal del viento.

    ``solo_3d=True`` dibuja únicamente la vista 3D, a todo el ancho.

    ``rect`` (izquierda, abajo, derecha, arriba, en fracción de figura) encierra el dibujo en esa área y omite
    el título (lo pone la página del PDF con su membrete; ver ``titulo_esquema_presiones``).

    Dibuja, en planta y en 3D lado a lado (``con_3d=False``: solo la planta, a todo el ancho), las zonas de presión del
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

    if rect is None:
        fig.suptitle(titulo_esquema_presiones(direccion, caso_gcpi_positivo, caso_techo_succion), fontsize=9)
        rect = (0, 0, 1, 0.94)

    if solo_3d:
        _dibujar_presiones_3d(fig.add_subplot(111, projection="3d"), geo, datos, vista_3d)
        fig.tight_layout(rect=rect)
        return
    if not con_3d:
        _dibujar_presiones_planta(fig.add_subplot(111), geo, datos, rumbo_cumbrera)
        fig.tight_layout(rect=rect)
        return
    grilla = fig.add_gridspec(1, 2, width_ratios=[1, 1.4])
    eje_planta = fig.add_subplot(grilla[0, 0])
    eje_3d = fig.add_subplot(grilla[0, 1], projection="3d")
    _dibujar_presiones_planta(eje_planta, geo, datos, rumbo_cumbrera)
    _dibujar_presiones_3d(eje_3d, geo, datos, vista_3d)
    fig.tight_layout(rect=rect)


def titulo_esquema_presiones(direccion: DireccionViento, caso_gcpi_positivo: bool, caso_techo_succion: bool) -> str:
    return (f"Esquema de presiones -- {'Normal' if direccion == DireccionViento.NORMAL_A_CUMBRERA else 'Paralela'} "
            f"a la cumbrera, GCpi{'+' if caso_gcpi_positivo else '-'}, cubierta en "
            f"{'succión' if caso_techo_succion else 'presión'}")


def _flecha_norte(eje, geo: GeometriaValida, rumbo_cumbrera: float) -> None:
    """Flecha del Norte en el ángulo superior derecho de la planta (+x a lo largo de la cumbrera)."""
    L, W = geo.cumbrera, geo.normal_cumbrera
    vx, vy = vector_norte(rumbo_cumbrera)
    largo = 0.12 * max(L, W)
    cx, cy = L + 0.16 * max(L, W), W + 0.10 * max(L, W)
    eje.annotate("", xy=(cx + vx * largo, cy + vy * largo), xytext=(cx, cy),
                 arrowprops={"arrowstyle": "-|>", "color": "#0f172a", "lw": 1.6}, annotation_clip=False)
    eje.text(cx + vx * largo * 1.35, cy + vy * largo * 1.35, "N", ha="center", va="center", fontsize=9,
             fontweight="bold", color="#0f172a", clip_on=False)


def _dibujar_presiones_planta(eje, geo: GeometriaValida, datos: _DatosPresion,
                              rumbo_cumbrera: float | None = None) -> None:
    L, W, h = geo.cumbrera, geo.normal_cumbrera, geo.altura
    titulo = "Planta"
    if rumbo_cumbrera is not None:
        titulo += f" — viento {eje_viento(rumbo_cumbrera, datos.eje_viento_y)} (cumbrera {rumbo_cumbrera % 180:g}° desde el N)"
        _flecha_norte(eje, geo, rumbo_cumbrera)
    eje.set_title(titulo, fontsize=9)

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

    # Paredes, como franjas pegadas por fuera del rectángulo de planta; su rótulo va fuera de la franja.
    def _pared(x0, y0, ancho, alto, nombre_corto, z, lado):
        if z is None:
            return
        eje.add_patch(
            mpatches.Rectangle(
                (x0, y0), ancho, alto, facecolor=_color_presion(z.p_neta, datos.p_max_abs), edgecolor=_COLOR_BORDE
            )
        )
        borde = {"abajo": (x0 + ancho / 2, y0), "arriba": (x0 + ancho / 2, y0 + alto),
                 "izquierda": (x0, y0 + alto / 2), "derecha": (x0 + ancho, y0 + alto / 2)}[lado]
        _etiqueta_pared(eje, borde, lado, nombre_corto, z)

    flecha = dict(arrowstyle="->", color="#555555")
    if eje_viento_y:
        _pared(0, -espesor_pared, L, espesor_pared, "Barlovento", datos.pared_bl, "abajo")
        _pared(0, W, L, espesor_pared, "Sotavento", datos.pared_sot, "arriba")
        _pared(-espesor_pared, 0, espesor_pared, W, "Lateral", datos.pared_lat, "izquierda")
        _pared(L, 0, espesor_pared, W, "Lateral", datos.pared_lat, "derecha")
        eje.annotate("viento", xy=(0.1 * L, -espesor_pared * 1.3), xytext=(0, -34), textcoords="offset points",
                     ha="center", va="top", fontsize=8, color="#555555", arrowprops=flecha)
    else:
        _pared(-espesor_pared, 0, espesor_pared, W, "Barlovento", datos.pared_bl, "izquierda")
        _pared(L, 0, espesor_pared, W, "Sotavento", datos.pared_sot, "derecha")
        _pared(0, -espesor_pared, L, espesor_pared, "Lateral", datos.pared_lat, "abajo")
        _pared(0, W, L, espesor_pared, "Lateral", datos.pared_lat, "arriba")
        eje.annotate("viento", xy=(-espesor_pared * 1.3, 0.1 * W), xytext=(-40, 0), textcoords="offset points",
                     ha="right", va="center", fontsize=8, color="#555555", arrowprops=flecha)

    # Aire para los rótulos exteriores (más ancho que alto: los de las paredes laterales van de costado).
    margen_x, margen_y = max(espesor_pared * 4, 0.3 * L), max(espesor_pared * 4, 0.28 * W)
    eje.set_xlim(-margen_x, L + margen_x)
    eje.set_ylim(-margen_y, W + margen_y)
    eje.set_aspect("equal")
    eje.set_xticks([])
    eje.set_yticks([])
    for spine in eje.spines.values():
        spine.set_visible(False)
    eje.text(
        0.0,
        1.0,
        "Cálido = presión (hacia la superficie)   Frío = succión (alejándose de la superficie)",
        transform=eje.transAxes,
        va="top",
        fontsize=8,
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
        f"{nombre_corto}\nCp={z.cp:.2f}\np={un.fmt(z.p_neta, 2)} {un.actual()}",
        ha="center",
        va="center",
        fontsize=6,
        color="#111111",
    )


@dataclass
class _Cara3D:
    """Una cara de la nave con su zona de presión (``None`` = sin dato), lista para dibujar en 3D."""

    poligono: list[tuple[float, float, float]]
    etiqueta: str
    zona: ZonaPresion | None
    es_techo: bool


def _caras_techo_bandas(L: float, W: float, h: float, he: float, hc: float, eje_viento_y: bool, datos) -> list[_Cara3D]:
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

    caras: list[_Cara3D] = []
    for (a, b), (nombre_corto, z) in zip(tramos, datos.zonas_techo):
        if eje_viento_y:
            # La franja corre en y (transversal a la cumbrera): puede caer
            # en el faldón izquierdo, el derecho, o cruzar la cumbrera.
            for y_a, y_b in _dividir_en_cumbrera(a, b, W / 2):
                if y_b <= W / 2 + 1e-9:
                    za, zb = z_faldon_izq(y_a), z_faldon_izq(y_b)
                else:
                    za, zb = z_faldon_der(y_a), z_faldon_der(y_b)
                caras.append(_Cara3D([(0, y_a, za), (L, y_a, za), (L, y_b, zb), (0, y_b, zb)], nombre_corto, z, True))
        else:
            # La franja corre en x (paralela a la cumbrera): la misma
            # franja aparece en los 2 faldones (Fig. 2.4-1 no distingue
            # faldón para esta tabla, solo distancia al borde de barlovento).
            caras.append(_Cara3D([(a, 0, he), (b, 0, he), (b, W / 2, hc), (a, W / 2, hc)], nombre_corto, z, True))
            caras.append(_Cara3D([(a, W, he), (b, W, he), (b, W / 2, hc), (a, W / 2, hc)], nombre_corto, z, True))
    return caras


def _caras_presion_3d(geo: GeometriaValida, datos: _DatosPresion) -> list[_Cara3D]:
    """Paredes y cubierta de la nave, cada una con la ``ZonaPresion`` que le toca según la dirección."""

    L, W, h, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura, geo.altura_cumbrera
    he = geo.altura_alero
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
    if datos.eje_viento_y:
        caras = [
            _Cara3D(pared_larga_y0, "Barlovento", datos.pared_bl, False),
            _Cara3D(pared_larga_yW, "Sotavento", datos.pared_sot, False),
            _Cara3D(pared_gablete_x0, "Lateral", datos.pared_lat, False),
            _Cara3D(pared_gablete_xL, "Lateral", datos.pared_lat, False),
        ]
    else:
        caras = [
            _Cara3D(pared_gablete_x0, "Barlovento", datos.pared_bl, False),
            _Cara3D(pared_gablete_xL, "Sotavento", datos.pared_sot, False),
            _Cara3D(pared_larga_y0, "Lateral", datos.pared_lat, False),
            _Cara3D(pared_larga_yW, "Lateral", datos.pared_lat, False),
        ]

    if datos.angulo_mode:
        etq_bl, z_bl = datos.zonas_techo[0] if len(datos.zonas_techo) > 0 else ("Techo\nbarlovento", None)
        etq_sot, z_sot = datos.zonas_techo[1] if len(datos.zonas_techo) > 1 else ("Techo\nsotavento", None)
        caras.append(_Cara3D([e00, e10, c1, c0], etq_bl, z_bl, True))
        caras.append(_Cara3D([e01, e11, c1, c0], etq_sot, z_sot, True))
    else:
        caras += _caras_techo_bandas(L, W, h, he, hc, datos.eje_viento_y, datos)
    return caras


def _ajustar_ejes_3d(eje, geo: GeometriaValida, vista_3d: tuple[float, float], margen: float = 0.0) -> None:
    L, W, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_cumbrera
    eje.set_xlim(-margen, max(L, 1e-6) + margen)
    eje.set_ylim(-margen, max(W, 1e-6) + margen)
    eje.set_zlim(0, max(hc, 1e-6) + margen)
    try:
        eje.set_box_aspect((L + 2 * margen, W + 2 * margen, max(hc, 1e-6) + margen))
    except AttributeError:
        pass  # versiones viejas de matplotlib sin set_box_aspect
    eje.view_init(elev=vista_3d[0], azim=vista_3d[1])


def _dibujar_presiones_3d(
    eje, geo: GeometriaValida, datos: _DatosPresion, vista_3d: tuple[float, float] = _VISTA_3D_DEFECTO
) -> None:
    L, W, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_cumbrera
    eje.set_title("Vista 3D", fontsize=9)

    for cara in _caras_presion_3d(geo, datos):
        z = cara.zona
        color = _color_presion(z.p_neta, datos.p_max_abs) if z is not None else (_COLOR_TECHO if cara.es_techo else _COLOR_PARED)
        eje.add_collection3d(
            Poly3DCollection([cara.poligono], facecolor=color, edgecolor=_COLOR_BORDE,
                             linewidths=0.6 if cara.es_techo else 0.8, alpha=0.95 if cara.es_techo else 0.9)
        )
        if z is not None:
            _etiqueta_3d(eje, cara.poligono, cara.etiqueta, z)

    eje.plot([0, L], [W / 2, W / 2], [hc, hc], color=_COLOR_CUMBRERA, linewidth=1.2)
    _ajustar_ejes_3d(eje, geo, vista_3d)
    eje.set_xlabel("cumbrera", fontsize=7)
    eje.set_ylabel("normal", fontsize=7)
    eje.set_zlabel("altura", fontsize=7)
    eje.tick_params(labelsize=6)


# --- Vista 3D de presiones con flechas -----------------------------------------------------------------------
#
# Idea tomada de la calculadora web «CIRSOC Viento» (ver estado/13-contraste-cirsoc-viento-web.md): caras con
# una paleta divergente que es neutra (casi blanca) en p = 0, y flechas normales a cada cara de largo
# proporcional a |p|: la presión llega desde afuera y empuja la superficie; la succión sale de la superficie.
# Escala común para todas las caras del caso mostrado, con barra de colores en kN/m². Es solo presentación de
# los ``ZonaPresion`` ya calculados: no agrega cálculo.

_NEUTRO = (245, 247, 250)
_PALETA_SUCCION = [_NEUTRO, (188, 232, 236), (82, 182, 217), (56, 112, 193), (95, 61, 157)]
_PALETA_PRESION = [_NEUTRO, (255, 236, 166), (253, 177, 92), (237, 105, 75), (178, 44, 68)]
_COLOR_FLECHA_PRESION = "#a33a29"
_COLOR_FLECHA_SUCCION = "#285a9b"


def _cmap_frio_calido():
    """Colormap divergente en [-1, 1] -> [0, 1]: fríos para succión, cálidos para presión, neutro en 0."""

    from matplotlib.colors import LinearSegmentedColormap

    negativos = [(0.5 - 0.5 * i / (len(_PALETA_SUCCION) - 1), c) for i, c in enumerate(_PALETA_SUCCION)]
    positivos = [(0.5 + 0.5 * i / (len(_PALETA_PRESION) - 1), c) for i, c in enumerate(_PALETA_PRESION)]
    puntos = sorted(negativos[1:] + [(0.5, _NEUTRO)] + positivos[1:])
    return LinearSegmentedColormap.from_list(
        "presion_frio_calido", [(x, tuple(v / 255 for v in c)) for x, c in puntos])


_CMAP_FRIO_CALIDO = _cmap_frio_calido()


def color_presion_3d(p_neta: float, p_max_abs: float):
    """Color de una presión neta en la paleta fría/cálida, con la escala común ``p_max_abs``."""

    if p_max_abs <= 0:
        return _CMAP_FRIO_CALIDO(0.5)
    return _CMAP_FRIO_CALIDO(0.5 + 0.5 * max(-1.0, min(1.0, p_neta / p_max_abs)))


def _normal_exterior(poligono: list[tuple[float, float, float]], centro: tuple[float, float, float]) -> tuple[float, float, float]:
    """Normal unitaria de una cara plana, orientada hacia afuera de la nave (lejos de ``centro``)."""

    p0, p1, p2 = poligono[0], poligono[1], poligono[2]
    u = [p1[i] - p0[i] for i in range(3)]
    v = [p2[i] - p0[i] for i in range(3)]
    n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    modulo = math.sqrt(sum(c * c for c in n)) or 1.0
    n = [c / modulo for c in n]
    c = _centroide(poligono)
    if sum(n[i] * (c[i] - centro[i]) for i in range(3)) < 0:
        n = [-x for x in n]
    return (n[0], n[1], n[2])


@dataclass(frozen=True)
class FlechaPresion:
    """Flecha de una cara: ``desde`` -> ``hasta`` (en m), del color del signo."""

    desde: tuple[float, float, float]
    hasta: tuple[float, float, float]
    p_neta: float


def flecha_presion(
    poligono: list[tuple[float, float, float]], centro: tuple[float, float, float], p_neta: float,
    p_max_abs: float, largo_max: float,
) -> FlechaPresion | None:
    """Flecha normal a la cara, de largo ``largo_max·|p|/p_max_abs``. Presión: llega desde afuera hasta la cara;
    succión: sale de la cara hacia afuera. ``None`` si p = 0."""

    if not p_neta or p_max_abs <= 0 or largo_max <= 0:
        return None
    n = _normal_exterior(poligono, centro)
    c = _centroide(poligono)
    largo = largo_max * min(1.0, abs(p_neta) / p_max_abs)
    afuera = (c[0] + n[0] * largo, c[1] + n[1] * largo, c[2] + n[2] * largo)
    return FlechaPresion(afuera, c, p_neta) if p_neta > 0 else FlechaPresion(c, afuera, p_neta)


def dibujar_presiones_3d(
    fig: Figure,
    geo: GeometriaValida | None,
    zonas: list[ZonaPresion] | None,
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
    con_valores: bool = True,
) -> None:
    """Vista 3D grande del caso de carga elegido: caras coloreadas, flechas proporcionales a |p|, flecha de
    viento y barra de colores en kN/m². Conserva el ángulo de cámara si la figura ya tenía un eje 3D."""

    vista_3d = _vista_3d_previa(fig)
    fig.clear()
    if geo is None or not zonas:
        eje = fig.add_subplot(111)
        eje.axis("off")
        eje.text(0.5, 0.5, "Completá los datos para ver las presiones en 3D.", ha="center", va="center",
                 fontsize=10, color="#666666")
        return

    datos = _recolectar_datos_presion(geo, zonas, direccion, caso_gcpi_positivo, caso_techo_succion)
    L, W, hc, he = geo.cumbrera, geo.normal_cumbrera, geo.altura_cumbrera, geo.altura_alero
    centro = (L / 2, W / 2, (he + hc) / 4)
    largo_max = 0.22 * max(L, W, hc)

    # computed_zorder=False: las caras van en UNA colección (matplotlib las ordena por profundidad entre sí) y
    # las flechas y los valores se dibujan siempre encima, para que no queden tapados por la pared.
    eje = fig.add_axes((0.0, 0.14, 1.0, 0.8), projection="3d", computed_zorder=False)
    caras = _caras_presion_3d(geo, datos)
    colores = [
        color_presion_3d(c.zona.p_neta, datos.p_max_abs) if c.zona is not None else (_COLOR_TECHO if c.es_techo else _COLOR_PARED)
        for c in caras
    ]
    eje.add_collection3d(Poly3DCollection([c.poligono for c in caras], facecolor=colores, edgecolor=_COLOR_BORDE,
                                          linewidths=0.7, alpha=0.88, zorder=1))
    puntos = [p for c in caras for p in c.poligono]

    # Flechas: una por cara (las paredes laterales y las franjas repetidas en los 2 faldones llevan la suya), pero
    # el valor se rotula una sola vez por zona para no repetir el mismo número.
    rotuladas: set[int] = set()
    for cara in caras:
        if cara.zona is None:
            continue
        f = flecha_presion(cara.poligono, centro, cara.zona.p_neta, datos.p_max_abs, largo_max)
        if f is None:
            continue
        color = _COLOR_FLECHA_PRESION if f.p_neta > 0 else _COLOR_FLECHA_SUCCION
        d = [f.hasta[i] - f.desde[i] for i in range(3)]
        eje.quiver(*f.desde, *d, color=color, linewidth=1.8, arrow_length_ratio=0.25, zorder=5)
        puntos += [f.desde, f.hasta]
        if con_valores and id(cara.zona) not in rotuladas:
            rotuladas.add(id(cara.zona))
            # El valor va en el extremo exterior de la flecha (cola en presión, punta en succión).
            ext = f.desde if f.p_neta > 0 else f.hasta
            eje.text(*ext, f"{un.fmt(f.p_neta, 2)}", fontsize=8, color=color, ha="center", va="bottom",
                     fontweight="bold", zorder=6)

    # Flecha de viento frente a la cara de barlovento, a media altura del alero.
    sep = 0.25 * max(L, W)
    if datos.eje_viento_y:
        inicio, vector = (L / 2, -sep - 0.5 * largo_max, he / 2), (0, sep * 0.8, 0)
    else:
        inicio, vector = (-sep - 0.5 * largo_max, W / 2, he / 2), (sep * 0.8, 0, 0)
    eje.quiver(*inicio, *vector, color="#4b5563", linewidth=2.8, arrow_length_ratio=0.3, zorder=5)
    eje.text(*inicio, "Viento", fontsize=10, color="#374151", ha="center", va="top", fontweight="bold", zorder=6)
    puntos.append(inicio)

    eje.plot([0, L], [W / 2, W / 2], [hc, hc], color=_COLOR_CUMBRERA, linewidth=1.2, zorder=4)
    # Límites ajustados a lo dibujado (nave + flechas), con la misma escala en los 3 ejes.
    minimos = [min(p[i] for p in puntos) for i in range(3)]
    maximos = [max(p[i] for p in puntos) for i in range(3)]
    minimos[2] = 0.0
    eje.set_xlim(minimos[0], maximos[0])
    eje.set_ylim(minimos[1], maximos[1])
    eje.set_zlim(minimos[2], maximos[2])
    rangos = tuple(max(maximos[i] - minimos[i], 1e-6) for i in range(3))
    try:
        eje.set_box_aspect(rangos, zoom=1.05)
    except TypeError:
        eje.set_box_aspect(rangos)  # matplotlib < 3.6: sin zoom
    eje.view_init(elev=vista_3d[0], azim=vista_3d[1])
    eje.set_axis_off()

    fig.suptitle(
        f"Presiones netas en 3D — viento {'normal' if datos.eje_viento_y else 'paralelo'} a la cumbrera, "
        f"GCpi{'+' if caso_gcpi_positivo else '−'}, cubierta en {'succión' if caso_techo_succion else 'presión'}",
        fontsize=10,
    )
    # Barra de colores simétrica, en kN/m².
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    p_kn = un.valor(datos.p_max_abs)
    barra = fig.add_axes((0.2, 0.1, 0.6, 0.025))
    cb = fig.colorbar(ScalarMappable(Normalize(-p_kn, p_kn), _CMAP_FRIO_CALIDO), cax=barra, orientation="horizontal")
    cb.set_label(f"p neta [{un.actual()}]   ·   azul: succión (la flecha sale de la cara)   ·   rojo: presión (la flecha empuja la cara)",
                 fontsize=7)
    cb.ax.tick_params(labelsize=7)
