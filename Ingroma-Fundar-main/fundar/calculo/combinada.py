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

     b) Flexión/corte LONGITUDINAL (eje x, acción de "viga" cargada por las
        N columnas): la reacción neta del suelo (`contacto.CampoPresion`, con el
        ancho completo B) y las columnas como cargas concentradas en su x dan
        V(x) y M(x) por equilibrio de la parte de la base que queda a la
        izquierda de cada corte, con integrales exactas del campo de presión
        (`esfuerzos_viga`). El momento que tracciona la cara superior (entre
        columnas) arma la capa SUPERIOR; el que tracciona la inferior, la
        INFERIOR. El corte crítico se evalúa a 'd' de cada cara de columna.
        Reutiliza `dimensionar_flexion`/`verif_corte_una_direccion` con b = base.B.

     c) Aplastamiento, corte por fricción y anclaje de la espera: fenómenos
        LOCALES a cada columna; se reutiliza `estructural.verifs_transferencia`
        con la solicitación propia de cada una.

     d) Punzonado: LOCAL a cada columna mientras su perímetro crítico (a d/2
        de la cara) no se superponga con el de una vecina (se reutiliza
        `estructural.verif_punzonado_biaxial` con el campo de presión de toda la
        base). Cuando la distancia libre entre caras es MENOR que 'd', las
        columnas se agrupan (`grupos_punzonado`) y se verifica un único
        perímetro alrededor del rectángulo que las envuelve
        (`verif_punzonado_combinado`), con el corte y el momento desbalanceado
        de todo el grupo respecto de su centro. Es la simplificación habitual
        (Bowles cap. 15; PCA *Notes on ACI 318*) para no modelar el "8" exacto.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

from ..core.geometria import Base, Columna, Tronco, validar_columna_en_base
from ..core.materiales import Hormigon, Acero
from ..core.normativa import ref
from ..core.parametros import FactoresProyecto
from ..core.resultado import Verificacion, Estado, verificacion_gobernante
from ..core.solicitaciones import Combinacion, EsfuerzosFundacion
from ..core.suelo import Suelo
from .contacto import CampoPresion, campo_neto
from .pipeline import con_pasos, verifs_servicio
from .presiones import distribucion_presiones, pasos_presiones
from .traslado import pasos_pie_de_tronco, referir_a_la_base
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
    combos: list[Combinacion], base: Base, columnas: list[Columna], suelo: Suelo, hormigon: Hormigon,
) -> EsfuerzosFundacion:
    """Traslada al plano de fundación las cargas de las N columnas, reducidas
    a UNA resultante (N_total, e_x, e_y respecto del centro de la base),
    generalizando `traslado.trasladar` por suma sobre columnas.

    combos[i] son las solicitaciones de columnas[i] (mismo orden), en la cara
    superior de la base.
    """
    W = base.volumen * hormigon.peso_especifico + peso_relleno_combinada(base, columnas, suelo)
    N_columnas, Mx, My = resultante_en_fundacion(combos, base, columnas)
    N_total = N_columnas + W
    if N_total <= 0:
        raise ValueError(
            "N_total <= 0: no hay compresión neta sobre el suelo (¿tracción/"
            "levantamiento?). Caso a tratar aparte (ver `verif_levantamiento_combinada`)."
        )
    return EsfuerzosFundacion(
        N_total=N_total, e_x=My / N_total, e_y=Mx / N_total,
        Vx=sum(c.Vx for c in combos), Vy=sum(c.Vy for c in combos), origen=combos[0].nombre,
    )


def pasos_traslado_combinada(
    combos: list[Combinacion], base: Base, columnas: list[Columna],
    suelo: Suelo, hormigon: Hormigon, esf: EsfuerzosFundacion,
) -> list[str]:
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
        f"Peso del relleno (descontando la huella de las columnas): "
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
        f"{Nu_traccion:.1f} kN (suma de las columnas). Se verifica el equilibrio "
        "global al levantamiento.",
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
def resultante_en_fundacion(
    combos: list[Combinacion], base: Base, columnas: list[Columna],
) -> tuple[float, float, float]:
    """(ΣN [kN], ΣMx, ΣMy [kN·m]) de las cargas de todas las columnas respecto del
    centro de la base, en el plano de fundación."""
    momentos = [est.momentos_en_fundacion(c, base, col) for c, col in zip(combos, columnas)]
    return sum(c.N for c in combos), sum(m[0] for m in momentos), sum(m[1] for m in momentos)


