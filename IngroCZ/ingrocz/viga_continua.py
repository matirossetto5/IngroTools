"""
Motor de análisis de viga continua — método MATRICIAL de rigidez, con
inercia (EI) variable por elemento. Decisión tomada en Fase 0 (ver
ARQUITECTURA_FASE0.md, Punto 4): necesaria porque el solape de la correa Z
continua genera zonas de doble espesor (EI distinto) en tramos cortos junto
a cada apoyo, que los coeficientes de tabla (que asumen sección constante)
no pueden representar.

Alcance: elemento viga 2D, flexión en el plano fuerte, EI constante DENTRO
de cada elemento (los tramos de solape se modelan subdividiendo la luz en
más de un elemento). Las tillas son apoyo SOLO en el plano DÉBIL (el de la
cubierta, `apoyos_en_tillas=True` en `construir_malla_correa`): sostienen la
correa en ese plano, pero no en el fuerte (perpendicular a la cubierta),
donde solo definen Lu para pandeo lateral-torsional.

Convención de signos (una sola vez, coherente en todo el módulo):
  - Eje x: a lo largo de la correa.
  - Eje "y local": la MISMA dirección que la carga distribuida `q` que se
    ingresa (p.ej. si `q` son los q_fuerte de la correa con la convención
    de `dominio.py`, +y local = "hacia la cubierta"). `M` (momento) y las
    reacciones salen en esa misma convención (q>0 → M>0 sagging, reacciones>0
    — validado contra soluciones cerradas). El desplazamiento `v` es la
    excepción: por cómo queda armada la formulación de rigidez (cargas
    nodales equivalentes de empotramiento perfecto), `v` sale con signo
    OPUESTO al de `q`. Para la flecha física (verificación de servicio) usar
    `abs(v)`, no su signo. Ver docstring de `ResultadoVigaContinua`.

Método: rigidez directa, elemento de Euler-Bernoulli de 2 nodos (4 GDL:
v1,θ1,v2,θ2), matriz de rigidez y vector de cargas nodales equivalentes
(empotramiento perfecto bajo carga uniforme) — formulación estándar de
elementos finitos de viga (p.ej. Logan, "A First Course in the Finite
Element Method"). Validado en tests/test_viga_continua.py contra:
  (a) viga simplemente apoyada de 1 tramo (solución cerrada M=qL²/8,
      flecha=5qL⁴/384EI, incluso con EI variable por tramos: al ser
      isostática, M(x) NO depende de EI — verificación fuerte del ensamble);
  (b) viga continua de 2 tramos iguales, EI constante (coeficientes de
      tabla clásicos: M en apoyo central = qL²/8, reacción central=1.25qL).
"""

from __future__ import annotations
from dataclasses import dataclass
import numpy as np

from .dominio import GeometriaPortico


# ---------------------------------------------------------------------------
#  MALLA — nodos, elementos, apoyos
# ---------------------------------------------------------------------------
@dataclass
class ElementoViga:
    """
    Tramo de viga entre dos nodos consecutivos, con EI y carga uniforme
    propias (constantes dentro del elemento).

    Atributos:
        nodo_i, nodo_j : índices de nodo (0-based) en `MallaViga.x_nodos`.
        EI             : rigidez flexional del elemento [kN·m²].
        q              : carga uniformemente distribuida sobre el elemento,
                         en la convención +y local del módulo [kN/m].
    """
    nodo_i: int
    nodo_j: int
    EI: float
    q: float = 0.0


@dataclass
class Apoyo:
    """
    Restricción en un nodo.

    Atributos:
        nodo             : índice de nodo restringido.
        restringe_giro   : False = apoyo simple (solo restringe v, deja
                           girar libremente — el caso normal de correa
                           corrida sobre pórticos, incluso en los apoyos
                           internos: la continuidad de giro la impone el
                           ensamble, no el apoyo). True = empotramiento.
    """
    nodo: int
    restringe_giro: bool = False


