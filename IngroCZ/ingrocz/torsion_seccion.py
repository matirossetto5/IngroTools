"""
Propiedades de TORSIÓN de la sección BRUTA — centro de corte (x0, y0) y
constante de alabeo (Cw). Extensión de Bloque 1 pendiente desde el arranque
del proyecto (ver `geometria_seccion.py`), necesaria recién ahora para
pandeo lateral-torsional (CIRSOC 303 art. C.3.1.2.1).

MÉTODO (coordenada sectorial, teoría de Vlasov para secciones abiertas de
pared delgada — el método estándar para esto, igual que el resto del
proyecto usa el método lineal para A, Ix, Iy):

  1. Coordenada sectorial ω respecto de un polo P, recorriendo la línea
     media desde un origen arbitrario s=0:
         ω_P(s) = ∫_0^s [(x-xP)·dy - (y-yP)·dx]
     (el doble del área barrida por el radio vector polo->punto).

  2. El centro de corte (xs,ys) es el ÚNICO polo para el cual ω_P cumple
     las condiciones de ortogonalidad ∫ω·x·t·ds = 0 y ∫ω·y·t·ds = 0
     (definición de Vlasov). Se puede demostrar (ver deducción en el
     docstring de `_centro_corte`) que, calculando ω respecto del
     BARICENTRO con cualquier origen s=0, el centro de corte relativo al
     baricentro sale de resolver un sistema lineal 2x2 en función de
     Ix, Iy, Ixy y de las integrales Iωx=∫ω·x·t·ds, Iωy=∫ω·y·t·ds.

  3. Una vez conocido el centro de corte, se recalcula ω respecto de ÉL
     (coordenada sectorial "principal" salvo una constante aditiva), se le
     resta su promedio ponderado por longitud (para que ∫ωn·t·ds=0, la
     tercera condición de normalización de Vlasov) y:
         Cw = ∫ ωn² · t · ds

Se integra NUMÉRICAMENTE (ω no es lineal a lo largo de un tramo recto: es
cuadrática, integral de una tasa que varía linealmente). Por eso, a
diferencia de `geometria_seccion._aporte_segmento` (fórmulas exactas para
A/Ix/Iy/Ixy sobre tramos rectos), acá los TRAMOS RECTOS se subdividen en
muchos segmentos cortos (`_N_SUBDIV_RECTO`) antes de integrar; dentro de
cada segmento corto, ω y x (o y) se tratan como lineales y se integra su
producto con la misma fórmula exacta de producto de lineales que ya usa
`_aporte_segmento` para Ixy. El error de esta aproximación tiende a cero
al aumentar la subdivisión (se verifica por convergencia en los tests).

Validación (`tests/test_torsion_seccion.py`): al no existir un "Ejemplos de
Aplicación CIRSOC-303" (ver memoria del proyecto), este motor se valida
contra dos resultados de LIBRO DE TEXTO independientes (no derivados con
este mismo método): (1) perfil doble T doblemente simétrico: x0=y0=0 (exacto,
por simetría) y Cw=Iy·h²/4 (h=distancia entre baricentros de alas, fórmula
clásica de Timoshenko/Vlasov); (2) canal SIN labio (perfil U de pared
delgada, espesor uniforme): distancia centro de corte-alma
e = 3b²/(6b+h) (fórmula clásica de Timoshenko, b=proyección del ala desde
el eje del alma, h=altura entre ejes de alas) — ambos ajenos al método de
coordenada sectorial usado acá, sirven de verificación cruzada real.

ro (radio de giro polar respecto del centro de corte) y su uso en C.3.1.2.1
se calculan en `verif_ltb.py`, no acá — este módulo solo entrega x0, y0, Cw.
"""

from __future__ import annotations
from dataclasses import dataclass

from .dominio import PerfilCZ, PropiedadesBrutas
from .geometria_seccion import (
    tramos_perfil, propiedades_brutas,
    tramos_espalda_espalda, propiedades_brutas_espalda_espalda,
)

