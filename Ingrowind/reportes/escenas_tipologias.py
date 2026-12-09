"""Escenas 3D de las demás tipologías (cartel, cubierta aislada, C&R de edificio, silos, otras estructuras y
paneles solares), con el mismo lenguaje visual que la nave del SPRFV (``escena_3d``).

Son esquemas de presentación de resultados ya calculados por los runners de ``gui/``: no agregan cálculo. Donde la
ubicación geométrica de una zona no la deriva el proyecto (p. ej. el ancho de las zonas de C&R de la cubierta, que
acá se dibuja con la distancia «a» de borde) el subtítulo lo aclara como esquemático.

Cada tipología expone ``casos_<tipología>(r) -> list[str]`` (opciones del selector de la UI) y
``escena_<tipología>(r, caso) -> Escena``. Convención de ejes: x e y horizontales, z vertical; el viento entra por
la cara de barlovento indicada por la flecha gris."""

from __future__ import annotations

import math
import re

from . import unidades as un
from .escena_3d import (
    COLOR_CUMBRERA,
    COLOR_PARED,
    COLOR_TECHO,
    COLOR_VIENTO,
    RGB,
    Cara,
    Escena,
    Flecha,
    Leyenda,
    Linea,
    Punto,
    agregar_flechas,
    caja,
    color_presion,
    normal_exterior,
    nuevo_cuerpo,
)

# Viento desde −x: la cámara arranca del lado de barlovento (x−, y−).
VISTA_VIENTO_X = (-128.0, 24.0)

COLOR_ESTRUCTURA: RGB = (176, 186, 199)
COLOR_PANEL: RGB = (120, 144, 176)
COLOR_RESULTANTE: RGB = (30, 41, 59)


def vacia(mensaje: str = "Completá datos válidos para ver el modelo 3D.") -> Escena:
    return Escena(aviso=mensaje)


def _viento(escena: Escena, desde: Punto, hasta: Punto) -> None:
    escena.viento = Flecha(desde, hasta, COLOR_VIENTO, None, 5.0, "Viento")


def _kn(n: float) -> str:
    return f"{un.fmt(n, 2, signo=False)} kN"


def _pmax(*valores: float) -> float:
    return max((abs(v) for v in valores), default=1.0) or 1.0


def _plano(poligono: list[Punto], normal: Punto, color: RGB, titulo: str, detalle: str,
           doble: bool = False, capa: int = 0) -> list[Cara]:
    """Cara plana; ``doble`` agrega la de abajo (para losas delgadas que se ven de ambos lados)."""
    cuerpo = nuevo_cuerpo()
    caras = [Cara(poligono, color, normal, titulo, detalle, cuerpo=cuerpo, capa=capa)]
    if doble:
        caras.append(Cara(list(reversed(poligono)), color, (-normal[0], -normal[1], -normal[2]), titulo, detalle,
                          cuerpo=cuerpo, capa=capa))
    return caras


def _cuad_normal(poligono: list[Punto], arriba: bool = True) -> Punto:
    """Normal de un cuadrilátero, hacia arriba (o hacia abajo)."""
    p0, p1, p2 = poligono[0], poligono[1], poligono[2]
    u = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    v = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    m = math.sqrt(sum(c * c for c in n)) or 1.0
    n = (n[0] / m, n[1] / m, n[2] / m)
    if (n[2] < 0) == arriba:
        n = (-n[0], -n[1], -n[2])
    return n


# =============================================================================================== cartel
def casos_cartel(r) -> list[str]:
    if r is None:
        return ["Caso A"]
    return ["Caso A", "Caso B"] + (["Caso C"] if r.caso_c else [])