@dataclass
class MallaViga:
    """
    Malla completa a resolver: posiciones de nodo, elementos y apoyos.

    `x_nodos` debe estar ordenado creciente; los elementos deben cubrir
    todo [x_nodos[0], x_nodos[-1]] sin huecos ni superposición.
    """
    x_nodos: list[float]
    elementos: list[ElementoViga]
    apoyos: list[Apoyo]

    @property
    def n_nodos(self) -> int:
        return len(self.x_nodos)


# ---------------------------------------------------------------------------
#  RESULTADOS
# ---------------------------------------------------------------------------
@dataclass
class ResultadoVigaContinua:
    """
    Resultado de resolver una `MallaViga`.

    Atributos:
        v, theta   : desplazamiento y giro en cada nodo (mismo orden que
                     `malla.x_nodos`) [m], [rad]. Convención de la
                     formulación de rigidez usada (cargas nodales
                     equivalentes de empotramiento perfecto, ver
                     `cargas_equivalentes_elemento`): `v` sale con signo
                     OPUESTO al de `q` (p.ej. q>0 → v<0). La FLECHA física
                     (magnitud del desplazamiento en el sentido de la carga,
                     la que importa para la verificación de servicio) es
                     `abs(v)`; no usar el signo de `v` para inferir sentido.
        reacciones : fuerza de reacción en cada nodo apoyado (0.0 en los
                     nodos libres) [kN], convención +y local (mismo sentido
                     que `q`: q>0 da reacciones>0, ya validado contra
                     coeficientes clásicos).
        x, M, V    : diagramas muestreados a lo largo de TODA la correa
                     (concatenando todos los elementos), listos para graficar
                     o para tomar el máximo. M en convención +y local
                     (mismo sentido que `q`: M>0 = sagging bajo q>0,
                     validado contra soluciones cerradas); V = dM/dx.
        v_diag     : flecha muestreada a lo largo de TODA la correa (mismo
                     `x` que M/V), NO solo en los nodos — necesaria porque
                     el máximo de flecha de un tramo (p.ej. a mitad de luz)
                     casi nunca cae justo en un nodo. Misma convención de
                     signo que `v` (opuesta a `q`); usar `abs(v_diag)` para
                     la flecha física. Calculada por superposición exacta:
                     interpolación de Hermite de (v,θ) nodales + solución
                     particular de viga empotrada-empotrada bajo `q`
                     (validado numéricamente contra un mallado fino).
    """
    v: np.ndarray
    theta: np.ndarray
    reacciones: np.ndarray
    x: np.ndarray
    M: np.ndarray
    V: np.ndarray
    v_diag: np.ndarray


# ---------------------------------------------------------------------------
#  ELEMENTO — matriz de rigidez y cargas equivalentes (Euler-Bernoulli)
# ---------------------------------------------------------------------------
def matriz_rigidez_elemento(L: float, EI: float) -> np.ndarray:
    """
    Matriz de rigidez 4x4 del elemento viga (GDL: v1,θ1,v2,θ2), formulación
    estándar de elementos finitos (viga de Euler-Bernoulli, EI constante).
    """
    L2, L3 = L ** 2, L ** 3
    return (EI / L3) * np.array([
        [12.0,   6 * L,  -12.0,   6 * L],
        [6 * L,  4 * L2, -6 * L,  2 * L2],
        [-12.0, -6 * L,   12.0,  -6 * L],
        [6 * L,  2 * L2, -6 * L,  4 * L2],
    ])


def cargas_equivalentes_elemento(L: float, q: float) -> np.ndarray:
    """
    Vector de cargas nodales equivalentes (empotramiento perfecto) para una
    carga uniformemente distribuida `q` (convención +y local) sobre un
    elemento de longitud L. Resultado estándar de elementos finitos de viga:
    [qL/2, qL²/12, qL/2, -qL²/12].
    """
    return np.array([
        q * L / 2.0,
        q * L ** 2 / 12.0,
        q * L / 2.0,
        -q * L ** 2 / 12.0,
    ])