# Subdivisiones por tramo RECTO (alma, alas, labios) para la integración
# numérica de las integrales sectoriales. Los arcos de esquina ya vienen
# finamente subdivididos por `tramos_perfil` (_SUBDIVISIONES_ESQUINA=48) y
# se usan tal cual. 60 es más que suficiente: la convergencia se verifica
# en los tests (duplicar este valor cambia Cw/x0/y0 en < 1e-4 relativo).
_N_SUBDIV_RECTO = 60


@dataclass(frozen=True)
class PropiedadesTorsion:
    """
    x0, y0 : coordenadas del centro de corte relativas al BARICENTRO, en
             los mismos ejes x,y baricéntricos de `PropiedadesBrutas` (cm).
             NO son necesariamente los "ejes principales" del reglamento
             (que solo coinciden con x,y cuando Ixy=0, el caso de la C) —
             ver nota de uso en `verif_ltb.py` sobre cómo se combinan con
             las inercias principales para armar `ro` sin depender de esa
             distinción (el proyecto solo necesita la DISTANCIA centro de
             corte-baricentro, no su orientación, ver ese módulo).
    Cw     : constante de alabeo, cm6.
    """
    x0: float
    y0: float
    Cw: float


def _subdividir_recto(p1: tuple[float, float], p2: tuple[float, float], n: int) -> list[tuple[float, float]]:
    """Devuelve n+1 puntos equiespaciados de p1 a p2 (incluye ambos extremos)."""
    x1, y1 = p1
    x2, y2 = p2
    return [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(n + 1)]


def _puntos_finos(tramos: dict[str, list[tuple[float, float]]], n_subdiv: int = _N_SUBDIV_RECTO) -> list[tuple[float, float]]:
    """
    Concatena todos los tramos en una única polilínea fina: los tramos
    RECTOS (2 puntos) se subdividen en `n_subdiv` segmentos; los
    arcos (ya poligonales) se usan tal cual.
    """
    puntos: list[tuple[float, float]] = []
    for pts in tramos.values():
        sub = _subdividir_recto(pts[0], pts[-1], n_subdiv) if len(pts) == 2 else pts
        if puntos and puntos[-1] == sub[0]:
            puntos.extend(sub[1:])
        else:
            puntos.extend(sub)
    return puntos


def _producto_lineal(f1: float, f2: float, g1: float, g2: float, L: float) -> float:
    """
    ∫ f(s)·g(s) ds sobre [0,L], con f y g LINEALES entre sus valores en los
    extremos (f1,f2 y g1,g2). Fórmula exacta estándar (la misma que usa
    `geometria_seccion._aporte_segmento` para el término Ixy):
        ∫f·g ds = L·(2f1g1 + f1g2 + f2g1 + 2f2g2)/6
    """
    return L * (2 * f1 * g1 + f1 * g2 + f2 * g1 + 2 * f2 * g2) / 6.0


def _omega_acumulado(puntos: list[tuple[float, float]], polo: tuple[float, float]) -> list[float]:
    """
    ω(s) acumulada respecto de `polo`, con origen ω=0 en puntos[0]. Para un
    tramo recto de polo a p1 y p2, el incremento exacto de área sectorial
    barrida es el producto vectorial (p1-polo)×(p2-polo) (deducción en el
    docstring del módulo): Δω = (x1-a)(y2-b) - (x2-a)(y1-b).
    """
    a, b = polo
    omega = [0.0]
    for (x1, y1), (x2, y2) in zip(puntos[:-1], puntos[1:]):
        domega = (x1 - a) * (y2 - b) - (x2 - a) * (y1 - b)
        omega.append(omega[-1] + domega)
    return omega