def campo_presion_mayorada_combinada(
    combos: list[Combinacion], base: Base, columnas: list[Columna], suelo: Suelo, hormigon: Hormigon,
) -> CampoPresion | None:
    """Reacción neta del suelo bajo las cargas mayoradas de todas las columnas (ver
    `contacto.campo_neto`), o None si la base se levanta o vuelca. `combos` van en la
    cara superior de la base (`traslado.referir_a_la_base`)."""
    W = base.volumen * hormigon.peso_especifico + peso_relleno_combinada(base, columnas, suelo)
    return campo_neto(*resultante_en_fundacion(combos, base, columnas), base.L, base.B, combos[0].factor_D * W)


# ---------------------------------------------------------------------------
# Flexión / corte LONGITUDINAL (acción de viga entre columnas)
# ---------------------------------------------------------------------------
@dataclass
class DiagramaLongitudinal:
    xs: list[float]
    V: list[float]   # kN, corte
    M: list[float]   # kN·m, momento (+ = tracciona la cara inferior)


def esfuerzos_viga(
    x: float, campo: CampoPresion, base: Base, columnas: list[Columna], combos: list[Combinacion],
    *, incluir_columna_en_x: bool = True,
) -> tuple[float, float]:
    """(V, M) exactos en la sección x de la viga longitudinal, por equilibrio de la
    parte izquierda: la presión neta q en todo el ancho B empuja hacia arriba y cada
    columna aplica, en su eje, la carga descendente Nu y el momento My + Vx·h.

    incluir_columna_en_x: en el eje de una columna V y M tienen un salto; False da
        el valor de la izquierda."""
    F, X, _ = campo.integrar(-base.L / 2.0, x, -base.B / 2.0, base.B / 2.0)
    V, M = F, F * x - X
    for col, combo in zip(columnas, combos):
        if col.pos_x < x or (incluir_columna_en_x and col.pos_x == x):
            V -= combo.N
            M += combo.My + combo.Vx * base.h - combo.N * (x - col.pos_x)
    return V, M


def diagrama_longitudinal(
    campo: CampoPresion, base: Base, columnas: list[Columna], combos: list[Combinacion], n: int = 60,
) -> DiagramaLongitudinal:
    """Diagramas V(x), M(x) de la viga longitudinal (eje x, ancho completo B).

    Cada punto es exacto (`esfuerzos_viga`). Se evalúan n + 1 secciones repartidas,
    las caras y los dos lados del eje de cada columna y, donde V cambia de signo, la
    sección de momento extremo. Como el campo equilibra a las columnas y al peso
    propio, V y M vuelven a 0 en el borde derecho.
    """
    L2 = base.L / 2.0
    secciones = {-L2 + base.L * k / n: True for k in range(n + 1)}
    for col in columnas:
        secciones.update({col.cara_x_neg: True, col.cara_x_pos: True})
        secciones.pop(col.pos_x, None)
    pares = [(x, True) for x in secciones] + [(col.pos_x, lado) for col in columnas for lado in (False, True)]

    def evaluar(x: float, lado: bool) -> tuple[float, float, float]:
        return (x, *esfuerzos_viga(x, campo, base, columnas, combos, incluir_columna_en_x=lado))

    puntos = [evaluar(x, lado) for x, lado in sorted(pares)]
    con_extremos = [puntos[0]]
    for (x1, V1, _m1), p2 in zip(puntos, puntos[1:]):
        x2, V2, _m2 = p2
        if x2 > x1 and V1 * V2 < 0.0:
            con_extremos.append(evaluar(x1 + (x2 - x1) * V1 / (V1 - V2), True))
        con_extremos.append(p2)
    xs, V, M = zip(*con_extremos)
    return DiagramaLongitudinal(xs=list(xs), V=list(V), M=list(M))


