"""
Base combinada — vincula N columnas alineadas con una única base rectangular.

N >= 2 columnas, alineadas a lo largo del eje x (la base es más larga en x
que en y; x es el eje "longitudinal" que une las columnas, y es el eje
"transversal"). Caso típico: columnas próximas (medianera, columnas muy
cercanas que no entran cada una en su propia zapata aislada, línea de
columnas de un tímpano, etc.) que se vinculan con una sola base corrida.

MÉTODO (rígido / simplificado, Bowles *Foundation Analysis and Design*
cap. 15 y práctica habitual de bases combinadas):

  1. Paso previo (§4, geotécnico): las cargas de TODAS las columnas se
     reducen a UNA resultante (N_total, e_x, e_y) sobre el centro de la base,
     igual que en la zapata aislada pero sumando la contribución de cada
     columna (`trasladar_combinada`). Con esa resultante, TODO el Bloque A
     (capacidad portante, vuelco, deslizamiento, despegue, asentamientos —
     `fundar.calculo.geotecnia`) se reutiliza sin cambios: esas
     verificaciones dependen solo de la base y de la resultante, no de
     cuántas columnas la generan.

  2. Bloque B (estructural, cargas mayoradas) se separa en dos fenómenos:

     a) Flexión/corte TRANSVERSAL (eje y, análogo al voladizo de una zapata
        aislada): cada columna se diseña como si fuera el voladizo de una
        franja LOCAL, de ancho igual a la longitud tributaria en x que le
        corresponde (repartida en el punto medio con cada columna vecina, y
        hasta el borde de la base en los extremos). Con N columnas, cada
        columna interior reparte con SUS DOS vecinas (una franja a cada
        lado); las dos columnas extremas reparten con su única vecina hacia
        adentro y con el borde de la base hacia afuera (`longitudes_tributarias`
        / `limites_tributarios`). Reutiliza `estructural.dimensionar_flexion` /
        `verif_corte_una_direccion` con b = longitud tributaria de esa columna.

     b) Flexión/corte LONGITUDINAL (eje x, acción de "viga continua" sobre
        las N columnas): la reacción neta del suelo q_u(x,y) se integra en
        un perfil de carga distribuida w(x) [kN/m] (ancho completo B), y las
        columnas actúan como cargas concentradas descendentes en su x. Se
        obtienen los diagramas V(x), M(x) por integración numérica (estática
        elemental de una viga con apoyos-carga puntual, generalizada a N
        cargas). El momento negativo máximo (hogging, entre columnas) arma
        la capa SUPERIOR; el positivo máximo (sagging, si lo hay en los
        voladizos o entre columnas muy espaciadas) arma la INFERIOR. El
        corte crítico se evalúa a 'd' de cada cara de columna. Reutiliza
        `dimensionar_flexion`/`verif_corte_una_direccion` con b = base.B
        (igual que la flexión/corte en x de una zapata aislada, que también
        usa el ancho completo de la base).

     c) Aplastamiento, corte por fricción, anclaje de espera: fenómenos
        LOCALES a cada columna — se reutilizan literalmente las funciones de
        `estructural.py` una vez por columna, pasando la solicitación propia
        de esa columna.

     d) Punzonado: LOCAL a cada columna mientras su perímetro crítico (a d/2
        de la cara) no se superponga con el de una columna vecina — se
        reutiliza `estructural.verif_punzonado_biaxial` pasando el campo de
        presión COMBINADO (`campo=`, que integra la reacción dentro del
        perímetro crítico sin importar cuántas columnas hay) y la
        solicitación propia de esa columna para el momento desbalanceado.
        Cuando la distancia libre entre caras de columnas vecinas es MENOR
        que 'd' (perímetros individuales que se solaparían — figura en "8" /
        "peanut-shaped"), esas columnas se agrupan y se verifica un ÚNICO
        perímetro crítico combinado, envolvente rectangular de los
        perímetros individuales del grupo (`grupos_punzonado`,
        `verif_punzonado_combinado`): el corte directo y el momento
        desbalanceado se trasladan al centroide de esa envolvente, sumando
        la contribución de cada columna del grupo (misma lógica que
        `trasladar_combinada`, pero local al grupo). Es una simplificación
        de ingeniería estándar (Bowles cap. 15; PCA *Notes on ACI 318*) para
        evitar modelar la geometría exacta en "8": la envolvente rectangular
        es conservadora en área (bo) y por lo tanto del lado de la seguridad
        en la tensión de corte.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

import numpy as np

from ..core.geometria import Base, Columna, Tronco, validar_columna_en_base
from ..core.materiales import Hormigon, Acero
from ..core.normativa import ref
from ..core.parametros import FactoresProyecto
from ..core.resultado import Verificacion, Estado
from ..core.solicitaciones import Combinacion, EsfuerzosFundacion
from ..core.suelo import Suelo
from .presiones import distribucion_presiones, pasos_presiones, esta_en_kern, _despegue_biaxial
from . import geotecnia as geo
from . import estructural as est

MIN_COLUMNAS = 2   # la base combinada admite N >= 2 columnas alineadas en x
# Cota superior defensiva del motor (independiente del límite del spinbox de
# la UI, hoy 8): más como guardarraíl contra un N disparatado (p. ej. un bug
# de otro llamador, o un archivo de proyecto corrupto) que como límite de
# ingeniería — una viga de fundación con más de esto ya amerita revisar el
# modelo, no calcularse "de una" con este motor simplificado.
MAX_COLUMNAS = 20


# ---------------------------------------------------------------------------
# Validación de geometría
# ---------------------------------------------------------------------------
def validar_columnas_combinada(base: Base, columnas: list[Columna]) -> None:
    if len(columnas) < MIN_COLUMNAS:
        raise ValueError(
            f"La base combinada admite {MIN_COLUMNAS} columnas o más "
            f"(se recibieron {len(columnas)})."
        )
    if len(columnas) > MAX_COLUMNAS:
        raise ValueError(
            f"La base combinada admite hasta {MAX_COLUMNAS} columnas "
            f"(se recibieron {len(columnas)})."
        )
    for col in columnas:
        validar_columna_en_base(base, col)

    orden = _orden_columnas(columnas)
    for k in range(len(orden) - 1):
        c_izq, c_der = columnas[orden[k]], columnas[orden[k + 1]]
        if math.isclose(c_izq.pos_x, c_der.pos_x, abs_tol=1e-6):
            raise ValueError(
                "Todas las columnas deben estar separadas en x (eje "
                "longitudinal de la base combinada); no puede haber dos con "
                "la misma pos_x."
            )
        if c_izq.cara_x_pos > c_der.cara_x_neg + 1e-9:
            raise ValueError(
                f"Las columnas en pos_x={c_izq.pos_x:g} m y pos_x={c_der.pos_x:g} m "
                "se superponen en planta (sus caras se cruzan): revisar bx/pos_x."
            )


def _orden_columnas(columnas: list[Columna]) -> list[int]:
    """Índices de las columnas ordenadas por pos_x creciente."""
    return sorted(range(len(columnas)), key=lambda i: columnas[i].pos_x)


def limites_tributarios(base: Base, columnas: list[Columna]) -> list[tuple[float, float]]:
    """Límites (x_lo, x_hi) de la franja tributaria transversal de cada
    columna [m], en el mismo orden que `columnas` (reparto por punto medio
    con cada columna vecina; las columnas extremas llegan hasta el borde de
    la base del lado que no tiene vecina)."""
    orden = _orden_columnas(columnas)
    n = len(columnas)
    bordes = [-base.L / 2.0]
    for k in range(n - 1):
        c_a, c_b = columnas[orden[k]], columnas[orden[k + 1]]
        bordes.append((c_a.pos_x + c_b.pos_x) / 2.0)
    bordes.append(base.L / 2.0)

    limites = [(0.0, 0.0)] * n
    for k, i in enumerate(orden):
        limites[i] = (bordes[k], bordes[k + 1])
    return limites


def longitudes_tributarias(base: Base, columnas: list[Columna]) -> list[float]:
    """Longitud tributaria en x de cada columna [m] (ver `limites_tributarios`).
    Se usa como ancho de diseño de la franja transversal local de cada columna."""
    return [x_hi - x_lo for x_lo, x_hi in limites_tributarios(base, columnas)]


# ---------------------------------------------------------------------------
# Paso previo §4 — traslado combinado a una resultante
# ---------------------------------------------------------------------------
def peso_relleno_combinada(base: Base, columnas: list[Columna], suelo: Suelo) -> float:
    """Peso del relleno de suelo sobre la base [kN], descontando la huella de
    TODAS las columnas."""
    area_columnas = sum(c.area for c in columnas)
    area_relleno = max(base.area - area_columnas, 0.0)
    return area_relleno * base.suelo_sobre_base * suelo.peso_especifico


def peso_troncos_combinada(
    troncos: list[Tronco | None], columnas: list[Columna], hormigon: Hormigon,
) -> float:
    """Peso propio total de los troncos de columna sobre la base [kN]
    (0.0 para las columnas sin `Tronco` cargado). Se asume el mismo
    hormigón que la base."""
    return sum(
        col.area * tr.altura * hormigon.peso_especifico
        for tr, col in zip(troncos, columnas) if tr is not None
    )


def trasladar_combinada(
    combos: list[Combinacion], base: Base, columnas: list[Columna],
    suelo: Suelo, hormigon: Hormigon, altura_esfuerzos: float | None = None,
) -> EsfuerzosFundacion:
    """Traslada al plano de fundación las cargas de las N columnas, reducidas
    a UNA resultante (N_total, e_x, e_y respecto del centro de la base),
    generalizando `traslado.trasladar` por suma sobre columnas.

    combos[i] son las solicitaciones de columnas[i] (mismo orden).
    """
    h = base.h if altura_esfuerzos is None else altura_esfuerzos
    W_base = base.volumen * hormigon.peso_especifico
    W_suelo = peso_relleno_combinada(base, columnas, suelo)
    N_columnas = sum(c.N for c in combos)
    N_total = N_columnas + W_base + W_suelo

    if N_total <= 0:
        raise ValueError(
            "N_total <= 0: no hay compresión neta sobre el suelo (¿tracción/"
            "levantamiento?). Caso a tratar aparte (ver `verif_levantamiento_combinada`)."
        )

    Mx_num = sum(c.Mx + c.Vy * h + c.N * col.pos_y for c, col in zip(combos, columnas))
    My_num = sum(c.My + c.Vx * h + c.N * col.pos_x for c, col in zip(combos, columnas))
    Vx_total = sum(c.Vx for c in combos)
    Vy_total = sum(c.Vy for c in combos)

    return EsfuerzosFundacion(
        N_total=N_total,
        e_x=My_num / N_total,
        e_y=Mx_num / N_total,
        Vx=Vx_total,
        Vy=Vy_total,
        origen=combos[0].nombre,
    )


def pasos_traslado_combinada(
    combos: list[Combinacion], base: Base, columnas: list[Columna],
    suelo: Suelo, hormigon: Hormigon, esf: EsfuerzosFundacion,
) -> list[str]:
    h = base.h
    W_base = base.volumen * hormigon.peso_especifico
    W_suelo = peso_relleno_combinada(base, columnas, suelo)
    pasos = [
        "— Paso previo §4 (base combinada): traslado de esfuerzos de las "
        "columnas a UNA resultante en el plano de fundación —",
    ]
    for i, (c, col) in enumerate(zip(combos, columnas), start=1):
        pasos.append(
            f"Columna {i} (pos_x={col.pos_x:g} m, pos_y={col.pos_y:g} m): "
            f"N = {c.N:.1f} kN, Vx = {c.Vx:.1f} kN, Vy = {c.Vy:.1f} kN, "
            f"Mx = {c.Mx:.1f} kN·m, My = {c.My:.1f} kN·m."
        )
    pasos += [
        f"Peso propio de la base: W_base = L·B·h·γ_hormigón = "
        f"{base.L:g}·{base.B:g}·{base.h:g}·{hormigon.peso_especifico:g} = {W_base:.1f} kN.",
        f"Peso del relleno (descontando la huella de ambas columnas): "
        f"W_relleno = {W_suelo:.1f} kN.",
        f"Axial total sobre el suelo: N_total = ΣN_i + W_base + W_relleno = "
        f"{esf.N_total:.1f} kN.",
        "Excentricidades de la resultante respecto del centro de la base "
        "(suma de los momentos de cada columna, cada una trasladada el canto "
        "h y su propio corrimiento pos_x/pos_y):",
        f"    e_x = Σ(My_i + Vx_i·h + N_i·x_i)/N_total = {esf.e_x:.4f} m",
        f"    e_y = Σ(Mx_i + Vy_i·h + N_i·y_i)/N_total = {esf.e_y:.4f} m",
    ]
    return pasos


# ---------------------------------------------------------------------------
# Levantamiento global (N_total mayorado ≤ 0)
# ---------------------------------------------------------------------------
def verif_levantamiento_combinada(
    combos: list[Combinacion], base: Base, columnas: list[Columna], suelo: Suelo,
    hormigon: Hormigon, factores_proy: FactoresProyecto | None = None,
    troncos: list[Tronco | None] | None = None,
) -> Verificacion:
    """Análogo de `estructural.verif_levantamiento` para la base combinada:
    equilibrio global (peso propio + relleno + troncos de columna) contra la
    tracción neta de TODAS las columnas.

    troncos: uno por columna (o None si no hay tronco cargado en esa
        columna); su peso propio suma al peso resistente al levantamiento.
    """
    factores_proy = factores_proy or FactoresProyecto()
    troncos = troncos or [None] * len(columnas)
    W_base = base.volumen * hormigon.peso_especifico
    W_relleno = peso_relleno_combinada(base, columnas, suelo)
    W_troncos = peso_troncos_combinada(troncos, columnas, hormigon)
    peso_resistente = W_base + W_relleno + W_troncos
    N_columnas = sum(c.N for c in combos)
    Nu_traccion = -N_columnas
    fs_obtenido = peso_resistente / Nu_traccion if Nu_traccion > 1e-9 else math.inf
    hay_tronco = any(tr is not None for tr in troncos)
    pasos = [
        f"ΣN_i = {N_columnas:.1f} kN ≤ 0 → tracción neta a equilibrar = "
        f"{Nu_traccion:.1f} kN (suma de las columnas). No hay reacción de "
        "suelo: se verifica el equilibrio global al levantamiento.",
    ]
    if hay_tronco:
        pasos.append(
            f"Peso propio de los troncos de columna: W_troncos = "
            f"Σ(A_col·altura_tronco·γ_hormigón) = {W_troncos:.1f} kN."
        )
    pasos += [
        f"Peso resistente (base + relleno"
        f"{' + troncos' if hay_tronco else ''}, descontando todas las columnas): "
        f"W = {peso_resistente:.1f} kN (empuje pasivo y fricción del fuste "
        "no se incluyen, del lado de la seguridad).",
        (f"FS = W/|ΣN_i| = {peso_resistente:.1f}/{Nu_traccion:.1f} = {fs_obtenido:.2f} "
         f"{'≥' if fs_obtenido >= factores_proy.fs_levantamiento else '<'} "
         f"FS_requerido = {factores_proy.fs_levantamiento:g} → "
         f"{'VERIFICA' if fs_obtenido >= factores_proy.fs_levantamiento else 'NO VERIFICA'}."
         if Nu_traccion > 1e-9 else "Tracción neta nula → FS = ∞. VERIFICA."),
    ]
    return Verificacion(
        nombre="B.9 Levantamiento global (base combinada)",
        demanda=factores_proy.fs_levantamiento,
        capacidad=fs_obtenido,
        unidad="(FS)",
        referencia=ref("levantamiento"),
        detalle=(
            f"ΣN_i (tracción) = {Nu_traccion:.1f} kN; peso resistente = "
            f"{peso_resistente:.1f} kN; FS={fs_obtenido:.2f} ≥ {factores_proy.fs_levantamiento:g}"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# Campo de presión mayorada combinado (suma de columnas)
# ---------------------------------------------------------------------------
def campo_presion_mayorada_combinada(combos: list[Combinacion], base: Base, columnas: list[Columna]):
    """Función q(x,y) [kPa] de la reacción neta del suelo bajo cargas
    mayoradas, generalizando `estructural._campo_presion_mayorada` por suma
    sobre columnas (mismo principio que `trasladar_combinada`, pero sin peso
    propio: la reacción de diseño no lo incluye, C 13.2.6.3)."""
    N_total = sum(c.N for c in combos)
    if N_total <= 0:
        raise ValueError(
            "Nu_total ≤ 0: caso de tracción/levantamiento (usar "
            "`verif_levantamiento_combinada` en lugar de los chequeos por "
            "presión de contacto)."
        )
    h = base.h
    e_x = sum(c.My + c.Vx * h + c.N * col.pos_x for c, col in zip(combos, columnas)) / N_total
    e_y = sum(c.Mx + c.Vy * h + c.N * col.pos_y for c, col in zip(combos, columnas)) / N_total
    L, B, A = base.L, base.B, base.area

    if esta_en_kern(e_x, e_y, base):
        def q(x, y):
            return N_total / A * (1.0 + 12.0 * e_x * x / L**2 + 12.0 * e_y * y / B**2)
        return q

    esf = EsfuerzosFundacion(N_total, e_x, e_y, sum(c.Vx for c in combos),
                             sum(c.Vy for c in combos), combos[0].nombre)
    pres = _despegue_biaxial(esf, base)
    a, b, c_ = pres.plano

    def q(x, y):
        s = a + b * x + c_ * y
        return np.where(s > 0.0, s, 0.0)

    return q


def campo_peso_propio_uniforme_combinada(base: Base, hormigon: Hormigon, suelo: Suelo):
    """Campo q(x,y) [kPa] UNIFORME y NEGATIVO del peso propio de la base más
    el relleno sobre ella, para reutilizar `diagrama_longitudinal` en el caso
    de tracción neta global (ΣN_i ≤ 0, B.9): sin reacción de suelo, este peso
    gravitatorio descendente flexiona la viga longitudinal en sentido
    INVERTIDO al de la presión de contacto habitual (de ahí el signo
    negativo, en la misma convención de `campo_presion_mayorada_combinada`,
    positiva hacia arriba). El peso del tronco de columna NO se incluye (no
    flexiona la viga; ver `estructural.momento_levantamiento_con_pasos`).
    """
    w = hormigon.peso_especifico * base.h + suelo.peso_especifico * base.suelo_sobre_base

    def q(x, y):
        return -w * np.ones_like(np.asarray(x, dtype=float))

    return q


def _grilla(base: Base, n: int = 240):
    L, B = base.L, base.B
    xs = np.linspace(-L / 2, L / 2, n, endpoint=False) + L / (2 * n)
    ys = np.linspace(-B / 2, B / 2, n, endpoint=False) + B / (2 * n)
    XC, YC = np.meshgrid(xs, ys, indexing="ij")
    dA = (L / n) * (B / n)
    return XC, YC, dA


def _resolver_grilla(q, base: Base, n: int, grilla: tuple | None):
    """(XC, YC, dA, Q) — reutiliza `grilla` (ya calculada, típicamente una
    vez por combinación en `calcular_base_combinada`) si se pasa; si no,
    construye la malla y evalúa `Q = q(XC, YC)` (comportamiento anterior,
    para uso standalone/tests que llaman estas funciones sin `grilla=`).

    La malla (XC, YC, dA) depende solo de `base` y `n`, no de la columna ni
    de la combinación: con N columnas y muchas combinaciones, reconstruirla
    (y reevaluar `q` sobre ella) en cada llamada es un costo redundante que
    se evita pasando la misma malla+campo ya evaluado a las N columnas de
    una combinación (ver `calcular_base_combinada`)."""
    if grilla is not None:
        return grilla
    XC, YC, dA = _grilla(base, n)
    return XC, YC, dA, q(XC, YC)


# ---------------------------------------------------------------------------
# Flexión / corte TRANSVERSAL local (franja tributaria de cada columna)
# ---------------------------------------------------------------------------
def momento_transversal(q, base: Base, columna: Columna, x_lo: float, x_hi: float,
                        n: int = 240, grilla: tuple | None = None) -> float:
    """Mu [kN·m] del voladizo transversal (y) de `columna`, integrando `q`
    solo dentro de su franja tributaria en x ([x_lo, x_hi]).

    grilla: (XC, YC, dA, Q) ya calculada, para reutilizar entre columnas de
        la misma combinación (ver `_resolver_grilla`)."""
    XC, YC, dA, Q = _resolver_grilla(q, base, n, grilla)
    en_franja = (XC >= x_lo) & (XC < x_hi)
    yf_pos, yf_neg = columna.cara_y_pos, columna.cara_y_neg
    m_pos = np.sum(np.where(en_franja & (YC > yf_pos), Q * (YC - yf_pos), 0.0)) * dA
    m_neg = np.sum(np.where(en_franja & (YC < yf_neg), Q * (yf_neg - YC), 0.0)) * dA
    return float(max(m_pos, m_neg))


def corte_transversal_Vu(q, base: Base, columna: Columna, d: float,
                         x_lo: float, x_hi: float, n: int = 240,
                         grilla: tuple | None = None) -> float:
    """Vu [kN] del corte transversal (y) a 'd' de cada cara de `columna`,
    integrando `q` dentro de su franja tributaria en x.

    grilla: ver `momento_transversal`."""
    XC, YC, dA, Q = _resolver_grilla(q, base, n, grilla)
    en_franja = (XC >= x_lo) & (XC < x_hi)
    yc_pos, yc_neg = columna.cara_y_pos + d, columna.cara_y_neg - d
    v_pos = np.sum(np.where(en_franja & (YC > yc_pos), Q, 0.0)) * dA
    v_neg = np.sum(np.where(en_franja & (YC < yc_neg), Q, 0.0)) * dA
    return float(max(v_pos, v_neg))


# ---------------------------------------------------------------------------
# Flexión / corte LONGITUDINAL (acción de viga entre columnas)
# ---------------------------------------------------------------------------
@dataclass
class DiagramaLongitudinal:
    xs: np.ndarray
    V: np.ndarray   # kN, corte
    M: np.ndarray   # kN·m, momento (+ = tracciona la cara inferior)


def diagrama_longitudinal(
    q, base: Base, columnas: list[Columna], combos: list[Combinacion],
    n: int = 2000, n_transversal: int = 150,
) -> DiagramaLongitudinal:
    """Diagramas V(x), M(x) de la viga longitudinal (eje x, ancho completo B).

    w(x) = ∫q(x,y)dy (reacción neta ascendente por unidad de longitud). Cada
    columna aplica a la viga, en su x: una carga puntual descendente Nu_i
    (genera un salto en V) Y un momento concentrado Nu_i·pos_x_i "interno" a
    la carga puntual más un momento EXTERNO aplicado directamente
    m_i = My_i + Vx_i·h (la parte del momento de columna que no se explica
    por el brazo de palanca de su propia posición: mismo término que entra
    en la excentricidad e_x del paso previo, `trasladar_combinada`/
    `campo_presion_mayorada_combinada`) — genera un salto en M.

    Integración numérica elemental (suma de Riemann) partiendo de V=M=0 en
    el borde izquierdo (borde libre, sin apoyo externo): el equilibrio
    global está garantizado porque el campo `q` fue calibrado para que
    ΣNu_i = ∫∫q y Σ(My_i+Vx_i·h+Nu_i·x_i) = ∫∫q·x (mismas ecuaciones que
    fijan e_x), así que V y M vuelven a ≈0 en el borde derecho — es la
    verificación de consistencia del método (ver `test_combinada.py`).

    n: resolución en x (afecta la precisión de V/M, el costo es O(n)).
    n_transversal: resolución en y usada solo para integrar w(x) = ∫q dy en
    cada rebanada (no necesita ser fina); mantenerla baja acelera el cálculo.
    """
    L, B = base.L, base.B
    xs = np.linspace(-L / 2, L / 2, n, endpoint=False) + L / (2 * n)
    ys = np.linspace(-B / 2, B / 2, n_transversal, endpoint=False) + B / (2 * n_transversal)
    dx, dy = L / n, B / n_transversal
    XC, YC = np.meshgrid(xs, ys, indexing="ij")
    Q = q(XC, YC)
    w = Q.sum(axis=1) * dy       # kN/m por rebanada en x

    h = base.h
    V = np.cumsum(w) * dx
    for col, combo in zip(columnas, combos):
        V = V - combo.N * (xs >= col.pos_x)
    M = np.cumsum(V) * dx
    for col, combo in zip(columnas, combos):
        m_ext = combo.My + combo.Vx * h
        M = M + m_ext * (xs >= col.pos_x)
    return DiagramaLongitudinal(xs=xs, V=V, M=M)


def momentos_longitudinales_criticos(diag: DiagramaLongitudinal) -> tuple[float, float]:
    """Devuelve (Mu_hog, Mu_sag): máximo momento negativo (hogging, |valor|,
    arma la capa superior) y máximo positivo (sagging, arma la inferior)."""
    Mu_hog = float(max(-diag.M.min(), 0.0))
    Mu_sag = float(max(diag.M.max(), 0.0))
    return Mu_hog, Mu_sag


def corte_longitudinal_Vu(diag: DiagramaLongitudinal, base: Base,
                          columnas: list[Columna], d: float) -> float:
    """Vu [kN] envolvente en las secciones críticas a 'd' de cada cara de
    columna (art. 13.2.7.2), interpolando el diagrama V(x)."""
    puntos = []
    for col in columnas:
        puntos.append(col.cara_x_pos + d)
        puntos.append(col.cara_x_neg - d)
    puntos = [p for p in puntos if -base.L / 2.0 <= p <= base.L / 2.0]
    if not puntos:
        return float(np.abs(diag.V).max())
    vals = np.interp(puntos, diag.xs, diag.V)
    return float(np.abs(vals).max())


# ---------------------------------------------------------------------------
# Punzonado — agrupamiento de columnas próximas y perímetro combinado
# ---------------------------------------------------------------------------
def grupos_punzonado(base: Base, columnas: list[Columna], d: float) -> list[list[int]]:
    """Agrupa columnas cuyo perímetro crítico de punzonado (a d/2 de la cara)
    se superpondría con el de la columna vecina.

    Recorre las columnas ordenadas por pos_x y las va agrupando mientras la
    distancia libre entre caras de columnas consecutivas sea MENOR que `d`
    (los perímetros, que se extienden d/2 desde cada cara, se tocarían o
    solaparían). Devuelve una lista de grupos (cada grupo, una lista de
    índices de `columnas`, en el orden original de entrada); una columna
    aislada forma un grupo de un solo elemento.
    """
    orden = _orden_columnas(columnas)
    grupos: list[list[int]] = [[orden[0]]]
    for k in range(1, len(orden)):
        anterior = columnas[grupos[-1][-1]]
        actual = columnas[orden[k]]
        distancia_libre = actual.cara_x_neg - anterior.cara_x_pos
        if distancia_libre < d:
            grupos[-1].append(orden[k])
        else:
            grupos.append([orden[k]])
    return grupos


def verif_punzonado_combinado(
    fila: list[Combinacion], base: Base, columnas: list[Columna],
    indices_grupo: list[int], d_x: float, d_y: float, hormigon: Hormigon,
    tipos_columna: list[str], q, grilla: tuple | None = None,
) -> Verificacion:
    """Punzonado con perímetro crítico ÚNICO para un grupo de columnas
    próximas (`grupos_punzonado`), envolvente rectangular de los perímetros
    individuales del grupo (simplificación de ingeniería estándar para el
    caso "figura en 8"/"peanut-shaped", Bowles cap. 15).

    El corte directo y el momento desbalanceado se trasladan al centroide de
    la envolvente sumando la contribución de cada columna del grupo (misma
    lógica que `trasladar_combinada`, aplicada localmente al grupo). Reutiliza
    `estructural._jc_y_gamma` y `estructural.vc_punzonado` (misma resistencia
    de diseño que el punzonado individual, con β y αs de la envolvente).

    grilla: (XC, YC, dA, Q) ya calculada, ver `_resolver_grilla`.
    """
    d = 0.5 * (d_x + d_y)
    cols = [columnas[i] for i in indices_grupo]
    combos = [fila[i] for i in indices_grupo]
    h = base.h

    x_lo = min(c.cara_x_neg - d / 2.0 for c in cols)
    x_hi = max(c.cara_x_pos + d / 2.0 for c in cols)
    y_lo = min(c.cara_y_neg - d / 2.0 for c in cols)
    y_hi = max(c.cara_y_pos + d / 2.0 for c in cols)
    b1x, b1y = x_hi - x_lo, y_hi - y_lo
    xc, yc = (x_hi + x_lo) / 2.0, (y_hi + y_lo) / 2.0
    bo = 2.0 * (b1x + b1y)
    Ac = bo * d

    XC, YC, dA, Q = _resolver_grilla(q, base, 240, grilla)
    dentro = (np.abs(XC - xc) <= b1x / 2.0) & (np.abs(YC - yc) <= b1y / 2.0)
    reaccion_interna = float(np.sum(np.where(dentro, Q, 0.0)) * dA)
    N_grupo = sum(c.N for c in combos)
    Vu = N_grupo - reaccion_interna

    Msc_y = sum(c.My + c.Vx * h + c.N * (col.pos_x - xc) for c, col in zip(combos, cols))
    Msc_x = sum(c.Mx + c.Vy * h + c.N * (col.pos_y - yc) for c, col in zip(combos, cols))
    Msc_y, Msc_x = abs(Msc_y), abs(Msc_x)

    # `_jc_y_gamma(c1, c2, d)` calcula b1=c1+d, b2=c2+d internamente; se le
    # pasa b1x-d/b1y-d para que reproduzca exactamente las dimensiones ya
    # calculadas de la envolvente.
    Jc_x, cx, gv_y = est._jc_y_gamma(b1x - d, b1y - d, d)
    Jc_y, cy, gv_x = est._jc_y_gamma(b1y - d, b1x - d, d)

    vu_kPa = Vu / Ac + gv_y * Msc_y * cx / Jc_x + gv_x * Msc_x * cy / Jc_y
    vu = vu_kPa / 1000.0

    # β es la relación lado largo/lado corto del ÁREA CARGADA (columna o,
    # acá, envolvente de columnas), NO de la sección crítica ya expandida
    # +d (mismo criterio que `estructural.verif_punzonado_biaxial`, que usa
    # bx/by y no b1x/b1y) — se descuenta 'd' otra vez, igual que arriba para Jc.
    beta_env = max(b1x - d, b1y - d) / min(b1x - d, b1y - d)
    tipos_grupo = [tipos_columna[i] for i in indices_grupo]
    # el más restrictivo de los tipos de columna del grupo (del lado de la seguridad).
    alfa_s = min(est._ALFA_S[t] for t in tipos_grupo)
    raiz_fc = min(hormigon.raiz_fc, est._RAIZ_FC_MAX)
    vc = est.vc_punzonado(hormigon, beta_env, d, bo, alfa_s, lambda_s=1.0)
    phi_vc = est.PHI_CORTE * vc

    nombres_cols = ", ".join(f"columna {i+1}" for i in indices_grupo)
    pasos = [
        f"Columnas próximas ({nombres_cols}): la distancia libre entre caras "
        f"vecinas es menor que d = {d*1000:.0f} mm, por lo que sus perímetros "
        "críticos individuales (a d/2 de cada cara) se solaparían — se "
        "verifica un ÚNICO perímetro crítico combinado, envolvente "
        "rectangular de los perímetros individuales del grupo (simplificación "
        "estándar, Bowles cap. 15; conservadora en bo respecto de la figura "
        "en \"8\" exacta).",
        f"Envolvente: x ∈ [{x_lo:.3f}; {x_hi:.3f}] m, y ∈ [{y_lo:.3f}; "
        f"{y_hi:.3f}] m → b1 = {b1x:.3f} m, b2 = {b1y:.3f} m, centrada en "
        f"({xc:.3f}; {yc:.3f}) m.",
        f"Perímetro crítico: bo = 2·(b1 + b2) = {bo:.3f} m; área de corte "
        f"Ac = bo·d = {Ac:.4f} m² (d = (d_x+d_y)/2 = {d*1000:.0f} mm).",
        f"Corte directo: Vu = ΣNu,i − reacción del suelo dentro de la "
        f"envolvente = {N_grupo:.1f} − {reaccion_interna:.1f} = {Vu:.1f} kN "
        "(suma de las columnas del grupo).",
        "Momento desbalanceado transferido, trasladado el canto h y la "
        "excentricidad de cada columna respecto del centroide de la "
        f"envolvente: Msc,y = Σ(My_i + Vx_i·h + Nu_i·(x_i−xc)) = {Msc_y:.1f} "
        f"kN·m; Msc,x = Σ(Mx_i + Vy_i·h + Nu_i·(y_i−yc)) = {Msc_x:.1f} kN·m.",
        "Fracción transferida por excentricidad de corte (art. 8.4.4.2): "
        f"γv,My = {gv_y:.3f}, γv,Mx = {gv_x:.3f}; Jc,x = {Jc_x:.5f} m⁴ "
        f"(cx = {cx:.3f} m), Jc,y = {Jc_y:.5f} m⁴ (cy = {cy:.3f} m).",
        "Tensión máxima combinada: vu = Vu/Ac + γv,My·Msc,y·cx/Jc,x + "
        f"γv,Mx·Msc,x·cy/Jc,y = {vu_kPa:.1f} kPa = {vu:.3f} MPa.",
        f"Resistencia del hormigón (Tabla 22.6.5.2, λs = 1.0, √f'c = "
        f"{raiz_fc:.3f} MPa, β = {beta_env:.2f} de la envolvente, αs = "
        f"{alfa_s:g} el más restrictivo del grupo): vc = {vc:.3f} MPa → "
        f"φ·vc = {est.PHI_CORTE:g}·{vc:.3f} = {phi_vc:.3f} MPa.",
        f"Verificación: vu = {vu:.3f} MPa {'≤' if vu <= phi_vc else '>'} "
        f"φ·vc = {phi_vc:.3f} MPa → {'VERIFICA' if vu <= phi_vc else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre=f"B.3 Punzonado combinado (perímetro único) — {nombres_cols}",
        demanda=vu,
        capacidad=phi_vc,
        unidad="MPa",
        referencia=ref("corte_dos_direcciones"),
        detalle=(
            f"grupo={[i+1 for i in indices_grupo]}; bo={bo:.3f} m, d={d:.3f} m, "
            f"Ac={Ac:.4f} m²; Vu={Vu:.1f} kN; vu={vu:.3f} MPa; "
            f"vc(β={beta_env:.2f}, αs={alfa_s:g})={vc:.3f} MPa; φ·vc={phi_vc:.3f} MPa"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# Resultado y orquestador
# ---------------------------------------------------------------------------
@dataclass
class ResultadoBaseCombinada:
    """Resultado completo del cálculo de una base combinada (N columnas)."""

    titulo: str
    entrada: dict = field(default_factory=dict)
    verif_servicio: list[Verificacion] = field(default_factory=list)
    verif_ultima: list[Verificacion] = field(default_factory=list)
    armaduras: dict = field(default_factory=dict)
    combinaciones: list[Combinacion] = field(default_factory=list)

    @property
    def verificaciones(self) -> list[Verificacion]:
        return self.verif_servicio + self.verif_ultima

    @property
    def verifica(self) -> bool:
        return all(v.estado is Estado.VERIFICA for v in self.verificaciones)

    @property
    def gobernante(self) -> Verificacion | None:
        finitas = [v for v in self.verificaciones if math.isfinite(v.aprovechamiento)]
        return max(finitas, key=lambda v: v.aprovechamiento) if finitas else None


def _tag(nombre_combo: str, v: Verificacion) -> Verificacion:
    return dataclasses.replace(v, combinacion=nombre_combo)


_ADVERTENCIA_ARMADURA_SUPERIOR = (
    "Advertencia (buena práctica): con la resultante fuera del núcleo central "
    "(despegue) o sin verificar el vuelco, conviene revisar si corresponde "
    "disponer una armadura superior de repartición/control de fisuración "
    "dada la gran excentricidad — más allá de la armadura superior por "
    "flexión invertida ya calculada en el caso de tracción neta global "
    "(ΣN_i ≤ 0, ver la flexión longitudinal capa superior de este bloque)."
)


def _con_advertencia_armadura_superior(v: Verificacion) -> Verificacion:
    return dataclasses.replace(v, pasos=v.pasos + [_ADVERTENCIA_ARMADURA_SUPERIOR])


def _emparejar_combos(combos_por_columna: list[list[Combinacion]]) -> list[list[Combinacion]]:
    """Agrupa las combinaciones de cada columna por nombre (deben coincidir
    1 a 1: mismas hipótesis de carga -por tipo y nombre- en todas las
    columnas, con magnitudes propias de cada una). Devuelve una lista de
    "filas": cada fila es [combo_col1, combo_col2, ...] para el mismo nombre
    de combinación.
    """
    nombres_0 = [c.nombre for c in combos_por_columna[0]]
    for i, combos_i in enumerate(combos_por_columna[1:], start=2):
        nombres_i = [c.nombre for c in combos_i]
        if nombres_i != nombres_0:
            raise ValueError(
                "Las combinaciones generadas para cada columna no coinciden "
                f"(columna 1: {nombres_0}; columna {i}: {nombres_i}). Cargar "
                "las mismas hipótesis (tipo y nombre) en TODAS las columnas, con "
                "magnitudes propias de cada una (una hipótesis con las 5 cargas "
                "en 0 en alguna columna se considera 'no presente' y se omite "
                "del nombre de esa combinación en esa columna, lo que genera "
                "este desajuste: cargar al menos un valor no nulo, o 0 en todas "
                "las columnas por igual, para esa hipótesis)."
            )
    return [list(fila) for fila in zip(*combos_por_columna)]


def calcular_base_combinada(
    base: Base,
    columnas: list[Columna],
    combos_por_columna: list[list[Combinacion]],
    suelo: Suelo,
    hormigon: Hormigon,
    acero: Acero,
    *,
    db: float = 0.016,
    db_espera: float | None = None,
    d_agg: float = 0.020,
    factores: FactoresProyecto | None = None,
    tipos_columna: list[str] | None = None,
    superficie_junta: str = "no_rugoso",
    confinamiento_anclaje: bool = True,
    confinamiento_dowels: bool = False,
    con_capa_limpieza: bool = True,
    troncos: list[Tronco | None] | None = None,
    verificar_tronco: bool = True,
) -> ResultadoBaseCombinada:
    """Calcula y verifica una base combinada de N columnas (ver docstring del
    módulo para el método). `combos_por_columna[i]` son las combinaciones de
    `columnas[i]` (generadas p. ej. con `calculo.combinaciones.generar_todas`
    a partir de las hipótesis propias de esa columna).

    verificar_tronco: si es False, NO se corre ninguna verificación del
    Bloque C (tronco) de ninguna columna, aunque se hayan pasado `troncos`;
    los troncos siguen aportando su peso propio estabilizante (vuelco y
    levantamiento B.9) y su cómputo/dibujo. Por defecto True (se verifica)."""
    validar_columnas_combinada(base, columnas)
    n_col = len(columnas)
    tipos_columna = tipos_columna or ["interior"] * n_col
    troncos = troncos or [None] * n_col
    db_espera = db_espera if db_espera is not None else db
    factores = factores or FactoresProyecto()

    filas = _emparejar_combos(combos_por_columna)
    trib = longitudes_tributarias(base, columnas)

    rc = ResultadoBaseCombinada(
        titulo=f"Base combinada {base.L:g}×{base.B:g}×{base.h:g} m "
               f"({n_col} columnas)",
        entrada={
            "base": base, "columnas": columnas, "suelo": suelo,
            "hormigon": hormigon, "acero": acero, "db": db,
            "factores": factores, "tipos_columna": tipos_columna,
            "superficie_junta": superficie_junta, "troncos": troncos,
            "verificar_tronco": verificar_tronco,
            "n_combos": len(filas), "trib": trib,
        },
    )

    d_x = est.altura_util(base, db, capa_inferior=True)
    d_y = est.altura_util(base, db, capa_inferior=False)

    hay_ultima = any(fila[0].es_ultima for fila in filas)
    if hay_ultima:
        rc.verif_ultima.append(est.verif_recubrimiento_minimo(
            base, db, con_capa_limpieza=con_capa_limpieza))
        rc.verif_ultima.append(est.verif_altura_util_min(d_x, base, db))

    As_espera = [est.armadura_espera_minima(col) for col in columnas]
    As_y_max = [0.0] * n_col       # transversal, por columna
    As_x_top_max = 0.0             # longitudinal, capa superior (hogging)
    As_x_bot_max = 0.0             # longitudinal, capa inferior (sagging)

    # --- Bloque C: cálculo estructural del tronco de columna, por columna ---
    # Chequeos que no dependen de la combinación, una sola vez por columna.
    if hay_ultima and verificar_tronco:
        hubo_traccion = any(fila[0].es_ultima and any(c.N <= 0 for c in fila) for fila in filas)
        for i, (col, tronco_i) in enumerate(zip(columnas, troncos)):
            if tronco_i is None:
                continue
            sufijo = f" — columna {i+1}"
            rc.verif_ultima.append(dataclasses.replace(
                est.verif_recubrimiento_tronco(tronco_i), nombre=f"C.1 Recubrimiento mínimo (tronco){sufijo}"))
            if tronco_i.n_barras_long > 0:
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_cuantia_minima_tronco(tronco_i, col),
                    nombre=f"C.2 Cuantía mínima de armadura longitudinal (tronco){sufijo}"))
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_cuantia_maxima_tronco(tronco_i, col),
                    nombre=f"C.2 Cuantía máxima de armadura longitudinal (tronco){sufijo}"))
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_n_barras_tronco(tronco_i),
                    nombre=f"C.3 Cantidad mínima de barras longitudinales (tronco){sufijo}"))
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_separacion_barras_tronco(tronco_i, col, d_agg),
                    nombre=f"C.4 Separación mínima de armadura longitudinal (tronco){sufijo}"))
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_estribos_tronco(tronco_i, col),
                    nombre=f"C.5 Separación de estribos (tronco){sufijo}"))
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_empalme_compresion_tronco(tronco_i, db_espera, hormigon, acero),
                    nombre=f"C.6 Empalme espera-tronco en compresión{sufijo}"))
                if hubo_traccion:
                    rc.verif_ultima.append(dataclasses.replace(
                        est.verif_empalme_traccion_tronco(tronco_i, db_espera, hormigon, acero),
                        nombre=f"C.6 Empalme espera-tronco en tracción, Clase B{sufijo}"))
            else:
                rc.verif_ultima.append(dataclasses.replace(
                    est.verif_esbeltez_pedestal_simple(tronco_i, col),
                    nombre=f"C.2 Esbeltez del pedestal de hormigón simple (tronco){sufijo}"))
            rc.verif_ultima.append(dataclasses.replace(
                est.verif_esbeltez_tronco(col, tronco_i),
                nombre=f"C.8 Esbeltez del tronco (columna corta){sufijo}"))

    for fila in filas:
        nombre_combo = fila[0].nombre
        if fila[0].es_servicio:
            # --- Bloque A: reutilizado sin cambios, con la resultante combinada ---
            N_columnas = sum(c.N for c in fila)
            if N_columnas + base.volumen * hormigon.peso_especifico \
                    + peso_relleno_combinada(base, columnas, suelo) > 0:
                esf = trasladar_combinada(fila, base, columnas, suelo, hormigon)
                pres = distribucion_presiones(esf, base)
                v_cap = geo.verif_capacidad_portante(esf, base, suelo, pres, factores)
                pasos_previos = (
                    pasos_traslado_combinada(fila, base, columnas, suelo, hormigon, esf)
                    + pasos_presiones(esf, base, pres)
                )
                v_cap = dataclasses.replace(v_cap, pasos=pasos_previos + v_cap.pasos)
                rc.verif_servicio.append(_tag(nombre_combo, v_cap))
                v_vuelco = geo.verif_vuelco(esf, base, factores)
                if v_vuelco.estado is Estado.NO_VERIFICA:
                    v_vuelco = _con_advertencia_armadura_superior(v_vuelco)
                rc.verif_servicio.append(_tag(nombre_combo, v_vuelco))
                rc.verif_servicio.append(_tag(nombre_combo, geo.verif_deslizamiento(
                    esf, base, suelo, pres, factores)))
                v_despegue = geo.verif_despegue(esf, base)
                if v_despegue.estado is Estado.NO_VERIFICA:
                    v_despegue = _con_advertencia_armadura_superior(v_despegue)
                rc.verif_servicio.append(_tag(nombre_combo, v_despegue))
                v_asent = geo.verif_asentamiento_total(esf, base, suelo, factores)
                if v_asent is not None:
                    rc.verif_servicio.append(_tag(nombre_combo, v_asent))
            else:
                rc.verif_servicio.append(_tag(nombre_combo, verif_levantamiento_combinada(
                    fila, base, columnas, suelo, hormigon, factores, troncos=troncos)))

        elif fila[0].es_ultima:
            N_columnas = sum(c.N for c in fila)
            Vu_h = [(c.Vx ** 2 + c.Vy ** 2) ** 0.5 for c in fila]

            if N_columnas > 0:
                q = campo_presion_mayorada_combinada(fila, base, columnas)
                # La malla 240×240 depende solo de `base` (no de la columna
                # ni de q); se calcula UNA vez por combinación y se reutiliza
                # en las N columnas (transversal + punzonado) en vez de
                # reconstruirla y reevaluar q en cada llamada.
                XC_240, YC_240, dA_240 = _grilla(base, n=240)
                grilla_240 = (XC_240, YC_240, dA_240, q(XC_240, YC_240))

                # --- (a) Transversal local, por columna ---
                limites = limites_tributarios(base, columnas)
                for i, (col, combo, tipo_col) in enumerate(zip(columnas, fila, tipos_columna)):
                    x_lo, x_hi = limites[i]

                    tronco_i = troncos[i]
                    if tronco_i is not None and verificar_tronco:
                        if tronco_i.n_barras_long > 0:
                            rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                                est.verif_flexocompresion_tronco(combo, col, tronco_i, hormigon, acero),
                                nombre=f"C.7 Flexocompresión biaxial (tronco) — columna {i+1}")))
                        else:
                            rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                                est.verif_compresion_pedestal_simple(combo, tronco_i, col, hormigon),
                                nombre=f"C.2 Compresión del pedestal de hormigón simple (tronco) — columna {i+1}")))

                    Mu_y = momento_transversal(q, base, col, x_lo, x_hi, grilla=grilla_240)
                    Vu_y = corte_transversal_Vu(q, base, col, d_y, x_lo, x_hi, grilla=grilla_240)
                    rf_y = est.dimensionar_flexion(Mu_y, trib[i], d_y, base, hormigon, acero)
                    As_y_max[i] = max(As_y_max[i], rf_y.As_adoptada)
                    v_flex_y = dataclasses.replace(
                        rf_y.verificacion,
                        nombre=f"{rf_y.verificacion.nombre} — transversal, columna {i+1}",
                    )
                    rc.verif_ultima.append(_tag(nombre_combo, v_flex_y))
                    v_corte_y = est.verif_corte_una_direccion(Vu_y, trib[i], d_y, hormigon)
                    v_corte_y = dataclasses.replace(
                        v_corte_y, nombre=f"{v_corte_y.nombre} — transversal, columna {i+1}")
                    rc.verif_ultima.append(_tag(nombre_combo, v_corte_y))

                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        est.verif_aplastamiento(combo.N, col, base, hormigon),
                        nombre=f"B.7 Aplastamiento — columna {i+1}")))
                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        est.verif_corte_friccion(
                            Vu_h[i], As_espera[i], combo.N, col, hormigon, acero,
                            superficie=superficie_junta, compresion_permanente=True),
                        nombre=f"B.7 Corte por fricción junta — columna {i+1}")))
                    ldc, pasos_ldc = est.ldc_compresion_con_pasos(
                        db_espera, hormigon, acero, confinada=confinamiento_dowels)
                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        est.verif_anclaje_compresion(ldc, base, pasos_ldc),
                        nombre=f"B.7 Anclaje en compresión (dowels) — columna {i+1}")))

                    ld, pasos_ld = est.ld_traccion_con_pasos(
                        db, hormigon, acero, confinamiento_favorable=confinamiento_anclaje)
                    v_anc_y = est.verif_anclaje(ld, base, col, "y", pasos_ld,
                                               db=db, horm=hormigon, acero=acero)
                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        v_anc_y, nombre=f"{v_anc_y.nombre} — columna {i+1}")))

                # --- Punzonado: individual por columna, o combinado por grupo
                # cuando los perímetros críticos de columnas vecinas se solapan ---
                d_pz = 0.5 * (d_x + d_y)
                for grupo in grupos_punzonado(base, columnas, d_pz):
                    if len(grupo) == 1:
                        i = grupo[0]
                        v_punz = est.verif_punzonado_biaxial(
                            fila[i], base, columnas[i], d_x, d_y, hormigon,
                            tipos_columna[i], campo=q, grilla=grilla_240)
                        v_punz = dataclasses.replace(
                            v_punz, nombre=f"{v_punz.nombre} — columna {i+1}")
                        rc.verif_ultima.append(_tag(nombre_combo, v_punz))
                    else:
                        v_punz = verif_punzonado_combinado(
                            fila, base, columnas, grupo, d_x, d_y, hormigon,
                            tipos_columna, q, grilla=grilla_240)
                        rc.verif_ultima.append(_tag(nombre_combo, v_punz))

                # --- (b) Longitudinal (viga entre columnas) ---
                diag = diagrama_longitudinal(q, base, columnas, fila)
                Mu_hog, Mu_sag = momentos_longitudinales_criticos(diag)
                Vu_x = corte_longitudinal_Vu(diag, base, columnas, d_x)

                rf_hog = est.dimensionar_flexion(Mu_hog, base.B, d_x, base, hormigon, acero)
                v_hog = dataclasses.replace(
                    rf_hog.verificacion,
                    nombre="B.4 Flexión longitudinal, capa superior (hogging entre columnas)")
                rc.verif_ultima.append(_tag(nombre_combo, v_hog))
                As_x_top_max = max(As_x_top_max, rf_hog.As_adoptada)

                rf_sag = est.dimensionar_flexion(Mu_sag, base.B, d_x, base, hormigon, acero)
                v_sag = dataclasses.replace(
                    rf_sag.verificacion,
                    nombre="B.4 Flexión longitudinal, capa inferior (sagging en voladizos)")
                rc.verif_ultima.append(_tag(nombre_combo, v_sag))
                As_x_bot_max = max(As_x_bot_max, rf_sag.As_adoptada)

                v_corte_x = est.verif_corte_una_direccion(Vu_x, base.B, d_x, hormigon)
                v_corte_x = dataclasses.replace(
                    v_corte_x, nombre=f"{v_corte_x.nombre} — longitudinal")
                rc.verif_ultima.append(_tag(nombre_combo, v_corte_x))

                # Anclaje de la armadura longitudinal, desde la cara exterior
                # de cada columna extrema (la primera y la última en x) hasta
                # el borde de la base.
                orden = _orden_columnas(columnas)
                i_izq, i_der = orden[0], orden[-1]
                ld, pasos_ld = est.ld_traccion_con_pasos(
                    db, hormigon, acero, confinamiento_favorable=confinamiento_anclaje)
                v_anc_izq = est.verif_anclaje(ld, base, columnas[i_izq], "x", pasos_ld,
                                              db=db, horm=hormigon, acero=acero)
                rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                    v_anc_izq, nombre=f"{v_anc_izq.nombre} — longitudinal, extremo izquierdo")))
                v_anc_der = est.verif_anclaje(ld, base, columnas[i_der], "x", pasos_ld,
                                              db=db, horm=hormigon, acero=acero)
                rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                    v_anc_der, nombre=f"{v_anc_der.nombre} — longitudinal, extremo derecho")))
            else:
                rc.verif_ultima.append(_tag(nombre_combo, verif_levantamiento_combinada(
                    fila, base, columnas, suelo, hormigon, factores, troncos=troncos)))

                # B.9 Flexión longitudinal invertida (viga entre columnas, peso
                # propio + relleno colgando de las columnas en tracción):
                # voladizos exteriores en hogging (arma superior), tramos
                # interiores entre columnas en sagging (arma inferior) — mismo
                # mecanismo que `estructural.momento_levantamiento_con_pasos`
                # para la zapata aislada, generalizado a N columnas reutilizando
                # `diagrama_longitudinal` con el peso propio como campo uniforme
                # (en vez de la presión de contacto, inexistente en este caso).
                w_dw = (hormigon.peso_especifico * base.h
                        + suelo.peso_especifico * base.suelo_sobre_base)
                pasos_dw = [
                    "Con ΣN_i ≤ 0 (tracción neta global, B.9) no hay reacción de "
                    "suelo: el peso propio de la base y el del relleno sobre ella "
                    "—carga gravitatoria uniforme w = γ_hormigón·h + γ_suelo·(Df−h) "
                    f"= {hormigon.peso_especifico:g}·{base.h:g} + "
                    f"{suelo.peso_especifico:g}·{base.suelo_sobre_base:g} "
                    f"= {w_dw:.2f} kPa— \"cuelga\" de las columnas (en tracción), "
                    "flexionando la viga longitudinal en sentido INVERTIDO al de "
                    "la presión de contacto habitual: los voladizos exteriores "
                    "(más allá de la primera/última columna) traccionan la cara "
                    "SUPERIOR (hogging) y los tramos entre columnas interiores "
                    "traccionan la cara INFERIOR (sagging), igual mecanismo que "
                    "en la zapata aislada (`estructural.momento_levantamiento_"
                    "con_pasos`) generalizado a N columnas. El peso del tronco de "
                    "columna no se incluye (no flexiona la viga).",
                    "Nota: a diferencia del caso de compresión, este diagrama no "
                    "está calibrado para cerrar en V=M≈0 en el borde derecho (el "
                    "peso resistente W y la tracción neta ΣN_i no son iguales en "
                    "general — su relación es precisamente el FS de "
                    "`verif_levantamiento_combinada`); los voladizos exteriores, "
                    "por ser un corte de cuerpo libre local, son válidos con "
                    "independencia de ese cierre; los tramos interiores son una "
                    "simplificación adicional del método rígido.",
                ]

                q_dw = campo_peso_propio_uniforme_combinada(base, hormigon, suelo)
                diag_dw = diagrama_longitudinal(q_dw, base, columnas, fila)
                Mu_hog_dw, Mu_sag_dw = momentos_longitudinales_criticos(diag_dw)

                rf_hog_dw = est.dimensionar_flexion(Mu_hog_dw, base.B, d_x, base, hormigon, acero)
                v_hog_dw = dataclasses.replace(
                    rf_hog_dw.verificacion,
                    nombre="B.9 Flexión longitudinal, armadura superior "
                           "(levantamiento, voladizos exteriores)",
                    pasos=pasos_dw + rf_hog_dw.verificacion.pasos[1:])
                rc.verif_ultima.append(_tag(nombre_combo, v_hog_dw))
                As_x_top_max = max(As_x_top_max, rf_hog_dw.As_adoptada)

                rf_sag_dw = est.dimensionar_flexion(Mu_sag_dw, base.B, d_x, base, hormigon, acero)
                v_sag_dw = dataclasses.replace(
                    rf_sag_dw.verificacion,
                    nombre="B.9 Flexión longitudinal, armadura inferior "
                           "(levantamiento, tramos entre columnas)",
                    pasos=pasos_dw + rf_sag_dw.verificacion.pasos[1:])
                rc.verif_ultima.append(_tag(nombre_combo, v_sag_dw))
                As_x_bot_max = max(As_x_bot_max, rf_sag_dw.As_adoptada)

                for i, (col, combo) in enumerate(zip(columnas, fila)):
                    tronco_i = troncos[i]
                    if tronco_i is not None and verificar_tronco:
                        if tronco_i.n_barras_long > 0:
                            rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                                est.verif_flexocompresion_tronco(combo, col, tronco_i, hormigon, acero),
                                nombre=f"C.7 Flexocompresión biaxial (tronco) — columna {i+1}")))
                        else:
                            rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                                est.verif_compresion_pedestal_simple(combo, tronco_i, col, hormigon),
                                nombre=f"C.2 Compresión del pedestal de hormigón simple (tronco) — columna {i+1}")))
                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        est.verif_corte_friccion(
                            Vu_h[i], As_espera[i], combo.N, col, hormigon, acero,
                            superficie=superficie_junta, compresion_permanente=False),
                        nombre=f"B.7 Corte por fricción junta — columna {i+1}")))
                    ld_e, pasos_ld_e = est.ld_traccion_con_pasos(
                        db_espera, hormigon, acero,
                        confinamiento_favorable=confinamiento_dowels)
                    tronco_i = troncos[i]
                    rc.verif_ultima.append(_tag(nombre_combo, dataclasses.replace(
                        est.verif_anclaje_traccion_espera(
                            ld_e, base, pasos_ld_e,
                            db=db_espera, horm=hormigon, acero=acero,
                            con_gancho=bool(tronco_i and tronco_i.gancho_espera),
                            confinamiento_favorable=confinamiento_dowels),
                        nombre=f"B.9 Anclaje en tracción de la espera — columna {i+1}")))

    # B.8 — separación de armadura (con la As finalmente adoptada).
    n_barras_y, separacion_y = [], []
    for i in range(n_col):
        n_y, s_y = est.separacion_barras(As_y_max[i], trib[i], db, base.recubrimiento)
        n_barras_y.append(n_y)
        separacion_y.append(s_y)
        v_max = est.verif_separacion_maxima(s_y, base, seccion_critica=True)
        v_min = est.verif_separacion_minima(s_y, db, d_agg)
        rc.verif_ultima.append(dataclasses.replace(
            v_max, nombre=f"{v_max.nombre} (transversal, columna {i+1})"))
        rc.verif_ultima.append(dataclasses.replace(
            v_min, nombre=f"{v_min.nombre} (transversal, columna {i+1})"))

    n_top, s_top = est.separacion_barras(As_x_top_max, base.B, db, base.recubrimiento)
    n_bot, s_bot = est.separacion_barras(As_x_bot_max, base.B, db, base.recubrimiento)
    for etiqueta, (n, s) in {
        "longitudinal superior": (n_top, s_top),
        "longitudinal inferior": (n_bot, s_bot),
    }.items():
        v_max = est.verif_separacion_maxima(s, base, seccion_critica=True)
        v_min = est.verif_separacion_minima(s, db, d_agg)
        rc.verif_ultima.append(dataclasses.replace(
            v_max, nombre=f"{v_max.nombre} ({etiqueta})"))
        rc.verif_ultima.append(dataclasses.replace(
            v_min, nombre=f"{v_min.nombre} ({etiqueta})"))

    ldh, _pasos_ldh = est.ldh_traccion_con_pasos(db, hormigon, acero)
    patilla = est.patilla_gancho_90(db)

    rc.armaduras = {
        "As_y": As_y_max, "espera": As_espera,
        "As_x_top": As_x_top_max, "As_x_bot": As_x_bot_max,
        "d_x": d_x, "d_y": d_y,
        "n_barras_top": n_top, "separacion_top": s_top,
        "n_barras_bot": n_bot, "separacion_bot": s_bot,
        "n_barras_y": n_barras_y, "separacion_y": separacion_y,
        "trib": trib,
        "ldh": ldh, "patilla": patilla,
    }
    rc.combinaciones = [c for fila in filas for c in fila]
    return rc