def _forma_hermite(xi: np.ndarray, L: float) -> np.ndarray:
    """
    Funciones de forma cúbicas de Hermite N1..N4 (GDL v1,θ1,v2,θ2),
    evaluadas en las posiciones locales `xi` (0<=xi<=L). Devuelve un array
    (len(xi), 4).
    """
    t = xi / L
    N1 = 1 - 3 * t ** 2 + 2 * t ** 3
    N2 = L * (t - 2 * t ** 2 + t ** 3)
    N3 = 3 * t ** 2 - 2 * t ** 3
    N4 = L * (-t ** 2 + t ** 3)
    return np.stack([N1, N2, N3, N4], axis=-1)


def _flecha_particular_empotrada(xi: np.ndarray, L: float, EI: float, q: float) -> np.ndarray:
    """
    Solución particular: flecha de una viga EMPOTRADA-EMPOTRADA de longitud
    L bajo `q` uniforme (v=θ=0 en ambos extremos), en la convención de
    signo de este módulo (`v` opuesto a `q`): v_p(x) = -q·x²·(L-x)²/(24·EI).
    Sumada a la interpolación de Hermite de (v,θ) nodales reales, da la
    flecha EXACTA en cualquier punto del elemento (superposición: la parte
    de Hermite es la solución homogénea que ajusta los GDL de nodo, ya que
    v_p y v_p' son cero en ambos extremos por construcción).
    """
    return -q * xi ** 2 * (L - xi) ** 2 / (24.0 * EI)


# ---------------------------------------------------------------------------
#  ENSAMBLE Y RESOLUCIÓN
# ---------------------------------------------------------------------------
def _gdl_nodo(n: int) -> tuple[int, int]:
    """GDL globales (v, θ) del nodo n en la numeración 2·n, 2·n+1."""
    return 2 * n, 2 * n + 1


def resolver_viga_continua(malla: MallaViga) -> ResultadoVigaContinua:
    """
    Resuelve la malla por rigidez directa: ensambla K global y el vector de
    cargas nodales equivalentes, aplica las restricciones de `malla.apoyos`,
    resuelve los GDL libres y recupera reacciones y diagramas M(x), V(x).
    """
    n = malla.n_nodos
    ndof = 2 * n
    K = np.zeros((ndof, ndof))
    Feq = np.zeros(ndof)  # cargas nodales equivalentes (empotramiento perfecto)

    Ls = {}
    for e in malla.elementos:
        L = malla.x_nodos[e.nodo_j] - malla.x_nodos[e.nodo_i]
        if L <= 0:
            raise ValueError("elemento con longitud no positiva: revisar x_nodos/orden de nodos")
        Ls[id(e)] = L
        ke = matriz_rigidez_elemento(L, e.EI)
        fe = cargas_equivalentes_elemento(L, e.q)
        gdl = [*_gdl_nodo(e.nodo_i), *_gdl_nodo(e.nodo_j)]
        for a in range(4):
            Feq[gdl[a]] += fe[a]
            for b in range(4):
                K[gdl[a], gdl[b]] += ke[a, b]

    # Fuerza aplicada a resolver = -cargas equivalentes (no hay cargas
    # nodales concentradas externas en este alcance; el motor no las
    # necesita porque la correa solo recibe la carga distribuida de cubierta).
    F = -Feq

    # GDL restringidos (v siempre en cada nodo con Apoyo; θ solo si empotra)
    restringidos = set()
    for ap in malla.apoyos:
        v_gdl, th_gdl = _gdl_nodo(ap.nodo)
        restringidos.add(v_gdl)
        if ap.restringe_giro:
            restringidos.add(th_gdl)
    libres = [i for i in range(ndof) if i not in restringidos]

    d = np.zeros(ndof)
    if libres:
        K_ll = K[np.ix_(libres, libres)]
        F_l = F[libres]
        try:
            d[libres] = np.linalg.solve(K_ll, F_l)
        except np.linalg.LinAlgError as exc:
            raise ValueError(
                "No se pudo resolver el sistema de la viga continua: la matriz de "
                "rigidez es singular (mecanismo/geometría inválida — revisar apoyos "
                "y elementos definidos en la malla)."
            ) from exc

    # Reacciones: fuerza total requerida en cada GDL restringido para
    # equilibrar K·d - F (incluye el efecto de las cargas equivalentes).
    reacciones_dof = K @ d - F
    v = d[0::2]
    theta = d[1::2]
    reacciones = np.array([
        reacciones_dof[_gdl_nodo(ap.nodo)[0]] for ap in malla.apoyos
    ])

    x_all, M_all, V_all, v_all = [], [], [], []
    for e in malla.elementos:
        L = Ls[id(e)]
        d_e = np.array([d[g] for g in [*_gdl_nodo(e.nodo_i), *_gdl_nodo(e.nodo_j)]])
        # Fuerzas nodales del elemento (incluye el efecto de la carga distribuida
        # propia del elemento, que ya no está "equilibrada" salvo por V1,M1).
        fe = matriz_rigidez_elemento(L, e.EI) @ d_e + cargas_equivalentes_elemento(L, e.q)
        V1, M1 = fe[0], fe[1]
        n_muestras = 101
        xi = np.linspace(0.0, L, n_muestras)
        # Equilibrio del tramo cortado en x: V(x) = V1 - q·x ; M(x) = -M1 + V1·x - q·x²/2
        # (M1 es el momento que el nodo 1 ejerce sobre el elemento, opuesto al
        # momento flector interno en la cara; ver derivación en test de validación).
        Vx = V1 - e.q * xi
        Mx = -M1 + V1 * xi - e.q * xi ** 2 / 2.0
        vx = _forma_hermite(xi, L) @ d_e + _flecha_particular_empotrada(xi, L, e.EI, e.q)
        x_all.append(malla.x_nodos[e.nodo_i] + xi)
        M_all.append(Mx)
        V_all.append(Vx)
        v_all.append(vx)

    return ResultadoVigaContinua(
        v=v, theta=theta, reacciones=reacciones,
        x=np.concatenate(x_all), M=np.concatenate(M_all), V=np.concatenate(V_all),
        v_diag=np.concatenate(v_all),
    )


