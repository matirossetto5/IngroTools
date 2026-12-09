"""Escena 3D de la nave, independiente de la interfaz (sin Qt ni matplotlib).

Describe lo que se dibuja --caras coloreadas, flechas de presión, cotas, flecha de viento, leyenda-- y una cámara
ortográfica de órbita (giro horizontal + inclinación) que proyecta los puntos a la pantalla. El visor de la UI
(``ui/widgets/visor_3d.py``) solo pinta lo que esta escena le entrega; así la geometría se puede probar sin
ventana. Es solo presentación de los ``ZonaPresion`` ya calculados: no agrega cálculo.

Estilo tomado de la calculadora web «CIRSOC Viento» (ver estado/13-contraste-cirsoc-viento-web.md): paleta
divergente neutra en p = 0, flechas normales a cada cara de largo proporcional a |p| (la presión llega a la cara,
la succión sale de ella), ocultamiento de caras traseras y leyenda con la escala común del caso."""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from viento102.edificio_sprfv.ensamblado import ZonaPresion
from viento102.edificio_sprfv.tipos import DireccionViento

from . import unidades as un
from .visual_edificio import (
    _PALETA_PRESION,
    _PALETA_SUCCION,
    GeometriaValida,
    _caras_presion_3d,
    _centroide,
    _normal_exterior,
    _recolectar_datos_presion,
)

Punto = tuple[float, float, float]
RGB = tuple[int, int, int]

COLOR_PARED: RGB = (214, 223, 233)
COLOR_TECHO: RGB = (226, 190, 150)
COLOR_BORDE: RGB = (51, 71, 91)
COLOR_CUMBRERA: RGB = (192, 57, 43)
COLOR_FLECHA_PRESION: RGB = (163, 58, 41)
COLOR_FLECHA_SUCCION: RGB = (40, 90, 155)
COLOR_VIENTO: RGB = (75, 85, 99)
COLOR_COTA: RGB = (71, 85, 105)

# Largo mínimo de una flecha, como fracción del máximo: una presión chica sigue siendo legible (el rótulo lleva el
# valor real, así que el largo no se lee como medida exacta).
_FRACCION_MINIMA_FLECHA = 0.18


# --------------------------------------------------------------------------------------------- vectores
def _resta(a: Punto, b: Punto) -> Punto:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _suma(a: Punto, b: Punto, k: float = 1.0) -> Punto:
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _punto(a: Punto, b: Punto) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cruz(a: Punto, b: Punto) -> Punto:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unitario(a: Punto) -> Punto:
    m = math.sqrt(_punto(a, a)) or 1.0
    return (a[0] / m, a[1] / m, a[2] / m)


# --------------------------------------------------------------------------------------------- colores
def _interpolar(paleta: list[RGB], t: float) -> RGB:
    t = max(0.0, min(1.0, t)) * (len(paleta) - 1)
    i = min(int(t), len(paleta) - 2)
    f = t - i
    a, b = paleta[i], paleta[i + 1]
    return tuple(round(a[k] + (b[k] - a[k]) * f) for k in range(3))  # type: ignore[return-value]


def color_presion(p_neta: float, p_max_abs: float) -> RGB:
    """Color de la paleta fría (succión) / cálida (presión), neutro en p = 0, con la escala común ``p_max_abs``."""
    if p_max_abs <= 0:
        return _PALETA_PRESION[0]
    t = abs(p_neta) / p_max_abs
    return _interpolar(_PALETA_PRESION if p_neta > 0 else _PALETA_SUCCION, t)


def paleta_leyenda(n: int = 64) -> list[tuple[float, RGB]]:
    """Paradas de la barra de colores de -1 (succión máxima) a +1 (presión máxima)."""
    return [(x, color_presion(x, 1.0)) for x in (-1 + 2 * i / (n - 1) for i in range(n))]