def _centro_corte(
    puntos: list[tuple[float, float]], t: float,
    xg: float, yg: float, Ix: float, Iy: float, Ixy: float,
) -> tuple[float, float]:
    """
    Centro de corte (xs,ys) relativo al baricentro.

    Deducción (coordenadas x,y ya baricéntricas: x'=x-xg, y'=y-yg):
    sea ω0(s) la coordenada sectorial respecto del baricentro (polo=(0,0)
    en coords baricéntricas), con origen arbitrario en s=0. Trasladar el
    polo del baricentro a un punto (xs,ys) cambia ω como:
        ω_{xs,ys}(s) = ω0(s) - xs·(y'(s)-y'(0)) + ys·(x'(s)-x'(0))
    Las condiciones de Vlasov ∫ω_{xs,ys}·x'·t·ds=0 y ∫ω_{xs,ys}·y'·t·ds=0,
    usando que x',y' son baricéntricas (∫x't ds=∫y't ds=0), se reducen al
    sistema lineal:
        Ixy·xs - Iy·ys = Iω0x        donde Iω0x=∫ω0·x'·t·ds
        Ix·xs  - Ixy·ys = Iω0y       donde Iω0y=∫ω0·y'·t·ds
    con solución (Cramer, D=Ix·Iy-Ixy²):
        xs = (Iy·Iω0y - Ixy·Iω0x) / D
        ys = (Ixy·Iω0y - Ix·Iω0x) / D
    (Invariante ante el origen s=0 elegido: un cambio de origen solo suma
    una constante a ω0, que se anula en las integrales porque x',y' son
    baricéntricas — ∫x't ds=0.)
    """
    puntos_c = [(x - xg, y - yg) for x, y in puntos]
    omega0 = _omega_acumulado(puntos_c, (0.0, 0.0))

    Iw0x = Iw0y = 0.0
    for i in range(len(puntos_c) - 1):
        x1, y1 = puntos_c[i]
        x2, y2 = puntos_c[i + 1]
        w1, w2 = omega0[i], omega0[i + 1]
        L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if L == 0.0:
            continue
        Iw0x += t * _producto_lineal(w1, w2, x1, x2, L)
        Iw0y += t * _producto_lineal(w1, w2, y1, y2, L)

    D = Ix * Iy - Ixy ** 2
    xs = (Iy * Iw0y - Ixy * Iw0x) / D
    ys = (Ixy * Iw0y - Ix * Iw0x) / D
    return xs, ys


def _constante_alabeo(
    puntos: list[tuple[float, float]], t: float,
    xg: float, yg: float, xs: float, ys: float,
) -> float:
    """
    Cw = ∫ωn²·t·ds, con ωn la coordenada sectorial "principal": calculada
    respecto del centro de corte (xs,ys, relativo al baricentro) y
    normalizada restando su promedio ponderado por longitud, para que
    ∫ωn·t·ds=0 (tercera condición de Vlasov — fija la constante aditiva
    arbitraria de origen s=0, sin la cual Cw quedaría mal definido).
    """
    polo = (xg + xs, yg + ys)
    omega_s = _omega_acumulado(puntos, polo)

    # Promedio de ω ponderado por longitud (t es constante en toda la
    # sección -> se simplifica el peso t·ds a ds, i.e. longitud).
    L_total = 0.0
    suma_L_omega_prom = 0.0
    for i in range(len(puntos) - 1):
        x1, y1 = puntos[i]
        x2, y2 = puntos[i + 1]
        L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        L_total += L
        suma_L_omega_prom += L * (omega_s[i] + omega_s[i + 1]) / 2.0
    omega_prom = suma_L_omega_prom / L_total if L_total else 0.0

    omega_n = [w - omega_prom for w in omega_s]

    Cw = 0.0
    for i in range(len(puntos) - 1):
        x1, y1 = puntos[i]
        x2, y2 = puntos[i + 1]
        w1, w2 = omega_n[i], omega_n[i + 1]
        L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if L == 0.0:
            continue
        Cw += t * _producto_lineal(w1, w2, w1, w2, L)
    return Cw


def propiedades_torsion_desde_segmentos(
    puntos: list[tuple[float, float]], t: float, bruta: PropiedadesBrutas,
) -> PropiedadesTorsion:
    """
    Versión genérica (recibe una polilínea ya construida, no un `PerfilCZ`)
    — la usan los tests para validar contra formas de libro de texto
    (doble T, canal sin labio) que no son perfiles C/Z del proyecto.
    `puntos`: nodos consecutivos de la línea media (polilínea continua).
    """
    xs, ys = _centro_corte(puntos, t, bruta.xg, bruta.yg, bruta.Ix, bruta.Iy, bruta.Ixy)
    Cw = _constante_alabeo(puntos, t, bruta.xg, bruta.yg, xs, ys)
    return PropiedadesTorsion(x0=xs, y0=ys, Cw=Cw)