# ---------------------------------------------------------------------------
#  CAPA DE CONVENIENCIA — malla de la correa a partir de GeometriaPortico
# ---------------------------------------------------------------------------
def construir_malla_correa(geo: GeometriaPortico, EI_normal: float, EI_solape: float,
                            q: float, EI_intermedio: float | None = None,
                            apoyos_en_tillas: bool = False,
                            q_por_luz: list[float] | None = None) -> MallaViga:
    """
    Arma la `MallaViga` de una correa (simple o continua) a partir de la
    geometría del sistema (Fase 0 / dominio.py), con carga uniforme `q`
    (convención +y local, kN/m) en TODA la luz.

    - `geo.n_luces` tramos de longitud `geo.separacion_porticos` cada uno,
      con `geo.n_apoyos` apoyos simples (ver `Apoyo.restringe_giro=False`:
      la continuidad de giro sobre pórticos internos surge del ensamble,
      no de una restricción de apoyo).
    - `EI_normal` es la rigidez de los vanos EXTREMOS (el primero y el
      último — siempre los más solicitados en una correa continua, ver
      `dominio.py`). `EI_intermedio` (opcional) es la de los vanos
      intermedios; si es `None` (default), toda la correa usa `EI_normal`
      (caso de una sola sección, compatible con el comportamiento previo).
      Con `n_luces<=2` no existen vanos intermedios (los dos únicos tramos
      son ambos "extremos"), así que `EI_intermedio` no tiene efecto.
    - Cada `Solape` en `geo.solapes` subdivide los elementos ADYACENTES a
      su apoyo: la mitad del solape hacia cada luz vecina se modela con
      `EI_solape` (suma de espesores de los perfiles que se solapan ahí),
      el resto de cada luz con la EI que le corresponda (extremo/intermedio).
      En un apoyo EXTREMO (0 o n_luces) el solape solo tiene luz vecina de
      un lado, así que toda su longitud se aplica de ese único lado.
    - `apoyos_en_tillas=True` (plano DÉBIL): agrega un apoyo simple en
      cada tilla — `geo.n_tillas` por luz, equiespaciadas cada
      `geo.longitud_no_arriostrada`. Esos apoyos van DESPUÉS de los de
      pórtico en `MallaViga.apoyos`, así que `reacciones[0..n_apoyos-1]`
      siguen siendo las de los pórticos. En el plano FUERTE (default
      `False`) las tillas no son apoyo.
    - `q_por_luz` (opcional, sobrecarga alternada — ver
      `Combinacion.q_por_luz`): carga de cada luz; si se pasa, reemplaza a
      `q` luz por luz.
    - `q` se asume constante en todos los tramos (todas las luces bajo la
      misma hipótesis/combinación de carga y el mismo ancho tributario —
      caso estándar; casos con `q` distinto por tramo requieren armar la
      malla a mano con `MallaViga` directamente).
    """
    L_tramo = geo.separacion_porticos
    n_luces = geo.n_luces
    EI_intermedio = EI_normal if EI_intermedio is None else EI_intermedio
    solape_por_apoyo = {s.apoyo_id: s.longitud for s in geo.solapes}

    def _nodo(x: float, x_index: dict[float, int], x_nodos: list[float]) -> int:
        """Devuelve el índice del nodo en `x` (con tolerancia), creándolo si no existe."""
        xr = round(x, 9)
        if xr in x_index:
            return x_index[xr]
        idx = len(x_nodos)
        x_nodos.append(xr)
        x_index[xr] = idx
        return idx

    x_nodos: list[float] = []
    x_index: dict[float, int] = {}
    elementos: list[ElementoViga] = []
    x_tillas: list[float] = []
    _nodo(0.0, x_index, x_nodos)

    for luz in range(n_luces):
        x_ini = luz * L_tramo
        x_fin = (luz + 1) * L_tramo

        long_solape_izq = solape_por_apoyo.get(luz, 0.0)
        mitad_izq = long_solape_izq if luz == 0 else long_solape_izq / 2.0
        long_solape_der = solape_por_apoyo.get(luz + 1, 0.0)
        mitad_der = long_solape_der if (luz + 1) == n_luces else long_solape_der / 2.0

        if mitad_izq + mitad_der > L_tramo:
            raise ValueError(
                f"Solapes inconsistentes en la luz {luz} (apoyos {luz}-{luz + 1}): "
                f"la suma de medias longitudes de solape ({mitad_izq + mitad_der:.4f} m) "
                f"excede la luz del tramo ({L_tramo:.4f} m). Reducir la longitud de "
                "solape o revisar la geometría de la correa."
            )

        # Se corta en las tillas en AMBOS planos (sea o no apoyo), para que las
        # mallas fuerte y débil tengan los mismos nodos y sus diagramas queden
        # indexados 1 a 1 (`main._biaxial_gobernante` los combina por índice).
        x_tillas_luz = [x_ini + k * L_tramo / (geo.n_tillas + 1)
                        for k in range(1, geo.n_tillas + 1)]
        x_tillas.extend(x_tillas_luz)
        cortes = sorted(set(round(c, 9) for c in
                             [x_ini, x_ini + mitad_izq, x_fin - mitad_der, x_fin, *x_tillas_luz]))

        es_vano_extremo = (luz == 0) or (luz == n_luces - 1)
        EI_vano = EI_normal if es_vano_extremo else EI_intermedio

        for k in range(len(cortes) - 1):
            xa, xb = cortes[k], cortes[k + 1]
            if xb <= xa:
                continue
            es_solape = (xb <= x_ini + mitad_izq + 1e-9) or (xa >= x_fin - mitad_der - 1e-9)
            EI = EI_solape if es_solape else EI_vano
            i_nodo = _nodo(xa, x_index, x_nodos)
            j_nodo = _nodo(xb, x_index, x_nodos)
            q_luz = q if q_por_luz is None else q_por_luz[luz]
            elementos.append(ElementoViga(i_nodo, j_nodo, EI, q_luz))

    apoyos = [Apoyo(nodo=x_index[round(a * L_tramo, 9)], restringe_giro=False)
              for a in range(geo.n_apoyos)]
    if apoyos_en_tillas:
        apoyos += [Apoyo(nodo=x_index[round(x, 9)], restringe_giro=False) for x in x_tillas]

    return MallaViga(x_nodos=x_nodos, elementos=elementos, apoyos=apoyos)