# --------------------------------------------------------------------------------------------- escena
@dataclass
class Cara:
    poligono: list[Punto]
    color: RGB
    normal: Punto
    titulo: str = ""
    detalle: str = ""
    es_techo: bool = False
    cuerpo: int | None = None  # caras de un mismo sólido se ordenan juntas (None = la cara sola)
    capa: int = 0  # 1 = apoyado sobre otro cuerpo (equipos, parapetos, paneles): se dibuja después
    borde: bool = True


@dataclass
class Flecha:
    desde: Punto
    hasta: Punto
    color: RGB
    normal_cara: Punto | None = None  # para ocultar las de caras que no se ven
    grosor: float = 2.0
    rotulo: str = ""
    grupo: int | None = None  # flechas del mismo grupo (zona) se rotulan una sola vez entre las visibles


@dataclass
class Cota:
    a: Punto
    b: Punto
    texto: str
    desplazamiento: Punto = (0.0, 0.0, 0.0)  # corrimiento de la línea de cota respecto de la arista medida


@dataclass
class Linea:
    a: Punto
    b: Punto
    color: RGB
    grosor: float = 1.5


@dataclass
class Leyenda:
    p_max_kn: float
    titulo: str = field(default_factory=lambda: f"p neta [{un.actual()}]")


@dataclass
class Escena:
    caras: list[Cara] = field(default_factory=list)
    flechas: list[Flecha] = field(default_factory=list)
    cotas: list[Cota] = field(default_factory=list)
    lineas: list[Linea] = field(default_factory=list)
    viento: Flecha | None = None
    leyenda: Leyenda | None = None
    titulo: str = ""
    subtitulo: str = ""
    aviso: str = ""  # si no hay nada que dibujar
    huella: list[Punto] = field(default_factory=list)  # contorno en planta (sombra en el piso)
    vista: tuple[float, float] | None = None  # (giro, inclinación) inicial; None = la de la cámara por defecto

    def puntos(self) -> list[Punto]:
        pts = [p for c in self.caras for p in c.poligono]
        pts += [p for f in self.flechas for p in (f.desde, f.hasta)]
        pts += [_suma(p, c.desplazamiento) for c in self.cotas for p in (c.a, c.b)]
        if self.viento is not None:
            pts += [self.viento.desde, self.viento.hasta]
        return pts

    def caja(self) -> tuple[Punto, Punto]:
        pts = self.puntos() or [(0.0, 0.0, 0.0)]
        return (tuple(min(p[i] for p in pts) for i in range(3)),  # type: ignore[return-value]
                tuple(max(p[i] for p in pts) for i in range(3)))


# --------------------------------------------------------------------------------------------- cámara
@dataclass
class Camara:
    """Cámara ortográfica que orbita alrededor del centro de la escena.

    ``giro``: ángulo horizontal en grados (0 = mirando desde +x); ``inclinacion``: 0 = horizontal, 90 = planta."""

    giro: float = -58.0
    inclinacion: float = 24.0
    zoom: float = 1.0
    desplazamiento: tuple[float, float] = (0.0, 0.0)

    INCLINACION_MIN = 0.0
    INCLINACION_MAX = 90.0

    def limitar(self) -> None:
        self.inclinacion = max(self.INCLINACION_MIN, min(self.INCLINACION_MAX, self.inclinacion))
        self.giro = (self.giro + 180.0) % 360.0 - 180.0
        self.zoom = max(0.2, min(8.0, self.zoom))

    def base(self) -> tuple[Punto, Punto, Punto]:
        """(derecha, arriba, hacia_camara) unitarios en coordenadas del mundo."""
        g, i = math.radians(self.giro), math.radians(self.inclinacion)
        hacia = (math.cos(i) * math.cos(g), math.cos(i) * math.sin(g), math.sin(i))
        derecha = (-math.sin(g), math.cos(g), 0.0)
        arriba = _cruz(hacia, derecha)
        return derecha, arriba, hacia

    def ve(self, normal: Punto) -> bool:
        return _punto(normal, self.base()[2]) > 1e-6