def momentos_longitudinales_criticos(
    diag: DiagramaLongitudinal, columnas: list[Columna],
) -> tuple[float, float]:
    """Devuelve (Mu_hog, Mu_sag): máximo momento negativo (|valor|, tracciona la cara
    superior) y máximo positivo (tracciona la inferior), desde las caras de columna
    hacia afuera (sección crítica del art. 13.2.7.1): dentro del ancho de la columna,
    el pico bajo la carga puntual es solo del modelo."""
    M = [m for x, m in zip(diag.xs, diag.M)
         if not any(c.cara_x_neg + 1e-9 < x < c.cara_x_pos - 1e-9 for c in columnas)]
    return max(-min(M), 0.0), max(max(M), 0.0)


def corte_longitudinal_Vu(
    campo: CampoPresion, base: Base, columnas: list[Columna], combos: list[Combinacion], d: float,
) -> float:
    """Vu [kN] envolvente en las secciones críticas, a 'd' de cada cara de columna
    (art. 13.2.7.2). Una sección a menos de 'd' de OTRA columna no es crítica: la
    carga llega directo por el puntal. Si no queda ninguna, Vu = 0 (gobierna el
    punzonado)."""
    secciones = [x for c in columnas for x in (c.cara_x_neg - d, c.cara_x_pos + d)]
    return max((abs(esfuerzos_viga(x, campo, base, columnas, combos)[0])
                for x in secciones
                if abs(x) < base.L / 2.0
                and not any(c.cara_x_neg - d + 1e-9 < x < c.cara_x_pos + d - 1e-9 for c in columnas)),
               default=0.0)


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
    tipos_columna: list[str], campo: CampoPresion,
) -> Verificacion:
    """Punzonado con perímetro crítico ÚNICO para un grupo de columnas próximas
    (`grupos_punzonado`): se reemplazan por una columna equivalente, el rectángulo
    que las envuelve, con la suma de sus cargas referidas a su centro, y se aplica
    `estructural.verif_punzonado_biaxial` (simplificación habitual de la figura en
    "8", Bowles cap. 15).
    """
    cols = [columnas[i] for i in indices_grupo]
    combos = [fila[i] for i in indices_grupo]
    x_lo, x_hi = min(c.cara_x_neg for c in cols), max(c.cara_x_pos for c in cols)
    y_lo, y_hi = min(c.cara_y_neg for c in cols), max(c.cara_y_pos for c in cols)
    equivalente = Columna(bx=x_hi - x_lo, by=y_hi - y_lo, pos_x=(x_lo + x_hi) / 2.0, pos_y=(y_lo + y_hi) / 2.0)
    combo = dataclasses.replace(
        combos[0],
        N=sum(c.N for c in combos), Vx=sum(c.Vx for c in combos), Vy=sum(c.Vy for c in combos),
        Mx=sum(c.Mx + c.N * (col.pos_y - equivalente.pos_y) for c, col in zip(combos, cols)),
        My=sum(c.My + c.N * (col.pos_x - equivalente.pos_x) for c, col in zip(combos, cols)),
    )
    tipo = max((tipos_columna[i] for i in indices_grupo), key=est.ORDEN_TIPO_COLUMNA.__getitem__)
    v = est.verif_punzonado_biaxial(combo, base, equivalente, d_x, d_y, hormigon, campo, tipo)

    nombres = ", ".join(f"columna {i+1}" for i in indices_grupo)
    d = 0.5 * (d_x + d_y)
    pasos = [
        f"Columnas próximas ({nombres}): la distancia libre entre caras vecinas es menor que d = "
        f"{d*1000:.0f} mm, así que sus perímetros críticos se superponen. Se verifica un único perímetro "
        f"alrededor del rectángulo que las envuelve: {equivalente.bx:.3f} × {equivalente.by:.3f} m, con "
        f"centro en ({equivalente.pos_x:+.3f}; {equivalente.pos_y:+.3f}) m (simplificación habitual, "
        "Bowles cap. 15).",
        "Cargas del grupo referidas a ese centro: Nu = ΣNu,i = "
        f"{combo.N:.1f} kN; My = Σ[My,i + Nu,i·(x_i − x_c)] = {combo.My:.1f} kN·m; "
        f"Mx = Σ[Mx,i + Nu,i·(y_i − y_c)] = {combo.Mx:.1f} kN·m.",
    ]
    return dataclasses.replace(
        v, nombre=f"B.3 Punzonado combinado (perímetro único) — {nombres}", pasos=pasos + v.pasos)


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
        return verificacion_gobernante(self.verificaciones)