def _clave_nodo(p: tuple[float, float]) -> tuple[float, float]:
    """Clave de identidad de un nodo con tolerancia numérica (7 decimales:
    suficiente para distinguir nodos distintos y para que puntos que deben
    coincidir EXACTAMENTE por construcción geométrica —p.ej. el alma de
    ambos canales de una sección espalda-con-espalda con separación 0—
    caigan en la misma clave)."""
    return (round(p[0], 7), round(p[1], 7))


def _omega_por_grafo(
    segmentos: list[tuple[tuple[float, float], tuple[float, float]]],
    polo: tuple[float, float],
    tol_ciclo: float = 1e-6,
) -> dict[tuple[float, float], float]:
    """
    Coordenada sectorial ω respecto de `polo`, calculada sobre un GRAFO de
    segmentos que NO necesariamente forman una única polilínea secuencial
    (a diferencia de `_omega_acumulado`) — necesario para secciones
    armadas ABIERTAS (p.ej. espalda-con-espalda), donde el punto de unión
    de dos canales genera una bifurcación en la línea media (más de 2
    tramos concurren en un mismo nodo).

    ω sigue bien definida porque, mientras el grafo sea un ÁRBOL (sección
    ABIERTA, sin celdas cerradas), el camino entre la raíz y cualquier nodo
    es único, así que ω(nodo) = Σ Δω a lo largo de ESE camino, sin
    ambigüedad. Se calcula recorriendo el grafo (DFS) desde un nodo raíz
    arbitrario, acumulando ω por nodo.

    Si dos tramos DISTINTOS conectan el mismo par de nodos (p.ej. las almas
    superpuestas de dos canales en contacto directo, separacion_almas=0):
    no es un problema, ambos caminos dan el mismo Δω por construcción
    geométrica (mismos extremos) — se verifica y se usa como redundancia,
    no como incógnita nueva.

    Si en cambio el grafo tiene un CICLO REAL (un camino alternativo entre
    dos nodos con Δω acumulado DISTINTO): es una sección con celda cerrada
    (p.ej. tipo tubo) — el método de Vlasov de sección abierta no aplica
    ahí (haría falta la fórmula de Bredt, no implementada) y se lanza
    ValueError en vez de devolver un resultado silenciosamente incorrecto.
    """
    a, b = polo
    adyacencia: dict[tuple[float, float], list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]]] = {}
    for p1, p2 in segmentos:
        k1, k2 = _clave_nodo(p1), _clave_nodo(p2)
        adyacencia.setdefault(k1, []).append((k2, p1, p2))
        adyacencia.setdefault(k2, []).append((k1, p2, p1))

    raiz = _clave_nodo(segmentos[0][0])
    omega: dict[tuple[float, float], float] = {raiz: 0.0}
    pila = [raiz]
    while pila:
        actual = pila.pop()
        for vecino, p_desde, p_hasta in adyacencia[actual]:
            x1, y1 = p_desde
            x2, y2 = p_hasta
            domega = (x1 - a) * (y2 - b) - (x2 - a) * (y1 - b)
            esperado = omega[actual] + domega
            if vecino not in omega:
                omega[vecino] = esperado
                pila.append(vecino)
            elif abs(esperado - omega[vecino]) > tol_ciclo * max(1.0, abs(esperado), abs(omega[vecino])):
                raise ValueError(
                    "La línea media forma un CICLO cerrado (sección con celda "
                    "hueca, p.ej. tipo tubo): el método de Vlasov de sección "
                    "ABIERTA no es aplicable ahí; hace falta la fórmula de "
                    "Bredt para J y un tratamiento multicelular de Cw, no "
                    "implementados en este módulo."
                )
    return omega