class Proyector:
    """Transforma puntos 3D a la pantalla para una cámara, un centro y una escala dados."""

    def __init__(self, camara: Camara, centro: Punto, escala: float, origen: tuple[float, float]) -> None:
        self.derecha, self.arriba, self.hacia = camara.base()
        self.centro = centro
        self.escala = escala * camara.zoom
        self.ox = origen[0] + camara.desplazamiento[0]
        self.oy = origen[1] + camara.desplazamiento[1]

    def __call__(self, p: Punto) -> tuple[float, float]:
        d = _resta(p, self.centro)
        return self.ox + self.escala * _punto(d, self.derecha), self.oy - self.escala * _punto(d, self.arriba)

    def profundidad(self, p: Punto) -> float:
        """Mayor = más cerca de la cámara."""
        return _punto(_resta(p, self.centro), self.hacia)


def encuadre(escena: Escena, camara: Camara, ancho: float, alto: float, margen: float = 0.06) -> Proyector:
    """Proyector que llena un rectángulo de ``ancho`` x ``alto`` con lo dibujado, visto con la cámara dada
    (zoom 1 = justo, con ``margen`` relativo a cada lado)."""
    pmin, pmax = escena.caja()
    centro = tuple((pmin[i] + pmax[i]) / 2 for i in range(3))
    base = Proyector(Camara(camara.giro, camara.inclinacion), centro, 1.0, (0.0, 0.0))  # type: ignore[arg-type]
    pantalla = [base(p) for p in escena.puntos()] or [(0.0, 0.0)]
    xs, ys = [q[0] for q in pantalla], [q[1] for q in pantalla]
    w, h = max(max(xs) - min(xs), 1e-6), max(max(ys) - min(ys), 1e-6)
    escala = (1 - 2 * margen) * min(ancho / w, alto / h)
    proy = Proyector(camara, centro, escala, (ancho / 2, alto / 2))  # type: ignore[arg-type]
    # Centrar el rectángulo proyectado (no el centro de la caja 3D, que en perspectiva oblicua queda corrido).
    proy.ox -= escala * camara.zoom * (max(xs) + min(xs)) / 2
    proy.oy -= escala * camara.zoom * (max(ys) + min(ys)) / 2
    return proy


# --------------------------------------------------------------------------------------------- constructores
def _cotas_nave(geo: GeometriaValida) -> list[Cota]:
    L, W, he, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_alero, geo.altura_cumbrera
    sep = 0.08 * max(L, W)
    cotas = [
        Cota((0, 0, 0), (L, 0, 0), f"{L:g} m", (0, -sep, 0)),
        Cota((L, 0, 0), (L, W, 0), f"{W:g} m", (sep, 0, 0)),
        Cota((0, 0, 0), (0, 0, he), f"alero {he:.2f} m", (0, -sep, 0)),
    ]
    if hc - he > 1e-6:
        cotas.append(Cota((L, W / 2, 0), (L, W / 2, hc), f"cumbrera {hc:.2f} m · θ = {geo.theta:g}°",
                          (2.5 * sep, 0, 0)))
    return cotas


def _caras_geometricas(geo: GeometriaValida) -> list[tuple[list[Punto], bool]]:
    L, W, he, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_alero, geo.altura_cumbrera
    b00, b10, b11, b01 = (0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)
    e00, e10, e11, e01 = (0, 0, he), (L, 0, he), (L, W, he), (0, W, he)
    c0, c1 = (0, W / 2, hc), (L, W / 2, hc)
    return [
        ([b00, b01, e01, c0, e00], False), ([b10, b11, e11, c1, e10], False),
        ([b00, b10, e10, e00], False), ([b01, b11, e11, e01], False),
        ([e00, e10, c1, c0], True), ([e01, e11, c1, c0], True),
    ]


def _centro_nave(geo: GeometriaValida) -> Punto:
    return (geo.cumbrera / 2, geo.normal_cumbrera / 2, (geo.altura_alero + geo.altura_cumbrera) / 4)


def _huella(geo: GeometriaValida) -> list[Punto]:
    L, W = geo.cumbrera, geo.normal_cumbrera
    return [(0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)]


