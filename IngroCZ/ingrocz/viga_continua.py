"""
Viga continua por el método de rigidez, con inercia (EI) variable por elemento.

Hace falta un motor matricial, y no coeficientes de tabla, porque los solapes de una
correa continua y los vanos intermedios de otro espesor cambian el EI a lo largo de la
viga.

Alcance: elemento viga 2D de Euler-Bernoulli (2 nodos, 4 GDL: v1, θ1, v2, θ2), EI y
carga constantes dentro de cada elemento. Las tillas son apoyo solo en el plano DÉBIL
(el de la cubierta, `apoyos_en_tillas=True`); en el fuerte solo definen la longitud no
arriostrada para pandeo lateral-torsional.

Convención de signos:
  - Eje x: a lo largo de la correa. Eje y local: el sentido de la carga `q`.
  - Reacciones y M: q > 0 da reacciones > 0 y M > 0 en el tramo (tracciona la fibra
    opuesta a la carga).
  - Desplazamiento `v`: sale con signo OPUESTO a `q`. Para la flecha física usar abs(v).

La matriz de rigidez depende solo de la geometría, así que todas las combinaciones de
carga de una correa se resuelven con una sola factorización (`resolver_casos`).

Validado en tests/test_viga_continua.py contra soluciones cerradas: tramo simple con EI
constante y variable (M = qL²/8, flecha = 5qL⁴/384EI) y dos tramos iguales (M en el apoyo
central = qL²/8, reacción central = 1,25qL).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .dominio import GeometriaPortico
from .zonas import x_tillas

MUESTRAS_POR_LUZ = 100       # intervalos por luz en los diagramas
_MUESTRAS_MINIMAS = 40       # intervalos de un elemento corto (entre tillas o de un solape)


# ---------------------------------------------------------------------------
#  Malla: nodos, elementos y apoyos
# ---------------------------------------------------------------------------
@dataclass
class ElementoViga:
    """Tramo entre los nodos `nodo_i` y `nodo_j` (índices en `MallaViga.x_nodos`), con
    `EI` [kN·m²] y carga uniforme `q` [kN/m] propios. `intervalos`: cantidad de tramos
    iguales con que se muestrean sus diagramas."""
    nodo_i: int
    nodo_j: int
    EI: float
    q: float = 0.0
    intervalos: int = MUESTRAS_POR_LUZ


@dataclass
class Apoyo:
    """Apoyo en un nodo: simple, o empotramiento si `restringe_giro`. Los apoyos
    intermedios de una correa corrida son simples: la continuidad del giro la da el
    ensamble, no el apoyo."""
    nodo: int
    restringe_giro: bool = False


@dataclass
class MallaViga:
    """Viga a resolver. `x_nodos` [m] creciente; los elementos cubren todo el largo sin
    huecos ni superposición."""
    x_nodos: list[float]
    elementos: list[ElementoViga]
    apoyos: list[Apoyo]

    @property
    def n_nodos(self) -> int:
        return len(self.x_nodos)


@dataclass
class ResultadoVigaContinua:
    """
    Resultado de una viga bajo un estado de carga.

    v, theta   : desplazamiento [m] y giro [rad] en cada nodo (orden de `x_nodos`).
    reacciones : reacción de cada apoyo [kN], en el orden de `MallaViga.apoyos`.
    x, M, V    : diagramas de momento [kN·m] y corte [kN] en toda la viga. En cada nodo
                 interior hay dos puntos con el mismo `x`, uno por elemento (ahí el corte
                 salta si hay un apoyo).
    v_diag     : desplazamiento [m] en los mismos puntos `x`; es la solución exacta del
                 elemento, no una interpolación entre nodos.
    """
    v: np.ndarray
    theta: np.ndarray
    reacciones: np.ndarray
    x: np.ndarray
    M: np.ndarray
    V: np.ndarray
    v_diag: np.ndarray


# ---------------------------------------------------------------------------
#  Elemento
# ---------------------------------------------------------------------------
def matriz_rigidez_elemento(L: float, EI: float) -> np.ndarray:
    """Matriz de rigidez 4x4 (GDL: v1, θ1, v2, θ2)."""
    L2, L3 = L ** 2, L ** 3
    return (EI / L3) * np.array([
        [12.0,   6 * L,  -12.0,   6 * L],
        [6 * L,  4 * L2, -6 * L,  2 * L2],
        [-12.0, -6 * L,   12.0,  -6 * L],
        [6 * L,  2 * L2, -6 * L,  4 * L2],
    ])


def _empotramiento_unitario(L: float) -> np.ndarray:
    """Fuerzas nodales de empotramiento perfecto para q = 1: [L/2, L²/12, L/2, -L²/12]."""
    return np.array([L / 2.0, L ** 2 / 12.0, L / 2.0, -L ** 2 / 12.0])


def _forma_hermite(xi: np.ndarray, L: float) -> np.ndarray:
    """Funciones de forma cúbicas N1..N4 en `xi` (4, len(xi))."""
    t = xi / L
    return np.stack([
        1 - 3 * t ** 2 + 2 * t ** 3,
        L * (t - 2 * t ** 2 + t ** 3),
        3 * t ** 2 - 2 * t ** 3,
        L * (-t ** 2 + t ** 3),
    ])


# ---------------------------------------------------------------------------
#  Resolución
# ---------------------------------------------------------------------------
def resolver_casos(malla: MallaViga, q: np.ndarray) -> list[ResultadoVigaContinua]:
    """
    Resuelve la malla para varios estados de carga. `q` [kN/m]: una fila por estado y
    una columna por elemento (reemplaza a `ElementoViga.q`).
    """
    q = np.asarray(q, dtype=float)
    ndof = 2 * malla.n_nodos
    K = np.zeros((ndof, ndof))
    F_empotrado = np.zeros((len(q), ndof))
    partes = []         # (elemento, longitud, GDL, matriz, empotramiento unitario)
    for i, e in enumerate(malla.elementos):
        L = malla.x_nodos[e.nodo_j] - malla.x_nodos[e.nodo_i]
        if L <= 0:
            raise ValueError("elemento con longitud no positiva: revisar x_nodos/orden de nodos")
        ke, fe = matriz_rigidez_elemento(L, e.EI), _empotramiento_unitario(L)
        gdl = np.array([2 * e.nodo_i, 2 * e.nodo_i + 1, 2 * e.nodo_j, 2 * e.nodo_j + 1])
        K[np.ix_(gdl, gdl)] += ke
        F_empotrado[:, gdl] += q[:, i:i + 1] * fe
        partes.append((e, L, gdl, ke, fe))

    restringidos = {2 * a.nodo for a in malla.apoyos} | {2 * a.nodo + 1 for a in malla.apoyos if a.restringe_giro}
    libres = np.array([g for g in range(ndof) if g not in restringidos], dtype=int)
    d = np.zeros((len(q), ndof))
    if libres.size:
        try:
            d[:, libres] = np.linalg.solve(K[np.ix_(libres, libres)], -F_empotrado[:, libres].T).T
        except np.linalg.LinAlgError as exc:
            raise ValueError(
                "No se pudo resolver la viga continua: la matriz de rigidez es singular "
                "(mecanismo o geometría inválida — revisar apoyos y elementos)."
            ) from exc
    reacciones = (d @ K + F_empotrado)[:, [2 * a.nodo for a in malla.apoyos]]

    x, M, V, v = [], [], [], []
    for i, (e, L, gdl, ke, fe) in enumerate(partes):
        xi = np.linspace(0.0, L, e.intervalos + 1)
        qe, de = q[:, i:i + 1], d[:, gdl]
        extremos = de @ ke + qe * fe
        V1, M1 = extremos[:, :1], extremos[:, 1:2]       # sobre el elemento, en su nodo inicial
        x.append(malla.x_nodos[e.nodo_i] + xi)
        V.append(V1 - qe * xi)
        M.append(-M1 + V1 * xi - qe * xi ** 2 / 2.0)
        # Hermite con los desplazamientos nodales + tramo biempotrado bajo q
        v.append(de @ _forma_hermite(xi, L) - qe * (xi ** 2 * (L - xi) ** 2 / (24.0 * e.EI)))
    x_todo = np.concatenate(x)
    M_todo, V_todo, v_todo = (np.concatenate(a, axis=1) for a in (M, V, v))
    return [ResultadoVigaContinua(v=d[c, 0::2], theta=d[c, 1::2], reacciones=reacciones[c],
                                  x=x_todo, M=M_todo[c], V=V_todo[c], v_diag=v_todo[c])
            for c in range(len(q))]


def resolver_viga_continua(malla: MallaViga) -> ResultadoVigaContinua:
    """Resuelve la malla con la carga `q` de cada elemento."""
    return resolver_casos(malla, np.array([[e.q for e in malla.elementos]]))[0]


# ---------------------------------------------------------------------------
#  Malla de la correa a partir de GeometriaPortico
# ---------------------------------------------------------------------------
def construir_malla_correa(geo: GeometriaPortico, EI_normal: float, EI_solape: float,
                            q: float = 0.0, EI_intermedio: float | None = None,
                            apoyos_en_tillas: bool = False) -> MallaViga:
    """
    Malla de una correa simple o continua, con carga uniforme `q` [kN/m].

    - `EI_normal`: rigidez de los vanos EXTREMOS (el primero y el último).
      `EI_intermedio`: la de los demás (`None` = la misma). Con 2 luces o menos no hay
      vanos intermedios.
    - Cada `Solape` de `geo.solapes` lleva `EI_solape` en su longitud: mitad hacia cada
      luz vecina, o toda hacia la única luz si está en un apoyo extremo.
    - `apoyos_en_tillas` (plano DÉBIL): un apoyo más en cada tilla. Van DESPUÉS de los de
      pórtico, así que `reacciones[0..n_apoyos-1]` son siempre las de los pórticos.

    La viga se corta en las tillas en los DOS planos, sean o no apoyo: así los diagramas
    del plano fuerte y del débil tienen los mismos puntos `x` y la interacción biaxial
    puede combinarlos punto a punto.
    """
    L = geo.separacion_porticos
    n = geo.n_luces
    EI_intermedio = EI_normal if EI_intermedio is None else EI_intermedio
    solape = {s.apoyo_id: s.longitud for s in geo.solapes}
    tillas = x_tillas(geo)

    tramos: list[tuple[float, float, float]] = []       # (x inicial, x final, EI)
    for luz in range(n):
        x_ini, x_fin = luz * L, (luz + 1) * L
        izq = solape.get(luz, 0.0) / (1.0 if luz == 0 else 2.0)
        der = solape.get(luz + 1, 0.0) / (1.0 if luz + 1 == n else 2.0)
        if izq + der > L:
            raise ValueError(
                f"Los solapes de los apoyos {luz + 1} y {luz + 2} no entran en la luz: suman "
                f"{izq + der:.2f} m y la luz es de {L:.2f} m. Reducí la longitud de solape.")
        EI_vano = EI_normal if luz in (0, n - 1) else EI_intermedio
        cortes = sorted({round(c, 9) for c in (x_ini, x_ini + izq, x_fin - der, x_fin)}
                        | {c for c in tillas if x_ini < c < x_fin})
        for xa, xb in zip(cortes, cortes[1:]):
            en_solape = xb <= x_ini + izq + 1e-9 or xa >= x_fin - der - 1e-9
            tramos.append((xa, xb, EI_solape if en_solape else EI_vano))

    x_nodos = [tramos[0][0]] + [xb for _, xb, _ in tramos]
    elementos = [
        ElementoViga(i, i + 1, EI, q,
                     intervalos=max(_MUESTRAS_MINIMAS, math.ceil(MUESTRAS_POR_LUZ * (xb - xa) / L - 1e-9)))
        for i, (xa, xb, EI) in enumerate(tramos)]
    indice = {x: i for i, x in enumerate(x_nodos)}
    apoyos = [Apoyo(indice[round(a * L, 9)]) for a in range(geo.n_apoyos)]
    if apoyos_en_tillas:
        apoyos += [Apoyo(indice[x]) for x in tillas]
    return MallaViga(x_nodos=x_nodos, elementos=elementos, apoyos=apoyos)