def _tag(nombre_combo: str, v: Verificacion) -> Verificacion:
    return dataclasses.replace(v, combinacion=nombre_combo)


def _de_columna(i: int, verifs: list[Verificacion]) -> list[Verificacion]:
    """Agrega al nombre de cada verificación la columna a la que pertenece."""
    return [dataclasses.replace(v, nombre=f"{v.nombre} — columna {i+1}") for v in verifs]


_NOMBRE_LONGITUDINAL = {
    "sup": "B.4 Flexión longitudinal, capa superior (entre columnas)",
    "inf": "B.4 Flexión longitudinal, capa inferior (voladizos)",
}
_PASO_VIGA = (
    "Acción de viga longitudinal: la presión neta del suelo, integrada en el ancho B, carga la viga hacia "
    "arriba y cada columna aplica en su eje la carga Nu y el momento My + Vx·h. V(x) y M(x) salen del "
    "equilibrio de la parte izquierda y cierran en cero en el borde derecho."
)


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
                "Las combinaciones de cada columna no coinciden "
                f"(columna 1: {nombres_0}; columna {i}: {nombres_i}). Generarlas juntas con "
                "`combinaciones.generar_todas_columnas`."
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

    # Cargas en la cara superior de la base (pie del tronco, si lo hay).
    filas_pie = [[referir_a_la_base(c, t, col, hormigon) for c, t, col in zip(fila, troncos, columnas)]
                 for fila in filas]
    ultimas = [(fila, pie) for fila, pie in zip(filas, filas_pie) if fila[0].es_ultima]
    if ultimas:
        rc.verif_ultima.append(est.verif_recubrimiento_minimo(
            base, db, con_capa_limpieza=con_capa_limpieza))
        rc.verif_ultima.append(est.verif_altura_util_min(d_x, base, db))

    As_espera = [est.armadura_espera([pie[i] for _fila, pie in ultimas], col, acero, superficie_junta)
                 for i, col in enumerate(columnas)]
    limites = limites_tributarios(base, columnas)
    orden = _orden_columnas(columnas)
    # Transversal por columna y longitudinal por capa; nunca menos que la mínima.
    As_y_max = [est.armadura_minima(b, base) for b in trib]
    As_x_max = {"sup": est.armadura_minima(base.B, base), "inf": est.armadura_minima(base.B, base)}

    # --- Bloque C: chequeos del tronco que no dependen de la combinación ---
    if ultimas and verificar_tronco:
        for i, (col, tronco_i) in enumerate(zip(columnas, troncos)):
            if tronco_i is not None:
                rc.verif_ultima += _de_columna(i, est.verifs_tronco(
                    tronco_i, col, hormigon, acero, db_espera=db_espera, d_agg=d_agg,
                    hay_traccion=any(est.es_traccion(pie[i]) for _fila, pie in ultimas)))

    # Envolvente de los momentos inferiores en las caras de columna, para el anclaje (B.6):
    # transversal de cada columna y longitudinal en los dos extremos.
    Mu_caras_y = [(0.0, 0.0)] * n_col
    primera, ultima = columnas[orden[0]], columnas[orden[-1]]
    Mu_extremos = (0.0, 0.0)

    W_base = base.volumen * hormigon.peso_especifico
    W_relleno = peso_relleno_combinada(base, columnas, suelo)

    for fila, pie in zip(filas, filas_pie):
        nombre_combo = fila[0].nombre
        N_columnas = sum(c.N for c in pie)
        previos_tronco = [
            f"Columna {i+1} — {paso.strip()}"
            for i, (c, p, t) in enumerate(zip(fila, pie, troncos)) for paso in pasos_pie_de_tronco(c, p, t)]
        if fila[0].es_servicio:
            # --- Bloque A, con la resultante de todas las columnas ---
            if N_columnas + W_base + W_relleno > 0:
                esf = trasladar_combinada(pie, base, columnas, suelo, hormigon)
                pres = distribucion_presiones(esf, base)
                rc.verif_servicio += [_tag(nombre_combo, v) for v in verifs_servicio(
                    esf, base, suelo, pres, factores,
                    pasos_previos=(previos_tronco
                                   + pasos_traslado_combinada(pie, base, columnas, suelo, hormigon, esf)
                                   + pasos_presiones(esf, base, pres)))]
            else:
                rc.verif_servicio.append(_tag(nombre_combo, verif_levantamiento_combinada(
                    fila, base, columnas, suelo, hormigon, factores, troncos=troncos)))
            continue

        # --- Bloques B y C ---
        verifs: list[Verificacion] = []
        if N_columnas <= 0:
            verifs.append(verif_levantamiento_combinada(
                fila, base, columnas, suelo, hormigon, factores, troncos=troncos))

        # Fenómenos locales de cada columna: tronco y junta columna-base.
        for i, col in enumerate(columnas):
            locales = est.verifs_transferencia(
                pie[i], base, col, hormigon, acero, As_espera[i], db_espera=db_espera, db_flexion=db,
                superficie_junta=superficie_junta, confinamiento_dowels=confinamiento_dowels,
                tronco=troncos[i])
            if troncos[i] is not None and verificar_tronco:
                locales.append(est.verif_resistencia_tronco(fila[i], troncos[i], col, hormigon, acero))
            verifs += _de_columna(i, locales)

        # Contacto con el suelo, con el peso propio que acompaña a la combinación.
        campo = campo_presion_mayorada_combinada(pie, base, columnas, suelo, hormigon)
        gW = pie[0].factor_D * (W_base + W_relleno)
        if N_columnas + gW > 0.0 and (campo is None or campo.hay_despegue):
            verifs.append(est.verif_estabilidad_vuelco(
                *resultante_en_fundacion(pie, base, columnas), gW, pie[0].factor_D, base))
        if campo is not None:
            previos = previos_tronco + [est.paso_campo(N_columnas, campo, base)]

            # --- (a) Transversal local, por columna ---
            for i, col in enumerate(columnas):
                Mu_y, Mu_sup = est.momentos_mayorados(campo, base, col, "y", limites[i])
                Mu_caras_y[i] = tuple(map(max, Mu_caras_y[i], est.momentos_en_caras(campo, base, col, "y", limites[i])))
                Vu_y = est.corte_una_direccion_Vu(campo, base, col, d_y, "y", limites[i])
                rf_y = est.dimensionar_flexion(Mu_y, trib[i], d_y, base, hormigon, acero)
                As_y_max[i] = max(As_y_max[i], rf_y.As_adoptada)
                locales = [rf_y.verificacion, est.verif_corte_una_direccion(Vu_y, trib[i], d_y, hormigon)]
                if Mu_sup > 0.0:
                    locales.append(est.cara_superior_sin_armar(Mu_sup, trib[i], base, hormigon, "y"))
                verifs += [con_pasos(previos, dataclasses.replace(
                    v, nombre=f"{v.nombre} — transversal, columna {i+1}")) for v in locales]

            # --- Punzonado: individual por columna, o combinado por grupo
            # cuando los perímetros críticos de columnas vecinas se solapan ---
            for grupo in grupos_punzonado(base, columnas, 0.5 * (d_x + d_y)):
                if len(grupo) == 1:
                    i = grupo[0]
                    verifs += [con_pasos(previos, v) for v in _de_columna(i, [est.verif_punzonado_biaxial(
                        pie[i], base, columnas[i], d_x, d_y, hormigon, campo, tipos_columna[i])])]
                else:
                    verifs.append(con_pasos(previos, verif_punzonado_combinado(
                        pie, base, columnas, grupo, d_x, d_y, hormigon, tipos_columna, campo)))

            # --- (b) Longitudinal (viga entre columnas) ---
            diag = diagrama_longitudinal(campo, base, columnas, pie)
            Mu_hog, Mu_sag = momentos_longitudinales_criticos(diag, columnas)
            Mu_extremos = tuple(max(Mu, esfuerzos_viga(x, campo, base, columnas, pie)[1])
                                for Mu, x in zip(Mu_extremos, (primera.cara_x_neg, ultima.cara_x_pos)))
            for Mu, capa in ((Mu_hog, "sup"), (Mu_sag, "inf")):
                rf = est.dimensionar_flexion(Mu, base.B, d_x, base, hormigon, acero)
                As_x_max[capa] = max(As_x_max[capa], rf.As_adoptada)
                verifs.append(con_pasos(previos + [_PASO_VIGA], dataclasses.replace(
                    rf.verificacion, nombre=_NOMBRE_LONGITUDINAL[capa], pasos=[
                        f"Momento máximo del diagrama M(x) que tracciona la cara "
                        f"{'superior' if capa == 'sup' else 'inferior'}: Mu = {Mu:.1f} kN·m.",
                        *rf.verificacion.pasos[1:]])))
            v_corte_x = est.verif_corte_una_direccion(
                corte_longitudinal_Vu(campo, base, columnas, pie, d_x), base.B, d_x, hormigon)
            verifs.append(con_pasos(previos + [_PASO_VIGA], dataclasses.replace(
                v_corte_x, nombre=f"{v_corte_x.nombre} — longitudinal", pasos=[
                    f"Corte máximo del diagrama V(x) a una distancia d de las caras de columna (art. "
                    f"13.2.7.2): Vu = {v_corte_x.demanda:.1f} kN.", *v_corte_x.pasos[1:]])))
        rc.verif_ultima += [_tag(nombre_combo, v) for v in verifs]

    # --- B.6 Anclaje de la armadura inferior ---
    if ultimas:
        for i, col in enumerate(columnas):
            rc.verif_ultima += _de_columna(i, [est.verif_anclaje(
                base, col, "y", db, hormigon, acero, confinamiento_anclaje, Mu_caras=Mu_caras_y[i], ancho=trib[i])])
        for col, extremo, Mu_caras in ((primera, "izquierdo", (Mu_extremos[0], math.inf)),
                                       (ultima, "derecho", (math.inf, Mu_extremos[1]))):
            v = est.verif_anclaje(base, col, "x", db, hormigon, acero, confinamiento_anclaje, Mu_caras=Mu_caras)
            rc.verif_ultima.append(dataclasses.replace(
                v, nombre=f"{v.nombre} — longitudinal, extremo {extremo}"))

    # B.8 — barras y separación, con la As finalmente adoptada.
    s_max = est.separacion_maxima(base)
    capas = [(As_y_max[i], trib[i], f"transversal, columna {i+1}") for i in range(n_col)]
    capas += [(As_x_max["sup"], base.B, "longitudinal superior"),
              (As_x_max["inf"], base.B, "longitudinal inferior")]
    barras = []
    for As, ancho, etiqueta in capas:
        n, sep, pasos_barras = est.separacion_barras(As, ancho, db, base.recubrimiento, s_max)
        barras.append((n, sep))
        for v in (est.verif_separacion_maxima(sep, base), est.verif_separacion_minima(sep, db, d_agg)):
            rc.verif_ultima.append(con_pasos(pasos_barras, dataclasses.replace(v, nombre=f"{v.nombre} ({etiqueta})")))

    ldh, _ = est.ldh_traccion_con_pasos(db, hormigon, acero, base.recubrimiento, base.recubrimiento)
    rc.armaduras = {
        "As_y": As_y_max, "espera": As_espera,
        "As_x_top": As_x_max["sup"], "As_x_bot": As_x_max["inf"],
        "d_x": d_x, "d_y": d_y,
        "n_barras_top": barras[n_col][0], "separacion_top": barras[n_col][1],
        "n_barras_bot": barras[n_col + 1][0], "separacion_bot": barras[n_col + 1][1],
        "n_barras_y": [n for n, _s in barras[:n_col]], "separacion_y": [s for _n, s in barras[:n_col]],
        "trib": trib,
        "ldh": ldh, "patilla": est.patilla_gancho_90(db),
    }
    rc.combinaciones = [c for fila in filas for c in fila]
    return rc