def escena_cartel(r, caso: str = "Caso A") -> Escena:
    """Cartel lleno sobre postes: la cara a barlovento (y = 0) con la presión neta p = F/As, y en el Caso C las
    franjas desde el borde de barlovento con su p (Fig. 4.4-1)."""
    if r is None:
        return vacia()
    B, s, h = r.args.ancho, r.args.alto, r.args.altura
    t = r.args.espesor or max(0.12, 0.012 * B)
    z0 = h - s
    escena = Escena(huella=[(0, -0.1 * s, 0), (B, -0.1 * s, 0), (B, t + 0.1 * s, 0), (0, t + 0.1 * s, 0)])
    # Postes simbólicos (uno o dos) bajo el cartel.
    if z0 > 1e-6:
        ancho_poste = max(0.2, 0.025 * B)
        for xp in ([B / 2] if B < 6 else [B / 4, 3 * B / 4]):
            escena.caras += caja(xp - ancho_poste / 2, xp + ancho_poste / 2, t / 2 - ancho_poste / 2,
                                 t / 2 + ancho_poste / 2, 0, z0, COLOR_ESTRUCTURA, "Poste (esquemático)")
    cuerpo = caja(0, B, 0, t, z0, h, COLOR_PANEL, "Cartel", f"B = {B:g} m · s = {s:g} m · h = {h:g} m")
    escena.caras += [c for c in cuerpo if c.normal != (0, -1, 0)]
    largo_max = 0.45 * max(s, 0.15 * B)
    paso = max(s, B / 8) / 1.2

    if caso == "Caso C" and r.caso_c:
        ps = [f.fuerza_n / f.area_m2 for f in r.caso_c]
        pmax = _pmax(*ps)
        for i, (f, p) in enumerate(zip(r.caso_c, ps)):
            pol = [(f.x_desde_m, 0, z0), (f.x_hasta_m, 0, z0), (f.x_hasta_m, 0, h), (f.x_desde_m, 0, h)]
            escena.caras.append(Cara(pol, color_presion(p, pmax), (0, -1, 0), f"Caso C · franja {f.region}",
                                     f"Cf = {f.cf:.2f}   ·   F = {_kn(f.fuerza_n)}\np = {un.fmt(p, 3)} {un.actual()} "
                                     f"(sobre {f.area_m2:g} m²)"))
            agregar_flechas(escena, pol, (0, -1, 0), p, pmax, largo_max, paso, i, maximo=2)
        escena.subtitulo = "Caso C: franjas desde el borde de barlovento (Fig. 4.4-1) · p = F/A en " + un.actual()
    else:
        p = r.fuerza_ab_n / r.area_m2
        pmax = _pmax(p)
        pol = [(0, 0, z0), (B, 0, z0), (B, 0, h), (0, 0, h)]
        escena.caras.append(Cara(pol, color_presion(p, pmax), (0, -1, 0), caso,
                                 f"Cf = {r.cf_diseno:.3f}   ·   qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}   ·   G = {r.g:.2f}\n"
                                 f"F = {_kn(r.fuerza_ab_n)}   ·   p = {un.fmt(p, 3)} {un.actual()}"))
        agregar_flechas(escena, pol, (0, -1, 0), p, pmax, largo_max, paso, 0, maximo=5)
        # Resultante: centrada (Caso A) o con la excentricidad horizontal (Caso B).
        xr = B / 2 + (r.excentricidad_m if caso == "Caso B" else 0.0)
        zr = z0 + s / 2
        escena.flechas.append(Flecha((xr, -2.2 * largo_max, zr), (xr, -0.05, zr), COLOR_RESULTANTE, None, 3.2,
                                     f"F = {_kn(r.fuerza_ab_n)}" + (f" · e = {r.excentricidad_m:.2f} m"
                                                                    if caso == "Caso B" else "")))
        escena.subtitulo = (f"{caso}: p = F/As uniforme"
                            + (", resultante corrida e (Fig. 4.4-1)" if caso == "Caso B" else ", resultante centrada")
                            + f" · {un.actual()}")
    zv = z0 / 2 if z0 > s else h + 0.35 * s
    _viento(escena, (B * 0.12, -3.4 * largo_max, zv), (B * 0.12, -1.2 * largo_max, zv))
    escena.leyenda = Leyenda(un.valor(pmax))
    escena.titulo = "Cartel lleno — presión neta sobre la cara"
    return escena


# =============================================================================================== cubierta aislada
def casos_cubierta_aislada(r) -> list[str]:
    if r is None:
        return ["Viento normal"]
    casos = [f"Normal · {n.direccion} · Caso {n.caso}" for n in r.normal]
    casos += [f"Paralelo a la cumbrera · Caso {c}" for c in sorted({f.caso for f in r.paralelo})]
    return casos


def _faldones_cubierta(forma: str, L: float, B: float, h: float, theta: float) -> list[tuple[float, float, float, float]]:
    """Faldones como (x0, x1, z(x0), z(x1)); x en la dirección del viento normal, la cubierta ocupa y ∈ [0, B]."""
    t = math.tan(math.radians(theta))
    if forma == "vertiente_unica":
        # Borde alto en x = 0. Fig. 2.4-4 (Cap. 2-90, verificada contra el PDF): con γ = 0° el viento llega por
        # el borde alto y CNW es la mitad alta; con γ = 180° llega por el borde bajo y CNW es la mitad baja.
        return [(0.0, L, h + L / 2 * t, h - L / 2 * t)]
    dz = L / 4 * t
    if forma == "dos_aguas":        # cumbrera al medio
        return [(0.0, L / 2, h - dz, h + dz), (L / 2, L, h + dz, h - dz)]
    return [(0.0, L / 2, h + dz, h - dz), (L / 2, L, h - dz, h + dz)]    # diedro negativo: limahoya al medio


