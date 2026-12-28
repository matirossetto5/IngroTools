"""
Propiedades de TORSIÓN de la sección BRUTA: centro de corte (x0, y0) y constante
de alabeo (Cw), necesarias para el pandeo lateral-torsional (CIRSOC 303 art.
C.3.1.2.1).

MÉTODO — coordenada sectorial (teoría de Vlasov para secciones abiertas de pared
delgada):

  1. Coordenada sectorial ω respecto de un polo P, recorriendo la línea media
     desde un origen arbitrario:
         ω_P(s) = ∫_0^s [(x-xP)·dy - (y-yP)·dx]
     (el doble del área barrida por el radio vector polo->punto). Sobre un tramo
     RECTO la tasa (x-xP)·dy/ds - (y-yP)·dx/ds es la distancia del polo a la
     recta: constante. Es decir, ω es LINEAL en cada tramo recto y todas las
     integrales de producto de abajo son exactas sin subdividirlo.

  2. El centro de corte (xs,ys) es el polo para el cual ∫ω·x·t·ds = 0 y
     ∫ω·y·t·ds = 0. Con x', y' baricéntricas y ω0 la coordenada respecto del
     baricentro, trasladar el polo cambia ω en
         ω_{xs,ys}(s) = ω0(s) - xs·(y'(s)-y'(0)) + ys·(x'(s)-x'(0))
     y las dos condiciones se reducen al sistema lineal (Iω0x=∫ω0·x'·t·ds,
     Iω0y=∫ω0·y'·t·ds, D=Ix·Iy-Ixy²):
         xs = (Iy·Iω0y - Ixy·Iω0x) / D
         ys = (Ixy·Iω0y - Ix·Iω0x) / D
     El origen elegido no influye: solo suma una constante a ω0, que se anula
     porque ∫x'·t·ds = ∫y'·t·ds = 0.

  3. Con ω respecto del centro de corte, menos su promedio ponderado por longitud
     (tercera condición de Vlasov, ∫ωn·t·ds = 0):
         Cw = ∫ ωn² · t · ds

La línea media se trata como un GRAFO de segmentos y no como una polilínea: en una
sección armada espalda con espalda, de la unión de las dos almas salen más de dos
tramos.

El TUBO es una celda CERRADA y no lleva este método: por su doble simetría el
centro de corte coincide exactamente con el baricentro, y resiste la torsión casi
enteramente por torsión uniforme (J de Bredt, `geometria_seccion`), con lo que el
alabeo se desprecia (Cw = 0), aproximación usual en perfiles cerrados de chapa
conformada en frío.

Los tests validan contra resultados de libro independientes de este método: ángulo
(centro de corte en el vértice, Cw = 0) y canal sin labio (Timoshenko,
e = 3b²/(6b+h)).

El radio de giro polar ro y su uso en C.3.1.2.1 están en `verif_ltb.py`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .dominio import ConfiguracionArmado, PerfilCZ, PropiedadesBrutas, TipoArmado
from .geometria_seccion import (
    Punto,
    Segmento,
    polilineas_seccion,
    propiedades_brutas,
    reflejo_segundo_perfil,
    segmentos_de,
    tramos_perfil,
)


@dataclass(frozen=True)
class PropiedadesTorsion:
    """
    x0, y0 : centro de corte relativo al BARICENTRO, en los ejes baricéntricos de
             `PropiedadesBrutas` [cm]. No son los ejes principales salvo que
             Ixy = 0 (el caso de la C): ver `verif_ltb.ro_centro_corte`.
    Cw     : constante de alabeo [cm⁶].
    """
    x0: float
    y0: float
    Cw: float


def _producto_lineal(f1: float, f2: float, g1: float, g2: float, L: float) -> float:
    """∫ f(s)·g(s) ds sobre [0,L], con f y g LINEALES entre sus valores extremos:
    L·(2f1g1 + f1g2 + f2g1 + 2f2g2)/6 (exacta)."""
    return L * (2 * f1 * g1 + f1 * g2 + f2 * g1 + 2 * f2 * g2) / 6.0


def _clave_nodo(p: Punto) -> Punto:
    """Identidad de un nodo con tolerancia numérica: los puntos que coinciden por
    construcción geométrica (las dos almas en contacto) caen en la misma clave."""
    return (round(p[0], 7), round(p[1], 7))


def _omega_por_nodo(segmentos: list[Segmento], polo: Punto, tol_ciclo: float = 1e-6) -> dict[Punto, float]:
    """
    ω respecto de `polo` en cada nodo del grafo de `segmentos`, con ω = 0 en el
    primero. En una sección ABIERTA el camino entre dos nodos es único y ω queda
    bien definida; dos tramos superpuestos (almas en contacto) dan el mismo Δω.

    `ValueError` si el grafo tiene un ciclo real (celda cerrada: el método no
    aplica) o si la sección tiene partes sueltas.
    """
    a, b = polo
    vecinos: dict[Punto, list[tuple[Punto, float]]] = {}
    for (x1, y1), (x2, y2) in segmentos:
        delta = (x1 - a) * (y2 - b) - (x2 - a) * (y1 - b)
        k1, k2 = _clave_nodo((x1, y1)), _clave_nodo((x2, y2))
        vecinos.setdefault(k1, []).append((k2, delta))
        vecinos.setdefault(k2, []).append((k1, -delta))

    raiz = _clave_nodo(segmentos[0][0])
    omega = {raiz: 0.0}
    pila = [raiz]
    while pila:
        actual = pila.pop()
        for vecino, delta in vecinos[actual]:
            esperado = omega[actual] + delta
            if vecino not in omega:
                omega[vecino] = esperado
                pila.append(vecino)
            elif abs(esperado - omega[vecino]) > tol_ciclo * max(1.0, abs(esperado), abs(omega[vecino])):
                raise ValueError(
                    "La línea media forma una celda cerrada: la coordenada sectorial de sección abierta no "
                    "aplica (corresponde J de Bredt y Cw = 0, ver el armado TUBO).")
    if len(omega) != len(vecinos):
        raise ValueError("La sección tiene partes sueltas: falta el tramo que las une.")
    return omega


def propiedades_torsion_desde_segmentos(segmentos: list[Segmento], t: float,
                                         bruta: PropiedadesBrutas) -> PropiedadesTorsion:
    """Centro de corte y Cw de una sección ABIERTA cualquiera de espesor `t`, dada
    por los segmentos rectos de su línea media (método del encabezado)."""
    segs = [((x1 - bruta.xg, y1 - bruta.yg), (x2 - bruta.xg, y2 - bruta.yg)) for (x1, y1), (x2, y2) in segmentos]
    longitudes = [math.dist(p1, p2) for p1, p2 in segs]
    omega0 = _omega_por_nodo(segs, (0.0, 0.0))
    extremos = [(omega0[_clave_nodo(p1)], omega0[_clave_nodo(p2)]) for p1, p2 in segs]

    Iwx = Iwy = 0.0
    for ((x1, y1), (x2, y2)), (w1, w2), L in zip(segs, extremos, longitudes):
        Iwx += t * _producto_lineal(w1, w2, x1, x2, L)
        Iwy += t * _producto_lineal(w1, w2, y1, y2, L)
    D = bruta.Ix * bruta.Iy - bruta.Ixy ** 2
    xs = (bruta.Iy * Iwy - bruta.Ixy * Iwx) / D
    ys = (bruta.Ixy * Iwy - bruta.Ix * Iwx) / D

    # ω respecto del centro de corte: traslado de polo (paso 2). La constante que falta la quita el promedio.
    extremos = [(w1 - xs * y1 + ys * x1, w2 - xs * y2 + ys * x2)
                for ((x1, y1), (x2, y2)), (w1, w2) in zip(segs, extremos)]
    promedio = sum(L * (w1 + w2) / 2.0 for (w1, w2), L in zip(extremos, longitudes)) / sum(longitudes)
    Cw = t * sum(_producto_lineal(w1 - promedio, w2 - promedio, w1 - promedio, w2 - promedio, L)
                 for (w1, w2), L in zip(extremos, longitudes))
    return PropiedadesTorsion(x0=xs, y0=ys, Cw=Cw)


def _con_separador(perfil: PerfilCZ, armado: ConfiguracionArmado, segmentos: list[Segmento]) -> list[Segmento]:
    """
    Agrega el separador entre las dos almas de una sección espalda con espalda con
    `separacion_almas` > 0: un tramo rígido a media altura que une los dos perfiles
    (sin él la sección queda en dos partes y ω no está definida). Es una
    idealización: supone que el separador transmite la rotación entre perfiles, lo
    que depende de su rigidez y de cada cuánto se coloca.
    """
    reflejar = reflejo_segundo_perfil(perfil, armado)
    alma = tuple(tramos_perfil(perfil)["alma"])
    almas = {alma, tuple(reflejar(p) for p in alma)}
    medios, resultado = [], []
    for p1, p2 in segmentos:
        if (p1, p2) in almas:                      # cada alma se parte en su punto medio
            medio = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
            medios.append(medio)
            resultado += [(p1, medio), (medio, p2)]
        else:
            resultado.append((p1, p2))
    return [*resultado, tuple(medios)]


def propiedades_torsion(perfil: PerfilCZ, armado: ConfiguracionArmado = ConfiguracionArmado(),
                         bruta: PropiedadesBrutas | None = None) -> PropiedadesTorsion:
    """Centro de corte y Cw de la sección BRUTA, simple o armada. `bruta`: sus
    propiedades, si ya están calculadas."""
    if armado.tipo is TipoArmado.TUBO:
        return PropiedadesTorsion(x0=0.0, y0=0.0, Cw=0.0)
    segmentos = segmentos_de(polilineas_seccion(perfil, armado))
    if armado.tipo is TipoArmado.ESPALDA_ESPALDA and armado.separacion_almas:
        segmentos = _con_separador(perfil, armado, segmentos)
    return propiedades_torsion_desde_segmentos(segmentos, perfil.t, bruta or propiedades_brutas(perfil, armado))