def escena_nave(geo: GeometriaValida | None) -> Escena:
    """Geometría de la nave con cotas (L, B, alero, cumbrera y θ)."""
    if geo is None:
        return Escena(aviso="Completá cumbrera, normal a cumbrera, altura y θ con valores positivos\n"
                            "(y una altura media compatible con la pendiente) para ver la nave.")
    centro = _centro_nave(geo)
    caras = [Cara(pol, COLOR_TECHO if techo else COLOR_PARED, _normal_exterior(pol, centro), es_techo=techo)
             for pol, techo in _caras_geometricas(geo)]
    L, W, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_cumbrera
    return Escena(
        caras=caras,
        cotas=_cotas_nave(geo),
        lineas=[Linea((0, W / 2, hc), (L, W / 2, hc), COLOR_CUMBRERA, 2.0)],
        titulo="Geometría de la nave",
        subtitulo=f"L = {L:g} m  ·  B = {W:g} m  ·  h = {geo.altura:g} m  ·  θ = {geo.theta:g}°",
        huella=_huella(geo),
    )


def _puntos_en_cara(poligono: list[Punto], normal: Punto, paso: float, maximo: int = 4) -> list[Punto]:
    """Grilla de puntos dentro de una cara plana (convexa) para repartir flechas sobre ella."""
    u = _unitario(_resta(poligono[1], poligono[0]))
    v = _cruz(normal, u)
    o = poligono[0]
    loc = [(_punto(_resta(p, o), u), _punto(_resta(p, o), v)) for p in poligono]
    umin, umax = min(a for a, _ in loc), max(a for a, _ in loc)
    vmin, vmax = min(b for _, b in loc), max(b for _, b in loc)
    nu = max(1, min(maximo, round((umax - umin) / paso)))
    nv = max(1, min(maximo, round((vmax - vmin) / paso)))

    def dentro(x: float, y: float) -> bool:
        signo = 0
        for (x1, y1), (x2, y2) in zip(loc, loc[1:] + loc[:1]):
            c = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
            if abs(c) < 1e-12:
                continue
            s = 1 if c > 0 else -1
            if signo and s != signo:
                return False
            signo = s
        return True

    puntos = []
    for i in range(nu):
        for j in range(nv):
            x = umin + (i + 0.5) * (umax - umin) / nu
            y = vmin + (j + 0.5) * (vmax - vmin) / nv
            if dentro(x, y):
                puntos.append(_suma(_suma(o, u, x), v, y))
    return puntos or [_centroide(poligono)]


def agregar_flechas(escena: Escena, poligono: list[Punto], normal: Punto, p: float, p_max_abs: float,
                    largo_max: float, paso: float, grupo: int, maximo: int = 4, rotulo: str | None = None) -> None:
    """Flechas repartidas sobre una cara, normales a ella y de largo ∝ |p| (con un mínimo legible). Presión: llegan
    a la cara desde afuera; succión: salen. La más cercana al centro lleva el rótulo (por defecto p en la unidad elegida)."""
    if not p or p_max_abs <= 0:
        return
    color = COLOR_FLECHA_PRESION if p > 0 else COLOR_FLECHA_SUCCION
    largo = largo_max * max(_FRACCION_MINIMA_FLECHA, min(1.0, abs(p) / p_max_abs))
    base = _puntos_en_cara(poligono, normal, paso, maximo)
    cg = _centroide(poligono)
    principal = min(base, key=lambda q: math.dist(q, cg))
    texto = f"{un.fmt(p, 2)}" if rotulo is None else rotulo
    for q in base:
        afuera = _suma(q, normal, largo)
        desde, hasta = (afuera, q) if p > 0 else (q, afuera)
        es_principal = q is principal
        escena.flechas.append(Flecha(desde, hasta, color, normal, 1.7 if es_principal else 1.3,
                                     texto if es_principal else "", grupo))


def normal_exterior(poligono: list[Punto], centro: Punto) -> Punto:
    return _normal_exterior(poligono, centro)


_CUERPOS = itertools.count(1)


def nuevo_cuerpo() -> int:
    return next(_CUERPOS)