def escena_cubierta_aislada(r, caso: str | None = None) -> Escena:
    if r is None:
        return vacia()
    a = r.args
    L, B, h, theta = a.largo, a.ancho, a.altura, a.theta
    faldones = _faldones_cubierta(a.forma, L, B, h, theta)
    caso = caso or casos_cubierta_aislada(r)[0]
    escena = Escena(huella=[(0, 0, 0), (L, 0, 0), (L, B, 0), (0, B, 0)])
    largo_max = 0.22 * max(L, B)
    paso = max(L, B) / 5

    def z_en(x: float) -> float:
        for x0, x1, z0, z1 in faldones:
            if x0 - 1e-9 <= x <= x1 + 1e-9:
                return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
        return h

    # Columnas en las esquinas (esquemáticas).
    c = max(0.15, 0.02 * max(L, B))
    for xc in (c, L - c):
        for yc in (c, B - c):
            escena.caras += caja(xc - c / 2, xc + c / 2, yc - c / 2, yc + c / 2, 0, z_en(xc) - 0.05,
                                 COLOR_ESTRUCTURA, "Columna (esquemática)")

    def losa(x0: float, x1: float, y0: float, y1: float, p: float, pmax: float, titulo: str, detalle: str,
             grupo: int) -> None:
        pol = [(x0, y0, z_en(x0)), (x1, y0, z_en(x1)), (x1, y1, z_en(x1)), (x0, y1, z_en(x0))]
        n = _cuad_normal(pol)
        color = color_presion(p, pmax)
        escena.caras.extend(_plano(pol, n, color, titulo, detalle, doble=True))
        # CN > 0: presión neta hacia la cara superior (empuja hacia abajo); CN < 0: levanta.
        agregar_flechas(escena, pol, n, p, pmax, largo_max, paso, grupo, maximo=3)

    if caso.startswith("Normal"):
        fila = next(n for n in r.normal if f"Normal · {n.direccion} · Caso {n.caso}" == caso)
        desde_atras = "180" in fila.direccion and "0° y" not in fila.direccion
        pmax = _pmax(fila.pw, fila.pl)
        mitades = [(0.0, L / 2), (L / 2, L)]
        barlo, sota = (mitades[1], mitades[0]) if desde_atras else mitades
        for (x0, x1), p, cn, nombre, g in ((barlo, fila.pw, fila.cnw, "Mitad a barlovento", 1),
                                           (sota, fila.pl, fila.cnl, "Mitad a sotavento", 2)):
            for fx0, fx1, _z0, _z1 in faldones:  # partir en el quiebre de la cubierta si lo cruza
                lo, hi = max(x0, fx0), min(x1, fx1)
                if hi - lo > 1e-9:
                    losa(lo, hi, 0, B, p, pmax, nombre, f"CN = {cn:+.2f}   ·   p = {un.fmt(p, 3)} {un.actual()}\n"
                         f"{r.figura_sprfv}, Caso {fila.caso}", g)
        escena.vista = None if desde_atras else VISTA_VIENTO_X
        zv = h * 0.6
        if desde_atras:
            _viento(escena, (L + 0.55 * L, B / 2, zv), (L + 0.12 * L, B / 2, zv))
        else:
            _viento(escena, (-0.55 * L, B / 2, zv), (-0.12 * L, B / 2, zv))
        escena.subtitulo = f"{r.figura_sprfv} · {fila.direccion} · Caso {fila.caso} · p = qh·G·CN en {un.actual()}"
    else:
        caso_letra = caso[-1]
        filas = [f for f in r.paralelo if f.caso == caso_letra]
        pmax = _pmax(*(f.p for f in filas))
        for i, f in enumerate(filas):
            y0, y1 = f.x_desde_m, min(f.x_hasta_m if f.x_hasta_m is not None else B, B)
            if y1 - y0 <= 1e-9 or y0 >= B:
                continue
            for fx0, fx1, _z0, _z1 in faldones:
                losa(fx0, fx1, y0, y1, f.p, pmax, f"Franja {f.banda}",
                     f"CN = {f.cn:+.2f}   ·   p = {un.fmt(f.p, 3)} {un.actual()}\nFig. 2.4-7, Caso {f.caso}", 10 + i)
        _viento(escena, (L / 2, -0.55 * B, h * 0.6), (L / 2, -0.12 * B, h * 0.6))
        escena.subtitulo = f"Fig. 2.4-7 · viento paralelo · Caso {caso_letra} · franjas desde el borde de barlovento"
    escena.leyenda = Leyenda(un.valor(pmax))
    escena.titulo = "Cubierta aislada — presión neta (CN)"
    return escena


# =============================================================================================== C&R edificio
CASOS_CR = ["Succión (p −)", "Presión (p +)"]


def casos_cr(r) -> list[str]:
    return CASOS_CR


def _pentagono_franja(y0: float, y1: float, x: float, W: float, he: float, hc: float) -> list[Punto]:
    """Franja vertical y ∈ [y0, y1] del hastial en x (pentágono de la nave a dos aguas)."""
    def ztop(y: float) -> float:
        return he + (hc - he) * (1 - abs(y - W / 2) / (W / 2)) if W > 0 else he
    pts = [(x, y0, 0.0), (x, y1, 0.0), (x, y1, ztop(y1))]
    if y0 < W / 2 < y1:
        pts.append((x, W / 2, hc))
    pts.append((x, y0, ztop(y0)))
    return pts


def _cortes(total: float, a: float) -> list[tuple[float, float, bool, bool]]:
    """Tramos [lo, hi] de un borde de largo ``total`` con franjas de ancho a en los extremos:
    (lo, hi, toca_borde_inicial, toca_borde_final)."""
    a = min(a, total / 2)
    puntos = sorted({0.0, a, total - a, total})
    tramos = [(lo, hi) for lo, hi in zip(puntos, puntos[1:]) if hi - lo > 1e-9]
    return [(lo, hi, lo < 1e-9, hi > total - 1e-9) for lo, hi in tramos]