def _centro_corte_grafo(
    segmentos: list[tuple[tuple[float, float], tuple[float, float]]], t: float,
    xg: float, yg: float, Ix: float, Iy: float, Ixy: float,
) -> tuple[float, float]:
    """Generalización de `_centro_corte` a un grafo de segmentos (ver
    `_omega_por_grafo`); misma deducción y fórmulas, solo cambia cómo se
    obtiene ω por nodo."""
    segmentos_c = [((x1 - xg, y1 - yg), (x2 - xg, y2 - yg)) for (x1, y1), (x2, y2) in segmentos]
    omega0 = _omega_por_grafo(segmentos_c, (0.0, 0.0))

    Iw0x = Iw0y = 0.0
    for (x1, y1), (x2, y2) in segmentos_c:
        w1 = omega0[_clave_nodo((x1, y1))]
        w2 = omega0[_clave_nodo((x2, y2))]
        L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if L == 0.0:
            continue
        Iw0x += t * _producto_lineal(w1, w2, x1, x2, L)
        Iw0y += t * _producto_lineal(w1, w2, y1, y2, L)

    D = Ix * Iy - Ixy ** 2
    xs = (Iy * Iw0y - Ixy * Iw0x) / D
    ys = (Ixy * Iw0y - Ix * Iw0x) / D
    return xs, ys


def _constante_alabeo_grafo(
    segmentos: list[tuple[tuple[float, float], tuple[float, float]]], t: float,
    xg: float, yg: float, xs: float, ys: float,
) -> float:
    """Generalización de `_constante_alabeo` a un grafo de segmentos (ver
    `_omega_por_grafo`); misma deducción y fórmulas, solo cambia cómo se
    obtiene ω por nodo."""
    polo = (xg + xs, yg + ys)
    omega_s = _omega_por_grafo(segmentos, polo)

    L_total = 0.0
    suma_L_omega_prom = 0.0
    for p1, p2 in segmentos:
        w1 = omega_s[_clave_nodo(p1)]
        w2 = omega_s[_clave_nodo(p2)]
        L = ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5
        L_total += L
        suma_L_omega_prom += L * (w1 + w2) / 2.0
    omega_prom = suma_L_omega_prom / L_total if L_total else 0.0

    Cw = 0.0
    for p1, p2 in segmentos:
        w1 = omega_s[_clave_nodo(p1)] - omega_prom
        w2 = omega_s[_clave_nodo(p2)] - omega_prom
        L = ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5
        if L == 0.0:
            continue
        Cw += t * _producto_lineal(w1, w2, w1, w2, L)
    return Cw


def propiedades_torsion_desde_grafo(
    segmentos: list[tuple[tuple[float, float], tuple[float, float]]],
    t: float, bruta: PropiedadesBrutas,
) -> PropiedadesTorsion:
    """
    Generaliza `propiedades_torsion_desde_segmentos` a un GRAFO de
    segmentos que no necesariamente forman una única polilínea secuencial
    (ver `_omega_por_grafo`) — usada para secciones armadas ABIERTAS
    (p.ej. espalda-con-espalda, ver `propiedades_torsion_espalda_espalda`).
    Lanza ValueError si `segmentos` contiene un ciclo cerrado real (sección
    con celda hueca, p.ej. tipo tubo) — ese caso requiere la fórmula de
    Bredt, no soportada por este método de sección abierta.
    """
    xs, ys = _centro_corte_grafo(segmentos, t, bruta.xg, bruta.yg, bruta.Ix, bruta.Iy, bruta.Ixy)
    Cw = _constante_alabeo_grafo(segmentos, t, bruta.xg, bruta.yg, xs, ys)
    return PropiedadesTorsion(x0=xs, y0=ys, Cw=Cw)