def caja(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, color: RGB, titulo: str = "",
         detalle: str = "", sin_base: bool = True, capa: int = 0) -> list[Cara]:
    """Prisma recto como caras con normales exteriores (sin la cara de abajo, que apoya)."""
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    caras = [
        ([v[0], v[1], v[5], v[4]], (0, -1, 0)), ([v[1], v[2], v[6], v[5]], (1, 0, 0)),
        ([v[2], v[3], v[7], v[6]], (0, 1, 0)), ([v[3], v[0], v[4], v[7]], (-1, 0, 0)),
        ([v[4], v[5], v[6], v[7]], (0, 0, 1)),
    ]
    if not sin_base:
        caras.append(([v[0], v[3], v[2], v[1]], (0, 0, -1)))
    cuerpo = nuevo_cuerpo()
    return [Cara(pol, color, n, titulo, detalle, cuerpo=cuerpo, capa=capa) for pol, n in caras]


def _detalle_zona(z: ZonaPresion) -> str:
    return (f"Cp = {z.cp:+.2f}   ·   GCpi = {z.gcpi_utilizado:+.2f}\n"
            f"q = {un.fmt(z.q_utilizado, 3, signo=False)} {un.actual()}   ·   qi = {un.fmt(z.qi_utilizado, 3, signo=False)} {un.actual()}\n"
            f"p neta = {un.fmt(z.p_neta, 3)} {un.actual()}   ({z.articulo_ref})")


def escena_presiones(
    geo: GeometriaValida | None,
    zonas: list[ZonaPresion] | None,
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> Escena:
    """Caras coloreadas por p neta, flechas repartidas sobre cada cara, flecha de viento y leyenda."""
    if geo is None or not zonas:
        return Escena(aviso="Completá los datos de la nave y del viento\npara ver las presiones en 3D.")

    datos = _recolectar_datos_presion(geo, zonas, direccion, caso_gcpi_positivo, caso_techo_succion)
    L, W, he, hc = geo.cumbrera, geo.normal_cumbrera, geo.altura_alero, geo.altura_cumbrera
    centro = _centro_nave(geo)
    largo_max = 0.2 * max(L, W, hc)
    paso = max(L, W, hc) / 5

    escena = Escena(huella=_huella(geo))
    for c in _caras_presion_3d(geo, datos):
        n = _normal_exterior(c.poligono, centro)
        z = c.zona
        if z is None:
            escena.caras.append(Cara(c.poligono, COLOR_TECHO if c.es_techo else COLOR_PARED, n,
                                     c.etiqueta.replace("\n", " "), "Sin dato para este caso", c.es_techo))
            continue
        nombre = z.nombre.rsplit(" (GCpi", 1)[0]
        escena.caras.append(Cara(c.poligono, color_presion(z.p_neta, datos.p_max_abs), n, nombre,
                                 _detalle_zona(z), c.es_techo))
        agregar_flechas(escena, c.poligono, n, z.p_neta, datos.p_max_abs, largo_max, paso, id(z))

    # Flecha de viento: frente a la cara de barlovento, más allá de las flechas de presión.
    cerca, lejos = 1.25 * largo_max, 1.25 * largo_max + 0.3 * max(L, W)
    if datos.eje_viento_y:
        desde, hasta = (L / 2, -lejos, he * 0.5), (L / 2, -cerca, he * 0.5)
    else:
        desde, hasta = (-lejos, W / 2, he * 0.5), (-cerca, W / 2, he * 0.5)
    escena.viento = Flecha(desde, hasta, COLOR_VIENTO, None, 5.0, "Viento")
    escena.lineas.append(Linea((0, W / 2, hc), (L, W / 2, hc), COLOR_CUMBRERA, 1.6))
    escena.leyenda = Leyenda(un.valor(datos.p_max_abs))
    escena.titulo = f"Presiones netas — viento {'normal' if datos.eje_viento_y else 'paralelo'} a la cumbrera"
    escena.subtitulo = (f"GCpi{'+' if caso_gcpi_positivo else '−'}  ·  cubierta en "
                        f"{'succión' if caso_techo_succion else 'presión'}  ·  valores en {un.actual()}")
    return escena