def escena_cr(r, caso: str = CASOS_CR[0]) -> Escena:
    """Mapa esquemático de zonas de C&R (paredes 4/5, cubierta 1/2/3) de una nave a dos aguas o plana, cada zona
    con su presión de diseño para el área efectiva elegida. Otras formas de cubierta: solo la nave."""
    if r is None:
        return vacia()
    a = r.args
    L, W, h, theta = a.cumbrera, a.normal_cumbrera, a.altura, a.theta
    if theta > 10:
        dz = W / 4 * math.tan(math.radians(theta))
        he, hc = h - dz, h + dz
    else:
        he, hc = h, h + W / 2 * math.tan(math.radians(theta))
    if he <= 0:
        return vacia("La geometría no es dibujable (alero bajo el terreno).")
    succion = caso.startswith("Succión")
    filas = {(f.elemento, f.zona): f for f in r.filas}

    def p_de(elemento: str, zona: str) -> tuple[float | None, str]:
        f = filas.get((elemento, f"Zona {zona}"))
        if f is None:
            return None, "Sin dato"
        p = f.p_negativa_dis if succion else f.p_positiva_dis
        gcp = f.gcp_negativo if succion else f.gcp_positivo
        extra = f" (mínimo {un.fmt(800, 2, False)} {un.actual()}, Art. 5.2.2)" if (p != (f.p_negativa if succion else f.p_positiva)) else ""
        return p, (f"(GCp) = {gcp:+.2f}   ·   A = {f.area_m2:g} m²\np = {un.fmt(p, 3)} {un.actual()}{extra}\n"
                   f"{f.articulo_ref}")

    todas = [p_de(e, z)[0] for e, z in (("Pared", "4"), ("Pared", "5"), ("Cubierta", "1"), ("Cubierta", "2"),
                                        ("Cubierta", "3"))]
    pmax = _pmax(*(p for p in todas if p is not None))
    escena = Escena(huella=[(0, 0, 0), (L, 0, 0), (L, W, 0), (0, W, 0)])
    centro = (L / 2, W / 2, he / 2)
    largo_max = 0.14 * max(L, W, hc)
    paso = 1e9  # una flecha por celda

    def agregar(pol: list[Punto], elemento: str, zona: str) -> None:
        p, detalle = p_de(elemento, zona)
        n = normal_exterior(pol, centro)
        if p is None:
            escena.caras.append(Cara(pol, COLOR_TECHO if elemento == "Cubierta" else COLOR_PARED, n,
                                     f"{elemento} · zona {zona}", detalle))
            return
        escena.caras.append(Cara(pol, color_presion(p, pmax), n, f"{elemento} · zona {zona}", detalle))
        agregar_flechas(escena, pol, n, p, pmax, largo_max, paso, hash((elemento, zona)), maximo=1,
                        rotulo=f"Z{zona} {un.fmt(p, 2)}")

    da = r.a
    if a.forma not in ("dos_aguas",):
        # Solo la volumetría: el mapa de zonas de las demás formas tiene otra geometría (Figs. 5.3-3 a 5.3-8).
        for pol in ([(0, 0, 0), (L, 0, 0), (L, 0, he), (0, 0, he)], [(0, W, 0), (L, W, 0), (L, W, he), (0, W, he)],
                    _pentagono_franja(0, W, 0, W, he, hc), _pentagono_franja(0, W, L, W, he, hc),
                    [(0, 0, he), (L, 0, he), (L, W / 2, hc), (0, W / 2, hc)],
                    [(0, W, he), (L, W, he), (L, W / 2, hc), (0, W / 2, hc)]):
            escena.caras.append(Cara(pol, COLOR_PARED, normal_exterior(pol, centro)))
        escena.titulo = "C&R — volumetría"
        escena.subtitulo = f"{r.figura_cubierta}: el mapa de zonas 3D está disponible para cubiertas a dos aguas o planas"
        return escena

    # Paredes largas (y = 0 y y = W): zona 5 en franjas de ancho a junto a las esquinas, zona 4 en el medio.
    for y in (0.0, W):
        for lo, hi, ini, fin in _cortes(L, da):
            agregar([(lo, y, 0), (hi, y, 0), (hi, y, he), (lo, y, he)], "Pared", "5" if ini or fin else "4")
    for x in (0.0, L):
        for lo, hi, ini, fin in _cortes(W, da):
            agregar(_pentagono_franja(lo, hi, x, W, he, hc), "Pared", "5" if ini or fin else "4")

    # Cubierta: con θ ≤ 7° (Fig. 5.3-2A) la cumbrera no es borde: zona 2 en el perímetro, 3 en las esquinas.
    # Con θ > 7° (Figs. 5.3-2B a D) también se marca la cumbrera como borde (esquemático).
    cumbrera_es_borde = theta > 7
    for lado in (0, 1):
        def punto(x: float, d: float) -> Punto:  # d = distancia horizontal desde el alero del faldón
            y = d if lado == 0 else W - d
            return (x, y, he + (hc - he) * d / (W / 2))
        if cumbrera_es_borde:
            tramos_d = _cortes(W / 2, da)
        else:  # el borde está solo en el alero; la cubierta sigue sin quiebre al otro faldón
            corte = min(da, W / 2)
            tramos_d = [t for t in ((0.0, corte, True, False), (corte, W / 2, False, False)) if t[1] - t[0] > 1e-9]
        for xlo, xhi, xi, xf in _cortes(L, da):
            for dlo, dhi, di, df in tramos_d:
                bordes = (xi or xf) + (di or df)
                zona = "3" if bordes >= 2 else "2" if bordes == 1 else "1"
                agregar([punto(xlo, dlo), punto(xhi, dlo), punto(xhi, dhi), punto(xlo, dhi)], "Cubierta", zona)

    escena.lineas.append(Linea((0, W / 2, hc), (L, W / 2, hc), COLOR_CUMBRERA, 1.4))
    escena.leyenda = Leyenda(un.valor(pmax), f"p de diseño [{un.actual()}]")
    escena.titulo = f"C&R — {'succión' if succion else 'presión'} de diseño por zona"
    escena.subtitulo = (f"{r.figura_cubierta} · a = {da:.2f} m · A = {a.area:g} m² · zonas dibujadas con ancho a "
                        "(esquemático)")
    return escena