def propiedades_torsion_espalda_espalda(
    perfil: PerfilCZ, separacion_almas: float = 0.0, n_subdiv: int = _N_SUBDIV_RECTO,
) -> PropiedadesTorsion:
    """
    Centro de corte y Cw de la sección ARMADA "espalda con espalda" (dos
    perfiles idénticos a `perfil`, unidos alma con alma — ver
    `geometria_seccion.tramos_espalda_espalda`). Por ser una sección
    doblemente simétrica, el resultado debería dar x0≈y0≈0 (el centro de
    corte coincide con el baricentro por simetría) — se calcula igual por
    el método general en vez de asumirlo, así sirve como verificación
    cruzada de la propia implementación (ver tests).

    NOTA DE INGENIERÍA (`separacion_almas > 0`): con las almas en contacto
    directo (caso default, típico) ambas quedan superpuestas en toda su
    altura y el grafo de línea media queda naturalmente conectado. Con
    separación > 0 (planchuela/separador intermedio, caso menos común) los
    dos canales quedan geométricamente disjuntos; para poder calcular ω
    (que requiere un único grafo conexo) se agrega acá un segmento
    "puente" a media altura del alma, uniendo ambos canales como si el
    separador fuera una conexión RÍGIDA en ese punto — aproximación
    razonable para esta fase, pero a validar contra el detalle constructivo
    real (rigidez del separador y su espaciamiento) si se usa en producción.
    """
    tramos = tramos_espalda_espalda(perfil, separacion_almas)
    tramos_A = {k: v for k, v in tramos.items() if k.startswith("A_")}
    tramos_B = {k: v for k, v in tramos.items() if k.startswith("B_")}
    puntos_A = _puntos_finos(tramos_A, n_subdiv)
    puntos_B = _puntos_finos(tramos_B, n_subdiv)
    segmentos = list(zip(puntos_A[:-1], puntos_A[1:])) + list(zip(puntos_B[:-1], puntos_B[1:]))
    if separacion_almas != 0.0:
        (ax1, ay1), (ax2, ay2) = tramos["A_alma"]
        (bx1, by1), (bx2, by2) = tramos["B_alma"]
        medio_A = ((ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0)
        medio_B = ((bx1 + bx2) / 2.0, (by1 + by2) / 2.0)
        segmentos.append((medio_A, medio_B))
    bruta = propiedades_brutas_espalda_espalda(perfil, separacion_almas)
    return propiedades_torsion_desde_grafo(segmentos, perfil.t, bruta)


def propiedades_torsion_tubo(perfil: PerfilCZ) -> PropiedadesTorsion:
    """
    Centro de corte y Cw de la sección ARMADA "tubo" (celda CERRADA, dos
    perfiles C enfrentados por las alas — ver `geometria_seccion.tramos_tubo`).

    A diferencia de `propiedades_torsion_espalda_espalda` (sección ABIERTA,
    método sectorial de Vlasov — `propiedades_torsion_desde_grafo`, que
    además explícitamente RECHAZA un grafo con ciclo cerrado), acá NO se usa
    ese método: no corresponde a una celda cerrada. En su lugar, se explotan
    dos resultados estándar de perfiles de pared delgada CERRADOS:

      1. Centro de corte = baricentro EXACTO (x0=y0=0): la sección tiene DOS
         ejes de simetría (el propio de cada canal C, y el de la unión
         ala-con-ala que arma `reflejo_canal_b_tubo`) — doblemente
         simétrica, el centro de corte coincide con el baricentro sin
         necesidad de calcularlo (geométricamente exacto, no una
         aproximación).
      2. Cw ≈ 0: una sección cerrada de pared delgada resiste el momento
         torsor casi enteramente por torsión UNIFORME (Saint-Venant, ver
         `geometria_seccion.propiedades_brutas_tubo`, J de Bredt, mucho
         mayor que en sección abierta) — la torsión NO uniforme (alabeo)
         es un efecto de segundo orden que se desprecia, aproximación
         estándar en diseño de perfiles conformados en frío para secciones
         cerradas (consistente con que estas secciones, por su enorme GJ,
         no gobiernan por pandeo lateral-torsional — ver
         `verif_ltb._ADVERTENCIA_TUBO`).
    """
    return PropiedadesTorsion(x0=0.0, y0=0.0, Cw=0.0)


def propiedades_torsion(perfil: PerfilCZ, n_subdiv: int = _N_SUBDIV_RECTO) -> PropiedadesTorsion:
    """
    Centro de corte y Cw de la sección BRUTA de un perfil C/Z del proyecto.
    `n_subdiv`: subdivisiones por tramo recto (expuesto solo para el test
    de convergencia; el valor por defecto es el que usa el resto del
    proyecto).
    """
    tramos = tramos_perfil(perfil)
    puntos = _puntos_finos(tramos, n_subdiv)
    bruta = propiedades_brutas(perfil)
    return propiedades_torsion_desde_segmentos(puntos, perfil.t, bruta)