# =============================================================================================== silos
_SEGMENTOS = 32


def casos_silo(r) -> list[str]:
    return ["Paredes (C&R) y techo (SPRFV)"]


def _p_pared_silo(r) -> list[tuple[float, float]]:
    """(α°, p) de la distribución de C&R en la pared, ordenada por α."""
    puntos = []
    for f in r.filas:
        m = re.search(r"α = (\d+(?:[.,]\d+)?)°", f.elemento)
        if f.seccion == "C&R paredes" and m and f.unidad == "N/m²":
            puntos.append((float(m.group(1).replace(",", ".")), f.valor))
    return sorted(puntos)


def _interpolar(tabla: list[tuple[float, float]], x: float) -> float:
    if x <= tabla[0][0]:
        return tabla[0][1]
    for (x0, y0), (x1, y1) in zip(tabla, tabla[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tabla[-1][1]


def escena_silo(r, caso: str | None = None) -> Escena:
    """Silo cilíndrico: pared coloreada con p(α) de la Fig. 5.10-1 alrededor (α medido desde la dirección de donde
    viene el viento), techo cónico con las zonas 1/2 del SPRFV y la fuerza total de arrastre."""
    if r is None:
        return vacia()
    a = r.args
    D, H, theta = a.diametro, a.altura, a.theta
    c = a.separacion_fondo or 0.0
    R = D / 2
    tabla = _p_pared_silo(r)
    techo = {f.elemento: f for f in r.filas if f.seccion == "SPRFV" and f.elemento.startswith("Techo")}
    valores = [p for _, p in tabla] + [f.valor for f in techo.values()]
    pmax = _pmax(*valores) if valores else 1.0
    escena = Escena(huella=[(R * math.cos(2 * math.pi * i / 16), R * math.sin(2 * math.pi * i / 16), 0)
                            for i in range(16)])
    escena.vista = VISTA_VIENTO_X
    cuerpo_silo = nuevo_cuerpo()
    largo_max = 0.3 * D
    z_cono = H + c + R * math.tan(math.radians(theta))
    if c > 0:  # patas esquemáticas
        for i in range(4):
            ang = math.pi / 4 + i * math.pi / 2
            xp, yp, w = 0.7 * R * math.cos(ang), 0.7 * R * math.sin(ang), max(0.2, 0.05 * D)
            escena.caras += caja(xp - w / 2, xp + w / 2, yp - w / 2, yp + w / 2, 0, c, COLOR_ESTRUCTURA, "Apoyo")
    for i in range(_SEGMENTOS):
        a0, a1 = 2 * math.pi * i / _SEGMENTOS, 2 * math.pi * (i + 1) / _SEGMENTOS
        am = (a0 + a1) / 2
        p0, p1 = (R * math.cos(a0), R * math.sin(a0)), (R * math.cos(a1), R * math.sin(a1))
        normal = (math.cos(am), math.sin(am), 0.0)
        # Viento desde −x: α = 0 en el punto de estancamiento (normal hacia −x).
        alfa = abs((math.degrees(am) - 180 + 180) % 360 - 180)
        pared = [(p0[0], p0[1], c), (p1[0], p1[1], c), (p1[0], p1[1], H + c), (p0[0], p0[1], H + c)]
        if tabla:
            p = _interpolar(tabla, alfa)
            escena.caras.append(Cara(pared, color_presion(p, pmax), normal, f"Pared, α ≈ {alfa:.0f}°",
                                     f"p = {un.fmt(p, 3)} {un.actual()} (interpolada de la Fig. 5.10-1)",
                                     cuerpo=cuerpo_silo, borde=False))
            if i % 2 == 0:
                rot = f"{un.fmt(p, 2)}" if round(alfa) % 45 == 0 or i in (0, _SEGMENTOS // 2) else ""
                agregar_flechas(escena, pared, normal, p, pmax, largo_max, 1e9, 100 + i, maximo=1, rotulo=rot)
        else:
            escena.caras.append(Cara(pared, COLOR_PARED, normal, "Pared", cuerpo=cuerpo_silo, borde=False))
        # Techo cónico: zona 1 dentro de b desde el borde a barlovento (x = −R), zona 2 el resto.
        cono = [(p0[0], p0[1], H + c), (p1[0], p1[1], H + c), (0.0, 0.0, z_cono)]
        nc = _cuad_normal(cono)
        xm = (p0[0] + p1[0]) / 2 * 0.66
        zona = "Techo, zona 1" if (xm + R) <= getattr(r, "b_zona1", D) else "Techo, zona 2"
        f = techo.get(zona)
        if f is not None:
            escena.caras.append(Cara(cono, color_presion(f.valor, pmax), nc, zona,
                                     f"Cp = {f.coef:+.2f}   ·   p = {un.fmt(f.valor, 3)} {un.actual()}\n{f.ref}",
                                     cuerpo=cuerpo_silo, borde=False))
        else:
            escena.caras.append(Cara(cono, COLOR_TECHO, nc, "Techo", cuerpo=cuerpo_silo, borde=False))
    for zona, f in techo.items():  # una flecha por zona del techo, en su centro aproximado
        xz = -R + 0.5 * min(getattr(r, "b_zona1", D), D) if zona.endswith("1") else R * 0.55
        base = (xz, 0.0, H + c + (R - abs(xz)) * math.tan(math.radians(theta)))
        largo = largo_max * max(0.18, abs(f.valor) / pmax)
        tope = (base[0], base[1], base[2] + largo)
        color = (163, 58, 41) if f.valor > 0 else (40, 90, 155)
        escena.flechas.append(Flecha(tope, base, color, None, 1.7, f"{un.fmt(f.valor, 2)}") if f.valor > 0 else
                              Flecha(base, tope, color, None, 1.7, f"{un.fmt(f.valor, 2)}"))
    arrastre = next((f for f in r.filas if f.seccion == "SPRFV" and f.unidad == "N"), None)
    if arrastre is not None:
        zf = c + H / 2
        escena.flechas.append(Flecha((-R - 2.4 * largo_max, -R * 1.6, zf), (-R - 0.4 * largo_max, -R * 1.6, zf),
                                     COLOR_RESULTANTE, None, 3.0, f"F arrastre = {_kn(arrastre.valor)}"))
    _viento(escena, (-R - 2.6 * largo_max, 0, c + H * 0.75), (-R - 1.25 * largo_max, 0, c + H * 0.75))
    escena.leyenda = Leyenda(un.valor(pmax))
    escena.titulo = f"Silo {r.configuracion} — presiones externas"
    escena.subtitulo = (f"D = {D:g} m · H = {H:g} m · paredes: C&R, Fig. 5.10-1 · techo: SPRFV, Fig. 4.5-5 · "
                        + un.actual())
    return escena


# =============================================================================================== otras estructuras
def casos_otras(r) -> list[str]:
    if r is None:
        return ["—"]
    if r.args.modo == "alero":
        return ["Neto negativo (levanta)", "Neto positivo (empuja)"]
    if r.args.modo == "parapeto":
        return ["SPRFV", "C&R, Caso A, +GCpi", "C&R, Caso B, +GCpi"]
    return ["SPRFV"]


def _fila(r, *tokens: str):
    return next((f for f in r.filas if all(t in f.concepto for t in tokens)), None)


def escena_otras(r, caso: str | None = None) -> Escena:
    if r is None:
        return vacia()
    a = r.args
    modo = a.modo
    caso = caso or casos_otras(r)[0]
    Lx = a.l if modo == "equipo" else a.normal_cumbrera
    By = a.b if modo == "equipo" else max(a.normal_cumbrera, 0.6 * Lx)
    h = a.altura
    escena = Escena(huella=[(0, 0, 0), (Lx, 0, 0), (Lx, By, 0), (0, By, 0)], vista=VISTA_VIENTO_X)
    escena.caras += caja(0, Lx, 0, By, 0, h, COLOR_PARED, "Edificio de apoyo", f"h = {h:g} m")
    largo_max = 0.12 * max(Lx, By, h)
    zv = h * 0.55
    _viento(escena, (-0.45 * Lx, By / 2, zv), (-0.08 * Lx, By / 2, zv))
    pmax = 1.0

    if modo == "equipo":
        lado = math.sqrt(max(a.ar, 1e-6))
        alto = a.af / lado
        x0, y0 = Lx / 2 - lado / 2, By / 2 - lado / 2
        equipo = caja(x0, x0 + lado, y0, y0 + lado, h, h + alto, (148, 163, 184), "Equipo",
                      f"Af = {a.af:g} m² · Ar = {a.ar:g} m² (dibujado como cubo de {lado:.2f} × {lado:.2f} × "
                      f"{alto:.2f} m)", capa=1)
        escena.caras += equipo
        fh, fv = _fila(r, "Fuerza lateral"), _fila(r, "levantamiento")
        if fh is not None:
            zc = h + alto / 2
            escena.flechas.append(Flecha((x0 - 2.5 * largo_max, By / 2, zc), (x0 - 0.02, By / 2, zc),
                                         COLOR_RESULTANTE, None, 3.2, f"Fh = {_kn(fh.valor)}"))
        if fv is not None:
            zt = h + alto
            escena.flechas.append(Flecha((Lx / 2, By / 2, zt + 0.02), (Lx / 2, By / 2, zt + 2.5 * largo_max),
                                         COLOR_RESULTANTE, None, 3.2, f"Fv = {_kn(fv.valor)}"))
        escena.titulo = "Equipo sobre techo — fuerzas del SPRFV (Art. 4.5.1)"
        escena.subtitulo = "Fh y Fv resultantes; el punto de aplicación de Fh no se deriva (≥ centroide de Af)"
        return escena

    if modo == "parapeto":
        hp, e = a.altura_parapeto, max(0.15, 0.01 * Lx)
        if caso == "SPRFV":
            pb, ps = _fila(r, "Parapeto a barlovento"), _fila(r, "Parapeto a sotavento")
            vals = {"bar": pb.valor if pb else None, "sot": ps.valor if ps else None}
            det = {"bar": pb.concepto if pb else "", "sot": ps.concepto if ps else ""}
        else:
            letra = "Caso A" if "Caso A" in caso else "Caso B"
            fb = _fila(r, letra, "cara a barlovento", "+GCpi")
            fs = _fila(r, letra, "cara a sotavento", "+GCpi")
            vals = {"bar": fb.valor if fb else None, "sot": fs.valor if fs else None}
            det = {"bar": fb.concepto if fb else "", "sot": fs.concepto if fs else ""}
        pmax = _pmax(*(v for v in vals.values() if v is not None))
        for x0, clave in ((0.0, "bar"), (Lx - e, "sot")):
            cuerpo = caja(x0, x0 + e, 0, By, h, h + hp, COLOR_ESTRUCTURA, "Parapeto", capa=1)
            p = vals[clave]
            for cara in cuerpo:
                exterior = cara.normal == ((-1, 0, 0) if clave == "bar" else (1, 0, 0))
                if exterior and p is not None:
                    cara.color = color_presion(p, pmax)
                    cara.titulo = "Parapeto a barlovento" if clave == "bar" else "Parapeto a sotavento"
                    cara.detalle = f"{det[clave]}\np = {un.fmt(p, 3)} {un.actual()}"
                    agregar_flechas(escena, cara.poligono, cara.normal, p, pmax, largo_max, max(By, hp) / 4,
                                    1 if clave == "bar" else 2, maximo=4)
            escena.caras += cuerpo
        escena.caras += caja(e, Lx - e, 0, e, h, h + hp, COLOR_ESTRUCTURA, "Parapeto", capa=1)
        escena.caras += caja(e, Lx - e, By - e, By, h, h + hp, COLOR_ESTRUCTURA, "Parapeto", capa=1)
        escena.titulo = f"Parapeto — {caso}"
        escena.subtitulo = "Presión combinada sobre los parapetos de barlovento y sotavento (Arts. 2.4.5 / 5.6) · " + un.actual()
    elif modo == "voladizo":
        vol = max(1.0, 0.08 * Lx)
        f = _fila(r, "Voladizo a barlovento") or _fila(r, "Voladizo")
        p = f.valor if f else 0.0
        pmax = _pmax(p)
        pol = [(-vol, 0, h), (0, 0, h), (0, By, h), (-vol, By, h)]
        escena.caras.extend(_plano(pol, (0, 0, 1), color_presion(p, pmax), "Voladizo a barlovento",
                                   (f.concepto if f else "") + f"\np = {un.fmt(p, 3)} {un.actual()}", doble=True))
        agregar_flechas(escena, pol, (0, 0, 1), p, pmax, largo_max, By / 4, 1, maximo=4)
        escena.titulo = "Voladizo de cubierta — presión neta (SPRFV)"
        escena.subtitulo = "Voladizo dibujado con un vuelo esquemático · " + un.actual()
    else:  # alero adosado
        neg = caso.startswith("Neto negativo")
        f = _fila(r, "Neto", "negativo" if neg else "positivo")
        p = f.valor if f else 0.0
        pmax = _pmax(p)
        he = h * 0.55
        hc = a.hc_he * he
        vuelo = max(1.0, 0.25 * h)
        pol = [(-vuelo, 0.25 * By, hc), (0, 0.25 * By, hc), (0, 0.75 * By, hc), (-vuelo, 0.75 * By, hc)]
        escena.caras.extend(_plano(pol, (0, 0, 1), color_presion(p, pmax), "Alero adosado",
                                   (f.concepto if f else "") + f"\np = {un.fmt(p, 3)} {un.actual()}", doble=True))
        agregar_flechas(escena, pol, (0, 0, 1), p, pmax, largo_max, By / 6, 1, maximo=4)
        escena.titulo = "Alero adosado a pared — presión neta (Art. 5.9)"
        escena.subtitulo = f"hc/he = {a.hc_he:g} · alero dibujado a media pared (esquemático) · {un.actual()}"
    escena.leyenda = Leyenda(un.valor(pmax))
    return escena


# =============================================================================================== paneles solares
def casos_paneles(r) -> list[str]:
    if r is None:
        return ["—"]
    if r.args.modo == "terreno":
        return [f.zona for f in r.filas_terreno] or ["—"]
    return [f"{f.zona} · levantamiento (−)" for f in r.filas] + [f"{f.zona} · presión (+)" for f in r.filas]


def _panel_inclinado(x0: float, y0: float, y1: float, z0: float, cuerda: float, omega: float) -> list[Punto]:
    """Panel con el borde bajo en x0 (a barlovento), inclinado ω hacia +x."""
    cx, cz = cuerda * math.cos(math.radians(omega)), cuerda * math.sin(math.radians(omega))
    return [(x0, y0, z0), (x0 + cx, y0, z0 + cz), (x0 + cx, y1, z0 + cz), (x0, y1, z0)]


def escena_paneles(r, caso: str | None = None) -> Escena:
    if r is None:
        return vacia()
    a = r.args
    caso = caso or casos_paneles(r)[0]
    escena = Escena(vista=VISTA_VIENTO_X)
    if a.modo == "terreno":
        fila = next((f for f in r.filas_terreno if f.zona == caso), r.filas_terreno[0] if r.filas_terreno else None)
        n = int(a.numero_filas)
        Lx = (n - 1) * a.s_filas + a.lc
        escena.huella = [(0, 0, 0), (Lx, 0, 0), (Lx, a.wg, 0), (0, a.wg, 0)]
        z0 = max(0.1, a.h_conjunto - a.lc / 2 * math.sin(math.radians(a.omega)))
        for i in range(n):
            pol = _panel_inclinado(i * a.s_filas, 0, a.wg, z0, a.lc, a.omega)
            nn = _cuad_normal(pol)
            es_zona = fila is not None
            escena.caras.extend(_plano(pol, nn, COLOR_PANEL, f"Fila {i + 1}",
                                       (f"{fila.zona}: GCgn = {fila.gcgn:.2f} · GCgm = {fila.gcgm:.2f}\n"
                                        f"±Fn = {_kn(fila.fn_n)} · ±Mc = {fila.mc_nm / 1000:.2f} kN·m · "
                                        f"Fh mín = {_kn(fila.fh_min_n)}") if es_zona else "", doble=True))
            for y in (0.1 * a.wg, 0.9 * a.wg):  # soportes
                xs = i * a.s_filas + a.lc / 2 * math.cos(math.radians(a.omega))
                escena.caras += caja(xs - 0.05, xs + 0.05, y - 0.05, y + 0.05, 0, a.h_conjunto,
                                     COLOR_ESTRUCTURA, "Soporte")
        if fila is not None:
            xm = a.lc / 2 * math.cos(math.radians(a.omega))
            zm = a.h_conjunto
            largo = 0.6 * a.s_filas
            escena.flechas.append(Flecha((xm, a.wg / 2, zm), (xm, a.wg / 2, zm + largo), COLOR_RESULTANTE, None,
                                         3.0, f"±Fn = {_kn(fila.fn_n)} ({fila.zona})"))
        _viento(escena, (-0.35 * Lx - 2, a.wg / 2, a.h_conjunto), (-0.06 * Lx - 0.5, a.wg / 2, a.h_conjunto))
        escena.titulo = "Paneles sobre el terreno (Art. 4.5.5)"
        escena.subtitulo = (f"{n} filas · Lc = {a.lc:g} m · ω = {a.omega:g}° · S = {a.s_filas:g} m · "
                            "fuerza normal resultante por panel")
        return escena

    # Sobre techo: nave de WL × WS × h con filas de paneles a d0 del borde.
    WL, WS, h = a.wl, a.ws, a.altura
    escena.huella = [(0, 0, 0), (WL, 0, 0), (WL, WS, 0), (0, WS, 0)]
    escena.caras += caja(0, WL, 0, WS, 0, h, COLOR_PARED, "Edificio")
    hp = getattr(a, "parapeto", 0) or 0
    if hp > 0:
        e = max(0.12, 0.005 * WL)
        for args in ((0, e, 0, WS), (WL - e, WL, 0, WS), (e, WL - e, 0, e), (e, WL - e, WS - e, WS)):
            escena.caras += caja(*args, h, h + hp, COLOR_ESTRUCTURA, "Parapeto", capa=1)
    fila = next((f for f in r.filas if caso.startswith(f.zona)), None)
    levanta = "levantamiento" in caso
    p = (fila.p_negativa if levanta else fila.p_positiva) if fila else 0.0
    pmax = _pmax(p)
    omega = a.omega if a.modo == "techo_inclinado" else 0.0
    cuerda = a.cuerda if a.modo == "techo_inclinado" else 2.0
    separacion = a.d1 if a.d1 else max(2.5 * cuerda, cuerda + 1.0)
    d0 = min(a.d0, WL / 3)
    filas_x = []
    x = d0
    while x + cuerda <= WL - d0 + 1e-9 and len(filas_x) < 12:
        filas_x.append(x)
        x += separacion
    z0 = h + 0.15
    for i, x0 in enumerate(filas_x):
        pol = _panel_inclinado(x0, d0, WS - d0, z0, cuerda, omega)
        nn = _cuad_normal(pol)
        detalle = (f"{fila.zona} ({fila.detalle})\ncoef. = {fila.coef_negativo if levanta else fila.coef_positivo:+.2f}"
                   f"   ·   p = {un.fmt(p, 3)} {un.actual()}") if fila else ""
        escena.caras.extend(_plano(pol, nn, color_presion(p, pmax), f"Fila de paneles {i + 1}", detalle, doble=True,
                                   capa=1))
        agregar_flechas(escena, pol, nn, p, pmax, 0.08 * max(WL, WS), max(WS, cuerda) / 3, 1, maximo=3)
    _viento(escena, (-0.35 * WL, WS / 2, h * 0.6), (-0.06 * WL, WS / 2, h * 0.6))
    escena.leyenda = Leyenda(un.valor(pmax))
    escena.titulo = f"Paneles sobre techo — {caso}"
    escena.subtitulo = ("Todas las filas con el valor de la zona elegida; la ubicación de las zonas sigue la figura "
                        "del artículo · " + un.actual())
    return escena
