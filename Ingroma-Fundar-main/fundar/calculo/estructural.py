"""
Bloque B — Verificaciones estructurales H°A° (cargas MAYORADAS), CIRSOC 201-2025.

Implementado en este módulo:
  B.1  Altura útil / recubrimiento        altura_util, verif_altura_util_min
  B.2  Corte en una dirección             verif_corte_una_direccion
  B.3  Punzonado biaxial                  verif_punzonado_biaxial
  B.4  Flexión (armadura)                 dimensionar_flexion, momento_mayorado
  B.5  Cuantía mínima / controlada tracc. (dentro de dimensionar_flexion)
  B.6  Anclaje en tracción                longitud_desarrollo_traccion, verif_anclaje
  B.7  Transferencia columna-base         verif_aplastamiento, armadura_espera_minima,
                                          longitud_desarrollo_compresion, verif_corte_friccion
  B.8  Separación de armadura             separacion_barras, verif_separacion_minima/maxima
  B.9  Levantamiento (Nu ≤ 0, tracción)   verif_levantamiento, verif_anclaje_traccion_espera
  Distribución en franja central (bases rectangulares, art. 13.3.3.3): distribucion_franja_central

Bloque C — Tronco de columna (pedestal), sobre la MISMA sección de `Columna`:
  C.1  Recubrimiento                      verif_recubrimiento_tronco
  C.2  Cuantía longitudinal / pedestal simple
                                           verif_cuantia_minima_tronco, verif_cuantia_maxima_tronco,
                                           verif_esbeltez_pedestal_simple, verif_compresion_pedestal_simple
  C.3  Cantidad mínima de barras           verif_n_barras_tronco
  C.4  Separación armadura longitudinal    verif_separacion_barras_tronco
  C.5  Estribos                            verif_estribos_tronco
  C.6  Empalme espera-tronco               verif_empalme_compresion_tronco, verif_empalme_traccion_tronco
  C.7  Flexocompresión (biaxial)           verif_flexocompresion_tronco
  C.8  Esbeltez                            verif_esbeltez_tronco

Caso de tracción/levantamiento (Nu ≤ 0, art. B.9): cuando la combinación
mayorada da axial neto de tracción en el arranque de columna, no hay
reacción de suelo que equilibrar (la base tiende a levantarse, no a
apoyarse), así que los chequeos B.2/B.3/B.4/B.7-aplastamiento —que parten
de un campo de presión de contacto— no aplican para esa combinación
(`es_traccion`). En su lugar se verifica el equilibrio global al
levantamiento (peso propio + relleno resisten la tracción, B.9) y el
anclaje en tracción de la armadura de espera. El pipeline (`pipeline.py`)
hace este ruteo por combinación.

Bases normativas (CIRSOC 201-2025):
  - Presión reactiva de diseño: cargas mayoradas / área (C 13.2.6.3).
  - Sección crítica de Mu: cara de la columna (art. 13.2.7.1, Tabla).
  - Sección crítica de corte 1 dir: a 'd' de la cara (art. 13.2.7.2).
  - Vc = 0.17·λ·√f'c·bw·d para bases (art. 13.2.6.2(a)); √f'c ≤ 8.3 MPa (22.5.3.1).
  - Bloque rectangular y β1: art. 22.2.2.4 (Tabla 22.2.2.4.3).
  - Altura útil inferior ≥ 150 mm: art. 13.3.1.2.
  - φ: flexión (controlada por tracción) 0.90; corte 0.75 (Cap. 21).

Unidades: fuerzas kN, longitudes m, presiones kPa, momentos kN·m, f'c/fy MPa.
Internamente las fórmulas seccionales usan mm y N (nativo ACI/CIRSOC) y se
convierten en la frontera.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ..core.geometria import Base, Columna, Tronco
from ..core.materiales import Hormigon, Acero
from ..core.normativa import ref
from ..core.parametros import (
    PHI_FLEXION_TRACCION,
    PHI_CORTE,
    PHI_APLASTAMIENTO,
    PHI_COMPRESION_CONTROLADA_ESTRIBOS,
    PHI_PEDESTAL_SIMPLE,
    LAMBDA_PESO_NORMAL,
    EPS_CONTROL_TRACCION,
    ESBELTEZ_LIMITE_TRONCO,
    CUANTIA_MIN_COLUMNA,
    CUANTIA_MAX_COLUMNA,
    N_BARRAS_MIN_COLUMNA_ESTRIBOS,
    FactoresProyecto,
    REC_FUNDACION_CON_LIMPIEZA_CONTROL,
    REC_FUNDACION_CON_LIMPIEZA_OTROS,
    REC_SUELO_DB_MAYOR16_CONTROL,
    REC_SUELO_DB_MAYOR16_OTROS,
    REC_SUELO_DB_MENOR_IGUAL16_CONTROL,
    REC_SUELO_DB_MENOR_IGUAL16_OTROS,
)
from ..core.resultado import Verificacion
from ..core.solicitaciones import Combinacion, EsfuerzosFundacion
from ..core.suelo import Suelo
from .presiones import esta_en_kern, _despegue_biaxial
from .traslado import peso_propio_base, peso_relleno, peso_tronco

# Límite de √f'c para corte (art. 22.5.3.1): 8.3 MPa -> f'c efectivo ≤ 68.89 MPa.
_RAIZ_FC_MAX = 8.3
# Altura útil mínima (art. 13.3.1.2) [m].
_D_MIN = 0.150


# ---------------------------------------------------------------------------
# B.1 — Altura útil
# ---------------------------------------------------------------------------
def altura_util(base: Base, db: float, capa_inferior: bool = True) -> float:
    """Altura útil d [m] de una de las dos capas de armadura.

    db: diámetro de barra supuesto [m].
    capa_inferior=True: barras de la capa más baja (mayor d).
    capa_inferior=False: barras de la capa superior (perpendicular), d menor
        en un diámetro.
    """
    d = base.h - base.recubrimiento - db / 2.0
    if not capa_inferior:
        d -= db
    return d


def verif_altura_util_min(
    d: float, base: Base | None = None, db: float | None = None,
) -> Verificacion:
    """B.1 — Altura útil ≥ 150 mm (art. 13.3.1.2). demanda=150 mm, capacidad=d.

    base, db (opcionales): si se pasan, el desarrollo muestra cómo se obtuvo
    d a partir del canto, el recubrimiento y el diámetro de barra.
    """
    pasos = []
    if base is not None and db is not None:
        pasos.append(
            "Altura útil de la capa inferior de armadura: d = h − recubrimiento "
            f"− db/2 = {base.h*1000:.0f} − {base.recubrimiento*1000:.0f} − "
            f"{db*1000:.0f}/2 = {d*1000:.0f} mm "
            "(h y recubrimiento de la geometría; db, diámetro de barra adoptado).",
        )
    pasos.append(
        f"Verificación: d = {d*1000:.0f} mm {'≥' if d >= _D_MIN else '<'} "
        f"150 mm (mínimo del art. 13.3.1.2 para bases apoyadas en suelo) → "
        f"{'VERIFICA' if d >= _D_MIN else 'NO VERIFICA'}.",
    )
    return Verificacion(
        nombre="B.1 Altura útil mínima",
        demanda=_D_MIN,
        capacidad=d,
        unidad="m",
        referencia=ref("altura_util_min"),
        detalle=f"d = {d*1000:.0f} mm ≥ 150 mm",
        pasos=pasos,
    )


def recubrimiento_minimo(
    db: float, con_capa_limpieza: bool = True, control_ejecucion: bool = False,
) -> float:
    """Recubrimiento especificado mínimo [m] (Tabla 20.5.1.3.1).

    con_capa_limpieza: True = fundación colada sobre capa de hormigón de
        limpieza (caso (a), típico de bases aisladas en Argentina); False =
        hormigón en contacto vertical directo con el suelo, sin capa de
        limpieza (caso (b), depende de db).
    control_ejecucion: True usa el valor bajo control de ejecución (menor);
        False (por defecto, más conservador) usa "resto de los casos".
    """
    if con_capa_limpieza:
        return REC_FUNDACION_CON_LIMPIEZA_CONTROL if control_ejecucion \
            else REC_FUNDACION_CON_LIMPIEZA_OTROS
    if db > 0.016:
        return REC_SUELO_DB_MAYOR16_CONTROL if control_ejecucion \
            else REC_SUELO_DB_MAYOR16_OTROS
    return REC_SUELO_DB_MENOR_IGUAL16_CONTROL if control_ejecucion \
        else REC_SUELO_DB_MENOR_IGUAL16_OTROS


def verif_recubrimiento_minimo(
    base: Base, db: float, con_capa_limpieza: bool = True,
    control_ejecucion: bool = False,
) -> Verificacion:
    """B.1 — El recubrimiento adoptado debe ser ≥ el mínimo reglamentario
    (Tabla 20.5.1.3.1). demanda = mínimo requerido, capacidad = adoptado.
    """
    r_min = recubrimiento_minimo(db, con_capa_limpieza, control_ejecucion)
    caso = "sobre capa de limpieza" if con_capa_limpieza else "contacto directo con el suelo"
    pasos = [
        f"Caso de la Tabla 20.5.1.3.1: hormigón de fundación {caso}"
        + (f", db = {db*1000:.0f} mm" if not con_capa_limpieza else "")
        + (", bajo control de ejecución" if control_ejecucion
           else " (sin control de ejecución: se usa el valor más exigente)")
        + f" → recubrimiento mínimo = {r_min*1000:.0f} mm.",
        f"Verificación: adoptado = {base.recubrimiento*1000:.0f} mm "
        f"{'≥' if base.recubrimiento >= r_min else '<'} mínimo = "
        f"{r_min*1000:.0f} mm → "
        f"{'VERIFICA' if base.recubrimiento >= r_min else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="B.1 Recubrimiento mínimo",
        demanda=r_min,
        capacidad=base.recubrimiento,
        unidad="m",
        referencia=ref("recubrimiento_minimo"),
        detalle=(
            f"Caso: hormigón de fundación {caso}"
            f"{' (control de ejecución)' if control_ejecucion else ''}; "
            f"mínimo={r_min*1000:.0f} mm ; adoptado={base.recubrimiento*1000:.0f} mm"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# Campo de presión reactiva mayorada (neto, hacia arriba)
# ---------------------------------------------------------------------------
def es_traccion(combo: Combinacion) -> bool:
    """True si la combinación da axial neto de tracción en el arranque de
    columna (Nu ≤ 0): no hay reacción de suelo que equilibrar (B.9)."""
    return combo.N <= 0


def _excentricidad_mayorada(
    combo: Combinacion, base: Base, columna: Columna,
) -> tuple[float, float]:
    """(e_x, e_y) [m] de la resultante mayorada respecto del centro de la base.

    Momentos y cortes de columna trasladados al plano de fundación con el
    axial mayorado (e = (M + V·h + N·pos)/N; §4). El término N·pos suma el
    momento del corrimiento del eje de columna respecto del centro de la base
    (0 para columna centrada). La reacción de diseño no incluye peso propio
    (C 13.2.6.3). Solo válida para Nu > 0; para Nu ≤ 0 ver el caso de
    levantamiento (`es_traccion`, B.9).
    """
    N = combo.N
    if N <= 0:
        raise ValueError(
            f"Nu ≤ 0 en {combo.nombre!r}: caso de tracción/levantamiento — no hay "
            "reacción de suelo (usar verif_levantamiento / verif_anclaje_traccion_espera, "
            "B.9, en lugar de los chequeos de flexión/corte/punzonado por presión de contacto)."
        )
    h = base.h
    e_x = (combo.My + combo.Vx * h + N * columna.pos_x) / N
    e_y = (combo.Mx + combo.Vy * h + N * columna.pos_y) / N
    return e_x, e_y


def resultante_dentro_de_base(
    combo: Combinacion, base: Base, columna: Columna, tol: float = 1e-9,
) -> bool:
    """True si la resultante mayorada cae dentro de la planta de la base
    (|e_x| < L/2 y |e_y| < B/2).

    Es la condición necesaria para que exista una distribución de presión de
    contacto de equilibrio (y por lo tanto para que apliquen los chequeos B.2
    corte, B.4 flexión y B.3 punzonado, que parten de esa presión). Si es
    False, la base vuelca bajo la combinación mayorada: el pipeline reporta
    `verif_estabilidad_vuelco` en lugar de integrar un campo de presión
    inexistente. Solo válida para Nu > 0 (ver `_excentricidad_mayorada`).
    """
    e_x, e_y = _excentricidad_mayorada(combo, base, columna)
    return abs(e_x) < base.L / 2.0 - tol and abs(e_y) < base.B / 2.0 - tol


def verif_estabilidad_vuelco(
    combo: Combinacion, base: Base, columna: Columna,
    suelo: Suelo, hormigon: Hormigon, tronco: Tronco | None = None,
) -> Verificacion:
    """B.0 — Estabilidad al vuelco bajo cargas mayoradas: la resultante de TODAS
    las cargas verticales (axial mayorado de columna + peso propio de la base,
    relleno y tronco) debe caer dentro de la planta de la base para que no
    exista vuelco (giro de cuerpo rígido con pérdida de contacto en todo el
    ancho).

    El vuelco es un equilibrio de cuerpo rígido: el peso propio de la base y el
    suelo de relleno que la cubren son fuerzas ESTABILIZANTES y deben incluirse
    (misma lógica que A.3 Vuelco en servicio, `geotecnia.verif_vuelco`, y que
    B.9 Levantamiento en el caso de tracción, `verif_levantamiento`). Excluir el
    peso propio (C 13.2.6.3) es correcto solo para las SOLICITACIONES de diseño
    del hormigón (flexión/corte/punzonado, cuya presión de contacto neta no lo
    incluye), pero NO para juzgar la estabilidad: si se lo omite, una
    combinación con axial neto de columna casi nulo (p. ej. viento que casi
    equilibra la gravedad, 0.9D+1.6W) da e = M/N → ∞ y reporta un vuelco
    inexistente aunque la base esté sobredimensionada.

    demanda = posición relativa de la resultante = max(2·|e_x|/L, 2·|e_y|/B) con
    e = M_volcador/(N + W); capacidad = 1 (borde de la base). demanda > 1 → la
    resultante cae fuera de la base → NO VERIFICA (la base vuelca; los chequeos
    por presión de contacto B.2/B.3/B.4 no aplican para esta combinación).

    Nota: el margen de seguridad al vuelco (FS ≥ FS_vuelco) se exige con las
    combinaciones de SERVICIO en el Bloque A (`geotecnia.verif_vuelco`). Este
    chequeo mayorado es el piso físico "la base no se tumba" (FS ≥ 1) y la
    condición de existencia de presión de contacto para el Bloque B.
    """
    N = combo.N
    e_col_x, e_col_y = _excentricidad_mayorada(combo, base, columna)
    # Momento volcador respecto del centro de la base (el peso propio actúa en
    # el centro y no contribuye al numerador; sí al denominador estabilizante).
    M_vol_x = e_col_x * N
    M_vol_y = e_col_y * N
    W_base = peso_propio_base(base, hormigon)
    W_relleno = peso_relleno(base, columna, suelo)
    W_tronco = peso_tronco(tronco, columna, hormigon)
    W = W_base + W_relleno + W_tronco
    N_estab = N + W
    e_x = M_vol_x / N_estab
    e_y = M_vol_y / N_estab
    idx_x = 2.0 * abs(e_x) / base.L
    idx_y = 2.0 * abs(e_y) / base.B
    idx = max(idx_x, idx_y)
    verifica = idx <= 1.0
    pasos = [
        "Excentricidad de las cargas de columna respecto del centro de la base "
        f"(momentos y cortes trasladados al plano de fundación, §4): "
        f"e_col_x = {e_col_x:.3f} m, e_col_y = {e_col_y:.3f} m → momento volcador "
        f"M = N·e_col = ({M_vol_x:.1f}; {M_vol_y:.1f}) kN·m.",
        "El vuelco es un equilibrio de cuerpo rígido: el peso propio de la base, "
        "el relleno y el tronco son fuerzas ESTABILIZANTES y suman a la resultante "
        f"vertical. W = W_base + W_relleno + W_tronco = {W_base:.1f} + "
        f"{W_relleno:.1f} + {W_tronco:.1f} = {W:.1f} kN; resultante vertical "
        f"N + W = {N:.1f} + {W:.1f} = {N_estab:.1f} kN.",
        "Excentricidad de la resultante total respecto del centro: e = M/(N + W) "
        f"→ e_x = {e_x:.3f} m, e_y = {e_y:.3f} m. Para que no haya vuelco debe caer "
        f"dentro de la planta: |e_x| < L/2 = {base.L / 2.0:.3f} m y "
        f"|e_y| < B/2 = {base.B / 2.0:.3f} m.",
        "Índice de posición de la resultante: max(2·|e_x|/L; 2·|e_y|/B) = "
        f"max({idx_x:.3f}; {idx_y:.3f}) = {idx:.3f} "
        f"{'≤' if verifica else '>'} 1 → "
        + ("la resultante cae dentro de la base: no hay vuelco (VERIFICA)."
           if verifica else
           "la resultante cae FUERA de la base: la base vuelca bajo esta "
           "combinación mayorada aun computando el peso propio estabilizante. No "
           "hay reacción de suelo de equilibrio, por lo que las verificaciones "
           "por presión de contacto (corte B.2, flexión B.4, punzonado B.3) NO "
           "aplican para esta combinación. Para reducir el índice, ampliar las "
           "dimensiones EN PLANTA (L, B) en la dirección de la excentricidad, "
           "reducir la excentricidad de las cargas de columna (menor M/V, o "
           "columna más centrada) o aumentar el peso estabilizante (mayor canto o "
           "relleno). El margen de seguridad al vuelco (FS ≥ FS_vuelco) se exige "
           "en servicio (Bloque A, A.3) (NO VERIFICA)."),
    ]
    return Verificacion(
        nombre="B.0 Estabilidad al vuelco (cargas mayoradas)",
        demanda=idx,
        capacidad=1.0,
        unidad="",
        referencia=ref("vuelco"),
        detalle=(
            f"e_x={e_x:.3f} m (L/2={base.L / 2.0:.3f}), "
            f"e_y={e_y:.3f} m (B/2={base.B / 2.0:.3f}) con e=M/(N+W), "
            f"W={W:.1f} kN; max(2|e_x|/L; 2|e_y|/B)={idx:.3f} "
            f"{'≤' if verifica else '>'} 1"
        ),
        pasos=pasos,
    )


def _campo_presion_mayorada(combo: Combinacion, base: Base, columna: Columna):
    """Devuelve una función q(x, y) [kPa] de la reacción neta del suelo bajo
    cargas mayoradas (C 13.2.6.3). N = axial mayorado de columna (la reacción
    de diseño no incluye peso propio, que se equilibra directamente).

    Momentos trasladados al plano de fundación con e = (M + V·h + N·pos)/N
    respecto del centro de la base (§4); el término N·pos suma el momento
    introducido por el corrimiento del eje de columna (`columna.pos_x/pos_y`)
    respecto del centro de la base — 0 para columna centrada.

    Solo válida para Nu > 0 (columna en compresión: hay reacción de suelo que
    genera el campo de presión). Para Nu ≤ 0 usar el caso de levantamiento
    (`es_traccion`, `verif_levantamiento`, `verif_anclaje_traccion_espera`):
    el pipeline rutea por combinación y no llama a esta función en ese caso.
    """
    N = combo.N
    e_x, e_y = _excentricidad_mayorada(combo, base, columna)
    L, B, A = base.L, base.B, base.area

    if esta_en_kern(e_x, e_y, base):
        def q(x, y):
            return N / A * (1.0 + 12.0 * e_x * x / L**2 + 12.0 * e_y * y / B**2)
        return q

    # Con despegue: usar el plano truncado del solver biaxial (cubre uniaxial).
    esf = EsfuerzosFundacion(N, e_x, e_y, combo.Vx, combo.Vy, combo.nombre)
    pres = _despegue_biaxial(esf, base)
    a, b, c = pres.plano

    def q(x, y):
        s = a + b * x + c * y
        return np.where(s > 0.0, s, 0.0)

    return q


def _grilla(base: Base, n: int = 240):
    L, B = base.L, base.B
    xs = np.linspace(-L / 2, L / 2, n, endpoint=False) + L / (2 * n)
    ys = np.linspace(-B / 2, B / 2, n, endpoint=False) + B / (2 * n)
    XC, YC = np.meshgrid(xs, ys, indexing="ij")
    dA = (L / n) * (B / n)
    return XC, YC, dA


# ---------------------------------------------------------------------------
# B.4 — Momento mayorado en la cara de columna
# ---------------------------------------------------------------------------
def momento_mayorado(
    combo: Combinacion, base: Base, columna: Columna, direccion: str, n: int = 240,
    campo=None,
) -> float:
    """Mu [kN·m] en la sección crítica (cara de columna, art. 13.2.7.1).

    direccion="x": flexión que traccionan las barras paralelas a x (plano de
    corte perpendicular a x, voladizo en x). "y": análogo.
    Se toma el mayor de los dos voladizos (±); con columna excéntrica
    (`columna.pos_x/pos_y`) cada voladizo se mide desde su propia cara.

    campo: función q(x,y) [kPa] ya construida, para reusar un campo de
        presión mayorada calculado externamente (p. ej. la resultante de
        varias columnas en una base combinada, `calculo.combinada`). Si es
        None (caso por defecto, zapata aislada), se construye a partir de
        `combo` y `columna` como siempre.
    """
    q = campo if campo is not None else _campo_presion_mayorada(combo, base, columna)
    XC, YC, dA = _grilla(base, n)
    Q = q(XC, YC)

    if direccion == "x":
        xf_pos, xf_neg = columna.cara_x_pos, columna.cara_x_neg
        # Voladizo +x: región x > xf_pos, brazo (x - xf_pos).
        m_pos = np.sum(np.where(XC > xf_pos, Q * (XC - xf_pos), 0.0)) * dA
        m_neg = np.sum(np.where(XC < xf_neg, Q * (xf_neg - XC), 0.0)) * dA
    elif direccion == "y":
        yf_pos, yf_neg = columna.cara_y_pos, columna.cara_y_neg
        m_pos = np.sum(np.where(YC > yf_pos, Q * (YC - yf_pos), 0.0)) * dA
        m_neg = np.sum(np.where(YC < yf_neg, Q * (yf_neg - YC), 0.0)) * dA
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")

    return float(max(m_pos, m_neg))


@dataclass
class ResultadoFlexion:
    As_requerida: float     # mm² (por flexión)
    As_minima: float        # mm² (retracción/temperatura)
    As_adoptada: float      # mm² = max(req, min)
    rho: float
    controlada_por_traccion: bool
    verificacion: Verificacion


def dimensionar_flexion(
    Mu: float, b: float, d: float, base: Base, horm: Hormigon, acero: Acero,
    ancho_gross: float | None = None,
) -> ResultadoFlexion:
    """B.4/B.5 — Arma a flexión una franja de ancho b [m], altura útil d [m].

    Mu [kN·m]. Devuelve As requerida, mínima (art. 8.6.1.1: 0.0018·Ag) y adoptada,
    la cuantía, si la sección es controlada por tracción (εt≥0.005 → φ=0.90) y la
    Verificación φMn ≥ Mu.

    ancho_gross: ancho para As_min = 0.0018·b·h (por defecto = b).
    """
    fc, fy = horm.fc, acero.fy
    b_mm, d_mm = b * 1000.0, d * 1000.0
    Mu_Nmm = Mu * 1e6
    phi = PHI_FLEXION_TRACCION

    beta1 = _beta1(fc)

    # Máximo momento que la sección puede tomar como simplemente armada y aún
    # controlada por tracción (φ=0.90): límite εt = εty + 0.003 (Tabla 21.2.2).
    # Se usa para decidir si la sección alcanza a resistir Mu sin crashear el
    # cálculo: si no alcanza, se arma al máximo y la Verificación reporta
    # NO VERIFICA (demanda > capacidad) para que el informe se muestre igual.
    eps_limite = acero.fy / acero.Es + 0.003
    c_tc_mm = d_mm * 0.003 / (0.003 + eps_limite)
    a_tc_mm = beta1 * c_tc_mm
    As_tc = 0.85 * fc * b_mm * a_tc_mm / fy               # mm²
    Mn_tc_Nmm = As_tc * fy * (d_mm - a_tc_mm / 2.0)
    phiMn_max = phi * Mn_tc_Nmm / 1e6                     # kN·m (máx. controlado por tracción)

    # Armadura requerida por resistencia (bloque rectangular, art. 22.2.2.4).
    Rn = Mu_Nmm / (phi * b_mm * d_mm**2) if Mu_Nmm > 0 else 0.0
    radicando = 1.0 - 2.0 * Rn / (0.85 * fc)
    seccion_insuficiente = radicando < 0
    if seccion_insuficiente:
        # La sección no alcanza a resistir Mu como simplemente armada. En lugar
        # de abortar todo el cálculo, se arma al máximo controlado por tracción
        # y se deja que la Verificación (demanda=Mu > capacidad=φMn_max) informe
        # NO VERIFICA. El usuario debe aumentar h (o f'c) — ver `pasos`.
        rho = As_tc / (b_mm * d_mm)
        As_req = As_tc
    else:
        rho = (0.85 * fc / fy) * (1.0 - radicando**0.5)
        As_req = rho * b_mm * d_mm

    # Armadura mínima (retracción/temperatura, art. 8.6.1.1): 0.0018·Ag.
    bg = (ancho_gross if ancho_gross is not None else b) * 1000.0
    As_min = 0.0018 * bg * (base.h * 1000.0)

    As_adopt = max(As_req, As_min)

    # Verificación de resistencia con As adoptada y chequeo de tracción-control.
    a_mm = As_adopt * fy / (0.85 * fc * b_mm)
    Mn_Nmm = As_adopt * fy * (d_mm - a_mm / 2.0)
    phiMn = phi * Mn_Nmm / 1e6  # kN·m

    c_mm = a_mm / beta1
    eps_t = 0.003 * (d_mm - c_mm) / c_mm if c_mm > 0 else float("inf")
    # Controlada por tracción (φ=0.90): εt ≥ εty + 0.003 (Tabla 21.2.2).
    controlada = eps_t >= eps_limite

    pasos = [
        "Momento mayorado en la sección crítica (cara de columna, art. 13.2.7.1): "
        f"Mu = {Mu:.1f} kN·m — obtenido integrando la presión reactiva mayorada "
        "q_u(x,y) por su brazo respecto de la cara, sobre el voladizo más "
        "desfavorable (reacción de diseño = cargas mayoradas/área, C 13.2.6.3; "
        "no incluye el peso propio, que se equilibra directamente).",
        f"Franja de diseño: b = {b*1000:.0f} mm (ancho completo de la base en la "
        f"dirección transversal), altura útil d = {d*1000:.0f} mm; materiales "
        f"f'c = {fc:g} MPa, fy = {fy:g} MPa.",
        f"Resistencia requerida: Rn = Mu/(φ·b·d²) = {Mu:.1f}·10^{{6}}/({phi:g}·"
        f"{b_mm:.0f}·{d_mm:.0f}²) = {Rn:.3f} MPa (φ = {phi:g}, flexión "
        "controlada por tracción, Cap. 21).",
        (
            "Sección insuficiente: la demanda supera la resistencia máxima que "
            "esta sección puede desarrollar como simplemente armada y controlada "
            f"por tracción, φMn,máx = {phiMn_max:.1f} kN·m < Mu = {Mu:.1f} kN·m. "
            "Se arma al máximo controlado por tracción (εt = εty + 0.003, "
            f"a = β1·c = {a_tc_mm:.1f} mm), ρ = As,máx/(b·d) = {rho:.5f}. "
            "AUMENTAR la altura h de la base (o f'c): la verificación de flexión "
            "NO VERIFICA con la geometría actual."
            if seccion_insuficiente else
            "Cuantía necesaria (bloque rectangular equivalente, art. 22.2.2.4): "
            "ρ = (0.85·f'c/fy)·[1 − √(1 − 2·Rn/(0.85·f'c))] = "
            f"(0.85·{fc:g}/{fy:g})·[1 − √(1 − 2·{Rn:.3f}/(0.85·{fc:g}))] "
            f"= {rho:.5f}."
        ),
        f"Armadura requerida por resistencia: As_req = ρ·b·d = {rho:.5f}·"
        f"{b_mm:.0f}·{d_mm:.0f} = {As_req:.0f} mm².",
        "Armadura mínima de retracción y temperatura (art. 8.6.1.1): "
        f"As_min = 0.0018·Ag = 0.0018·{bg:.0f}·{base.h*1000:.0f} = {As_min:.0f} mm².",
        f"Armadura adoptada: As = max(As_req; As_min) = max({As_req:.0f}; "
        f"{As_min:.0f}) = {As_adopt:.0f} mm² "
        f"({'gobierna la mínima' if As_min >= As_req else 'gobierna la resistencia'}).",
        "Verificación de resistencia con la As adoptada: profundidad del bloque "
        f"a = As·fy/(0.85·f'c·b) = {As_adopt:.0f}·{fy:g}/(0.85·{fc:g}·{b_mm:.0f}) "
        f"= {a_mm:.1f} mm.",
        f"Mn = As·fy·(d − a/2) = {As_adopt:.0f}·{fy:g}·({d_mm:.0f} − "
        f"{a_mm:.1f}/2)·10^{{−6}} = {Mn_Nmm/1e6:.1f} kN·m → φMn = {phi:g}·"
        f"{Mn_Nmm/1e6:.1f} = {phiMn:.1f} kN·m.",
        f"Control de ductilidad: β1 = {beta1:.3f} (Tabla 22.2.2.4.3), "
        f"c = a/β1 = {c_mm:.1f} mm; εt = 0.003·(d − c)/c = {eps_t:.4f} "
        f"{'≥' if controlada else '<'} εty + 0.003 = {eps_limite:.4f} → "
        + ("sección controlada por tracción, corresponde φ = 0.90."
           if controlada else "NO controlada por tracción — revisar φ."),
        f"Verificación: Mu = {Mu:.1f} kN·m {'≤' if Mu <= phiMn else '>'} "
        f"φMn = {phiMn:.1f} kN·m → {'VERIFICA' if Mu <= phiMn else 'NO VERIFICA'}.",
    ]
    v = Verificacion(
        nombre="B.4 Flexión (φMn ≥ Mu)",
        demanda=Mu,
        capacidad=phiMn,
        unidad="kN·m",
        referencia=ref("flexion"),
        detalle=(
            f"As_req={As_req:.0f} mm², As_min={As_min:.0f} mm² (0.0018·Ag), "
            f"As_adopt={As_adopt:.0f} mm²; a={a_mm:.1f} mm, εt={eps_t:.4f} "
            f"({'controlada por tracción, φ=0.90' if controlada else 'NO controlada por tracción — revisar φ'})"
        ),
        pasos=pasos,
    )
    return ResultadoFlexion(As_req, As_min, As_adopt, rho, controlada, v)


def _beta1(fc: float) -> float:
    """β1 según Tabla 22.2.2.4.3."""
    if fc <= 28.0:
        return 0.85
    if fc < 55.0:
        return 0.85 - 0.05 * (fc - 28.0) / 7.0
    return 0.65


# ---------------------------------------------------------------------------
# B.2 — Corte en una dirección
# ---------------------------------------------------------------------------
def corte_una_direccion_Vu(
    combo: Combinacion, base: Base, columna: Columna, d: float,
    direccion: str, n: int = 240, campo=None,
) -> float:
    """Vu [kN] en la sección crítica a 'd' de la cara (art. 13.2.7.2).

    direccion="x": plano perpendicular a x, a xf+d de cada cara. Se toma el
    mayor voladizo; con columna excéntrica cada voladizo se mide desde su
    propia cara (`columna.pos_x/pos_y`).

    campo: ver `momento_mayorado` (reutilizar un campo de presión ya
        construido, p. ej. en una base combinada).
    """
    q = campo if campo is not None else _campo_presion_mayorada(combo, base, columna)
    XC, YC, dA = _grilla(base, n)
    Q = q(XC, YC)

    if direccion == "x":
        xc_pos, xc_neg = columna.cara_x_pos + d, columna.cara_x_neg - d
        v_pos = np.sum(np.where(XC > xc_pos, Q, 0.0)) * dA
        v_neg = np.sum(np.where(XC < xc_neg, Q, 0.0)) * dA
    elif direccion == "y":
        yc_pos, yc_neg = columna.cara_y_pos + d, columna.cara_y_neg - d
        v_pos = np.sum(np.where(YC > yc_pos, Q, 0.0)) * dA
        v_neg = np.sum(np.where(YC < yc_neg, Q, 0.0)) * dA
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")

    return float(max(v_pos, v_neg))


def verif_corte_una_direccion(
    Vu: float, bw: float, d: float, horm: Hormigon,
) -> Verificacion:
    """B.2 — Vu ≤ φVc, con Vc = 0.17·λ·√f'c·bw·d (art. 13.2.6.2(a)).

    bw, d en m; resultado en kN. √f'c limitado a 8.3 MPa (art. 22.5.3.1).
    """
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    # 0.17·λ·√f'c[MPa]·bw[mm]·d[mm] = N ; con bw,d en m -> ×1000 para kN.
    Vc = 0.17 * LAMBDA_PESO_NORMAL * raiz_fc * (bw * 1000.0) * (d * 1000.0) / 1000.0
    phiVc = PHI_CORTE * Vc
    pasos = [
        "Corte mayorado en la sección crítica, ubicada a una distancia d de la "
        f"cara de columna (art. 13.2.7.2): Vu = {Vu:.1f} kN — resultante de la "
        "presión reactiva mayorada q_u(x,y) integrada sobre la zona de base que "
        "queda más allá de esa sección (voladizo más desfavorable; reacción de "
        "diseño = cargas mayoradas/área, C 13.2.6.3).",
        f"√f'c = √{horm.fc:g} = {horm.raiz_fc:.3f} MPa"
        + (f" > 8.3 MPa → se limita a {raiz_fc:.1f} MPa (art. 22.5.3.1)."
           if horm.raiz_fc > _RAIZ_FC_MAX else " (≤ 8.3 MPa, sin limitar; art. 22.5.3.1)."),
        "Resistencia del hormigón para bases, sin armadura de corte "
        "(art. 13.2.6.2(a)): Vc = 0.17·λ·√f'c·bw·d = "
        f"0.17·{LAMBDA_PESO_NORMAL:g}·{raiz_fc:.3f}·{bw*1000:.0f}·{d*1000:.0f}·10^{{−3}} "
        f"= {Vc:.1f} kN (bw = {bw*1000:.0f} mm, ancho completo de la base; "
        f"d = {d*1000:.0f} mm; λ = {LAMBDA_PESO_NORMAL:g}, hormigón de peso normal).",
        f"Resistencia de diseño: φVc = {PHI_CORTE:g}·{Vc:.1f} = {phiVc:.1f} kN "
        f"(φ = {PHI_CORTE:g}, corte, Cap. 21).",
        f"Verificación: Vu = {Vu:.1f} kN {'≤' if Vu <= phiVc else '>'} "
        f"φVc = {phiVc:.1f} kN → {'VERIFICA' if Vu <= phiVc else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="B.2 Corte en una dirección (Vu ≤ φVc)",
        demanda=Vu,
        capacidad=phiVc,
        unidad="kN",
        referencia=ref("corte_una_direccion"),
        detalle=(
            f"Vc = 0.17·λ·√f'c·bw·d = 0.17·{LAMBDA_PESO_NORMAL:g}·{raiz_fc:.3f}·"
            f"{bw:.3f}·{d:.3f} = {Vc:.1f} kN; φVc = {phiVc:.1f} kN"
            + ("" if horm.raiz_fc <= _RAIZ_FC_MAX else "  [√f'c limitado a 8.3 MPa]")
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.3 — Punzonado (corte en dos direcciones) con transferencia de momento biaxial
# ---------------------------------------------------------------------------
# αs según ubicación de columna (art. 22.6.5.3).
_ALFA_S = {"interior": 40.0, "borde": 30.0, "esquina": 20.0}


def vc_punzonado(
    horm: Hormigon, beta_col: float, d: float, bo: float,
    alfa_s: float, lambda_s: float = 1.0,
) -> float:
    """vc de punzonado [MPa] (Tabla 22.6.5.2), menor de las tres expresiones.

    beta_col = lado largo / lado corto de la columna.
    lambda_s = factor de efecto tamaño; para bases se toma 1.0 (art. 13.2.6.2(b)).
    √f'c limitado a 8.3 MPa (art. 22.6.3.1).
    """
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    vc_a = 0.33 * lambda_s * raiz_fc
    vc_b = 0.17 * (1.0 + 2.0 / beta_col) * lambda_s * raiz_fc
    vc_c = 0.083 * (2.0 + alfa_s * d / bo) * lambda_s * raiz_fc
    return min(vc_a, vc_b, vc_c)


def _jc_y_gamma(c1: float, c2: float, d: float):
    """Devuelve (Jc, c, γv) para la dirección cuya luz es c1 (dim. de columna
    paralela a la excentricidad) y c2 perpendicular. Columna interior (art. 8.4.4.2
    y C 8.4.4.2). c1, c2, d en m.

    b1 = c1 + d ; b2 = c2 + d.
    γf = 1/(1 + (2/3)·√(b1/b2)) ; γv = 1 − γf.
    Jc = d·b1³/6 + b1·d³/6 + d·b2·b1²/2 ; c = b1/2.
    """
    b1 = c1 + d
    b2 = c2 + d
    gamma_f = 1.0 / (1.0 + (2.0 / 3.0) * (b1 / b2) ** 0.5)
    gamma_v = 1.0 - gamma_f
    Jc = d * b1**3 / 6.0 + b1 * d**3 / 6.0 + d * b2 * b1**2 / 2.0
    c = b1 / 2.0
    return Jc, c, gamma_v


@dataclass(frozen=True)
class SeccionCriticaPunzonado:
    """Sección crítica de punzonado (a d/2 de las caras de la columna) RECORTADA
    por los bordes de la base (art. 22.6.4.1: el perímetro crítico no se
    prolonga más allá del borde libre).

    `lados`: tramos del perímetro que SÍ existen, cada uno como
    (orientación, coordenada, inicio, fin): "v" = tramo vertical en el plano
    (paralelo a y) en x = coordenada, entre y = inicio y fin; "h" = tramo
    horizontal (paralelo a x) en y = coordenada, entre x = inicio y fin.
    (xa, xb, ya, yb): rectángulo recortado (zona de suelo dentro del perímetro).
    """

    xa: float
    xb: float
    ya: float
    yb: float
    lados: tuple

    @property
    def n_lados(self) -> int:
        return len(self.lados)

    @property
    def bo(self) -> float:
        return sum(fin - ini for _o, _c, ini, fin in self.lados)

    @property
    def tipo(self) -> str | None:
        """Ubicación de la columna según el número de lados del perímetro
        (art. 22.6.5.3: 4 lados = interior, 3 = borde, 2 = esquina)."""
        return {4: "interior", 3: "borde", 2: "esquina"}.get(self.n_lados)

    @property
    def vertices(self) -> list[tuple[float, float]]:
        pts = []
        for o, c, ini, fin in self.lados:
            pts += [(c, ini), (c, fin)] if o == "v" else [(ini, c), (fin, c)]
        return pts


def seccion_critica_punzonado(base: Base, columna: Columna, d: float) -> SeccionCriticaPunzonado:
    """Perímetro crítico a d/2 de la cara de la columna, recortado por la base.
    Un lado del rectángulo que cae FUERA de la base (columna a menos de d/2 del
    borde) se elimina, y los lados contiguos se acortan hasta el borde."""
    tol = 1e-9
    L2, B2 = base.L / 2.0, base.B / 2.0
    xa0, xb0 = columna.cara_x_neg - d / 2.0, columna.cara_x_pos + d / 2.0
    ya0, yb0 = columna.cara_y_neg - d / 2.0, columna.cara_y_pos + d / 2.0
    xa, xb = max(xa0, -L2), min(xb0, L2)
    ya, yb = max(ya0, -B2), min(yb0, B2)
    lados = []
    if xa0 >= -L2 - tol:
        lados.append(("v", xa0, ya, yb))
    if xb0 <= L2 + tol:
        lados.append(("v", xb0, ya, yb))
    if ya0 >= -B2 - tol:
        lados.append(("h", ya0, xa, xb))
    if yb0 <= B2 + tol:
        lados.append(("h", yb0, xa, xb))
    return SeccionCriticaPunzonado(xa, xb, ya, yb, tuple(lados))


@dataclass(frozen=True)
class PropiedadesSeccionCritica:
    Ac: float          # área de corte = bo·d [m²]
    xc: float          # centroide del perímetro crítico [m]
    yc: float
    Jx: float          # Jc para momentos que varían según x (momento My) [m⁴]
    Jy: float          # Jc para momentos que varían según y (momento Mx) [m⁴]


def propiedades_seccion_critica(sec: SeccionCriticaPunzonado, d: float) -> PropiedadesSeccionCritica:
    """Ac, centroide y Jc de la sección crítica, con la definición del ACI 318
    (Fig. R8.4.4.2.3): para la dirección u de la excentricidad, cada tramo
    PARALELO a u aporta l³·d/12 + l·d³/12 + l·d·r² y cada tramo PERPENDICULAR a u
    aporta l·d·r², con r = distancia de su centroide al centroide de la sección.
    Reproduce las expresiones del ACI para columna interior, de borde y de esquina.
    """
    L_total = sec.bo
    Ac = L_total * d
    sx = sy = 0.0
    for o, c, ini, fin in sec.lados:
        l = fin - ini
        xm, ym = (c, (ini + fin) / 2.0) if o == "v" else ((ini + fin) / 2.0, c)
        sx += l * xm
        sy += l * ym
    xc, yc = sx / L_total, sy / L_total
    Jx = Jy = 0.0
    for o, c, ini, fin in sec.lados:
        l = fin - ini
        xm, ym = (c, (ini + fin) / 2.0) if o == "v" else ((ini + fin) / 2.0, c)
        propio = l ** 3 * d / 12.0 + l * d ** 3 / 12.0
        if o == "h":      # corre según x: paralelo a la dirección x, perpendicular a y
            Jx += propio + l * d * (xm - xc) ** 2
            Jy += l * d * (ym - yc) ** 2
        else:             # corre según y: perpendicular a x, paralelo a y
            Jx += l * d * (xm - xc) ** 2
            Jy += propio + l * d * (ym - yc) ** 2
    return PropiedadesSeccionCritica(Ac, xc, yc, Jx, Jy)


_ORDEN_TIPO_COLUMNA = {"interior": 0, "borde": 1, "esquina": 2}


def verif_punzonado_biaxial(
    combo: Combinacion, base: Base, columna: Columna,
    d_x: float, d_y: float, horm: Hormigon,
    tipo_columna: str = "interior", n: int = 240, campo=None,
    grilla: tuple | None = None,
) -> Verificacion:
    """B.3 — Punzonado con transferencia de momento en dos direcciones.

    Sección crítica a d/2 de la cara (perímetro bo), d = promedio de d_x, d_y
    (art. 22.6.2.1), RECORTADA por los bordes de la base (art. 22.6.4.1): una
    columna a menos de d/2 de un borde (medianera/lindero) tiene un perímetro de
    3 lados (borde) o 2 lados (esquina), y la ubicación se deduce de la
    geometría. `tipo_columna` es un mínimo declarado por el usuario: se usa la
    más desfavorable (menos lados) entre la declarada y la geométrica para αs
    (art. 22.6.5.3).

    Tensión combinada (art. 8.4.4.2), con eje de momentos por el centroide de la
    sección crítica:
        v(P) = Vu/Ac + [γv,My·Msc,y + Vu·g_x]·(x_P − x_c)/Jc_x
                     + [γv,Mx·Msc,x + Vu·g_y]·(y_P − y_c)/Jc_y
    evaluada en los vértices del perímetro (g = corrimiento entre el centroide
    de la columna y el de la sección crítica; 0 en columnas interiores). Con
    Vu = Nu − (reacción del suelo dentro de la sección crítica).

    d_x, d_y en m (alturas útiles de cada capa). Devuelve la Verificación vu ≤ φ·vc.

    campo: ver `momento_mayorado` (reutilizar un campo de presión ya
        construido, p. ej. la reacción combinada de varias columnas en una
        base combinada — el corte directo se sigue integrando localmente
        dentro del perímetro crítico de ESTA columna, y el momento
        desbalanceado sigue tomándose de `combo`, la solicitación propia de
        esta columna).
    grilla: (XC, YC, dA, Q) ya calculada con `Q = campo(XC, YC)` sobre la
        MISMA malla que produciría `n` — para reutilizarla entre columnas de
        una misma combinación (ver `calculo.combinada.calcular_base_combinada`,
        que la arma una vez por combinación en vez de una vez por columna).
        Si es None (uso normal, zapata aislada), se calcula acá como antes.
    """
    d = 0.5 * (d_x + d_y)
    bx, by = columna.bx, columna.by
    sec = seccion_critica_punzonado(base, columna, d)

    # Ubicación efectiva: la más desfavorable entre la declarada y la geométrica.
    tipo_geom = sec.tipo or "esquina"
    tipo_efectivo = tipo_columna
    if _ORDEN_TIPO_COLUMNA[tipo_geom] > _ORDEN_TIPO_COLUMNA[tipo_columna]:
        tipo_efectivo = tipo_geom
    recortada = sec.n_lados in (2, 3)

    if grilla is not None:
        XC, YC, dA, Q = grilla
    else:
        q = campo if campo is not None else _campo_presion_mayorada(combo, base, columna)
        XC, YC, dA = _grilla(base, n)
        Q = q(XC, YC)

    h = base.h
    if recortada:
        # Corte directo: reacción dentro del rectángulo recortado por la base.
        dentro = (XC >= sec.xa) & (XC <= sec.xb) & (YC >= sec.ya) & (YC <= sec.yb)
        reaccion_interna = float(np.sum(np.where(dentro, Q, 0.0)) * dA)
        Vu = combo.N - reaccion_interna       # kN
        props = propiedades_seccion_critica(sec, d)
        bo, Ac = sec.bo, props.Ac
        ext_x, ext_y = sec.xb - sec.xa, sec.yb - sec.ya
        gv_My = 1.0 - 1.0 / (1.0 + (2.0 / 3.0) * (ext_x / ext_y) ** 0.5)
        gv_Mx = 1.0 - 1.0 / (1.0 + (2.0 / 3.0) * (ext_y / ext_x) ** 0.5)
        Msc_y = combo.My + combo.Vx * h        # con signo: + = carga hacia +x
        Msc_x = combo.Mx + combo.Vy * h        # con signo: + = carga hacia +y
        g_x, g_y = columna.pos_x - props.xc, columna.pos_y - props.yc
        My_cort = gv_My * Msc_y + Vu * g_x     # momento resistido por corte, eje y
        Mx_cort = gv_Mx * Msc_x + Vu * g_y
        mejor = None
        for (xp, yp) in sec.vertices:
            v_kPa = (Vu / Ac + My_cort * (xp - props.xc) / props.Jx
                     + Mx_cort * (yp - props.yc) / props.Jy)
            if mejor is None or v_kPa > mejor[0]:
                mejor = (v_kPa, xp, yp)
        vu_kPa, x_crit, y_crit = mejor
        b1x, b1y = ext_x, ext_y
    else:
        b1x, b1y = bx + d, by + d            # lados de la sección crítica
        bo = 2.0 * (b1x + b1y)
        Ac = bo * d                          # m²

        # Corte directo Vu = Nu − reacción del suelo dentro de la sección crítica.
        # El perímetro crítico está centrado en la columna (columna.pos_x/pos_y),
        # no en el centro de la base.
        dentro = (np.abs(XC - columna.pos_x) <= b1x / 2.0) & (np.abs(YC - columna.pos_y) <= b1y / 2.0)
        reaccion_interna = float(np.sum(np.where(dentro, Q, 0.0)) * dA)
        Vu = combo.N - reaccion_interna       # kN

        # Momentos desbalanceados transferidos (en el plano de fundación).
        Msc_y = abs(combo.My + combo.Vx * h)  # momento sobre eje y -> excentricidad en x
        Msc_x = abs(combo.Mx + combo.Vy * h)  # momento sobre eje x -> excentricidad en y

        Jc_x, cx, gv_My = _jc_y_gamma(bx, by, d)   # dirección x (luz = bx)
        Jc_y, cy, gv_Mx = _jc_y_gamma(by, bx, d)   # dirección y (luz = by)

        # Tensión combinada [kPa] -> MPa.
        vu_kPa = (
            Vu / Ac
            + gv_My * Msc_y * cx / Jc_x
            + gv_Mx * Msc_x * cy / Jc_y
        )
    vu = vu_kPa / 1000.0                  # MPa

    beta_col = max(bx, by) / min(bx, by)
    alfa_s = _ALFA_S[tipo_efectivo]
    vc = vc_punzonado(horm, beta_col, d, bo, alfa_s, lambda_s=1.0)
    phi_vc = PHI_CORTE * vc

    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    vc_a = 0.33 * raiz_fc
    vc_b = 0.17 * (1.0 + 2.0 / beta_col) * raiz_fc
    vc_c = 0.083 * (2.0 + alfa_s * d / bo) * raiz_fc
    nota_tipo = ""
    if tipo_efectivo != tipo_columna:
        nota_tipo = (f" La ubicación declarada era «{tipo_columna}», pero la geometría la "
                     f"convierte en «{tipo_efectivo}» ({sec.n_lados} lados): se usa la más "
                     "desfavorable.")
    if recortada:
        pasos = [
            f"Sección crítica de punzonado a d/2 de cada cara de columna (art. 22.6.4.1), con "
            f"d = (d_x + d_y)/2 = ({d_x*1000:.0f} + {d_y*1000:.0f})/2 = {d*1000:.0f} mm "
            f"(art. 22.6.2.1), RECORTADA por el borde de la base: la columna está a menos de "
            f"d/2 del borde, así que el perímetro tiene {sec.n_lados} lados "
            f"({'borde' if sec.n_lados == 3 else 'esquina'}) y no se prolonga más allá del "
            f"borde libre. Lados del rectángulo recortado: {b1x:.3f} m (x) × {b1y:.3f} m (y)."
            + nota_tipo,
            f"Perímetro crítico: bo = {bo:.3f} m (suma de los {sec.n_lados} lados); área de "
            f"corte Ac = bo·d = {bo:.3f}·{d:.3f} = {Ac:.4f} m². Centroide de la sección "
            f"crítica: x_c = {props.xc:+.3f} m, y_c = {props.yc:+.3f} m (columna en "
            f"({columna.pos_x:+.3f}; {columna.pos_y:+.3f}) m → g_x = {g_x:+.3f} m, "
            f"g_y = {g_y:+.3f} m).",
            f"Corte directo: Vu = Nu − reacción del suelo dentro del perímetro crítico "
            f"= {combo.N:.1f} − {reaccion_interna:.1f} = {Vu:.1f} kN.",
            "Momentos desbalanceados en el plano de fundación (con signo): "
            f"Msc,y = My + Vx·h = {combo.My:.1f} + {combo.Vx:.1f}·{h:g} = {Msc_y:.1f} kN·m; "
            f"Msc,x = Mx + Vy·h = {combo.Mx:.1f} + {combo.Vy:.1f}·{h:g} = {Msc_x:.1f} kN·m.",
            "Fracción transferida por corte (art. 8.4.4.2): γv = 1 − 1/(1 + (2/3)·√(b1/b2)), "
            "con b1 = lado del perímetro recortado en la dirección del momento y b2 el "
            f"perpendicular → γv,My = {gv_My:.3f}, γv,Mx = {gv_Mx:.3f}. Momentos tomados por "
            f"corte respecto del centroide de la sección crítica (incluye Vu·g): "
            f"M'y = γv,My·Msc,y + Vu·g_x = {My_cort:.1f} kN·m; "
            f"M'x = γv,Mx·Msc,x + Vu·g_y = {Mx_cort:.1f} kN·m. "
            f"Jc,x = {props.Jx:.5f} m⁴, Jc,y = {props.Jy:.5f} m⁴ (definición del ACI 318, "
            "Fig. R8.4.4.2.3).",
            f"Tensión máxima: v = Vu/Ac + M'y·(x − x_c)/Jc,x + M'x·(y − y_c)/Jc,y, evaluada en "
            f"los vértices del perímetro; gobierna el punto ({x_crit:+.3f}; {y_crit:+.3f}) m: "
            f"vu = {vu_kPa:.1f} kPa = {vu:.3f} MPa.",
        ]
    else:
        pasos = [
            "Sección crítica de punzonado a d/2 de cada cara de columna "
            f"(art. 22.6.4.1), con d = (d_x + d_y)/2 = ({d_x*1000:.0f} + "
            f"{d_y*1000:.0f})/2 = {d*1000:.0f} mm (art. 22.6.2.1): lados "
            f"b1 = bx + d = {b1x:.3f} m, b2 = by + d = {b1y:.3f} m." + nota_tipo,
            f"Perímetro crítico: bo = 2·(b1 + b2) = 2·({b1x:.3f} + {b1y:.3f}) "
            f"= {bo:.3f} m; área de corte Ac = bo·d = {bo:.3f}·{d:.3f} "
            f"= {Ac:.4f} m².",
            f"Corte directo: Vu = Nu − reacción del suelo dentro del perímetro "
            f"crítico = {combo.N:.1f} − {reaccion_interna:.1f} = {Vu:.1f} kN "
            "(Nu, axial mayorado de la combinación; la reacción interna se integra "
            "del campo de presión mayorada q_u dentro de la sección crítica).",
            "Momentos desbalanceados transferidos a la base, trasladados el canto h "
            f"al plano de fundación: Msc,y = |My + Vx·h| = |{combo.My:.1f} + "
            f"{combo.Vx:.1f}·{h:g}| = {Msc_y:.1f} kN·m; Msc,x = |Mx + Vy·h| = "
            f"|{combo.Mx:.1f} + {combo.Vy:.1f}·{h:g}| = {Msc_x:.1f} kN·m.",
            "Fracción transferida por excentricidad de corte (art. 8.4.4.2): "
            "γv = 1 − 1/(1 + (2/3)·√(b1/b2)) → "
            f"γv,My = {gv_My:.3f}, γv,Mx = {gv_Mx:.3f}; propiedades de la sección "
            f"crítica: Jc,x = {Jc_x:.5f} m⁴ (cx = {cx:.3f} m), "
            f"Jc,y = {Jc_y:.5f} m⁴ (cy = {cy:.3f} m).",
            "Tensión máxima combinada: vu = Vu/Ac + γv,My·Msc,y·cx/Jc,x + "
            f"γv,Mx·Msc,x·cy/Jc,y = {Vu/Ac:.1f} + "
            f"{gv_My * Msc_y * cx / Jc_x:.1f} + {gv_Mx * Msc_x * cy / Jc_y:.1f} "
            f"= {vu_kPa:.1f} kPa = {vu:.3f} MPa.",
        ]
    pasos += [
        "Resistencia del hormigón (Tabla 22.6.5.2, la menor de tres, con "
        f"λs = 1.0 para bases, art. 13.2.6.2(b), y √f'c = {raiz_fc:.3f} MPa): "
        f"(a) 0.33·λs·√f'c = {vc_a:.3f} MPa; "
        f"(b) 0.17·(1 + 2/β)·λs·√f'c = {vc_b:.3f} MPa (β = lado mayor/lado "
        f"menor de columna = {beta_col:.2f}); "
        f"(c) 0.083·(2 + αs·d/bo)·λs·√f'c = {vc_c:.3f} MPa (αs = {alfa_s:g}, "
        f"columna {tipo_efectivo}, art. 22.6.5.3) → vc = {vc:.3f} MPa.",
        f"Resistencia de diseño: φ·vc = {PHI_CORTE:g}·{vc:.3f} = {phi_vc:.3f} MPa "
        f"(φ = {PHI_CORTE:g}, corte, Cap. 21).",
        f"Verificación: vu = {vu:.3f} MPa {'≤' if vu <= phi_vc else '>'} "
        f"φ·vc = {phi_vc:.3f} MPa → {'VERIFICA' if vu <= phi_vc else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="B.3 Punzonado biaxial (vu ≤ φ·vc)",
        demanda=vu,
        capacidad=phi_vc,
        unidad="MPa",
        referencia=ref("corte_dos_direcciones"),
        detalle=(
            f"bo={bo:.3f} m ({sec.n_lados} lados, {tipo_efectivo}), d={d:.3f} m, Ac={Ac:.4f} m²; "
            f"Vu={Vu:.1f} kN; γv,My={gv_My:.3f}, γv,Mx={gv_Mx:.3f}; vu={vu:.3f} MPa; "
            f"vc=min(...)·λs(1.0)={vc:.3f} MPa (β={beta_col:.2f}, αs={alfa_s:g}); "
            f"φ·vc={phi_vc:.3f} MPa"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.6 — Longitud de anclaje / adherencia (barras de flexión en tracción)
# ---------------------------------------------------------------------------
_LD_MIN = 0.300  # m (art. 25.4.2.1(b))


def longitud_desarrollo_traccion(
    db: float, horm: Hormigon, acero: Acero,
    confinamiento_favorable: bool = True, barra_superior: bool = False,
) -> float:
    """Longitud de anclaje en tracción ld [m] (Tabla 25.4.2.3 simplificada).

    db: diámetro de barra [m].
    confinamiento_favorable: True si se cumplen las condiciones de separación y
        recubrimiento de la columna izquierda de la Tabla 25.4.2.3 (caso común
        en bases); False para "otros casos" (más exigente).
    barra_superior: True si hay > 300 mm de hormigón fresco bajo la barra
        (ψt=1.3, art. 25.4.2.5); en bases la armadura inferior es ψt=1.0.

    ld = (fy·ψt·ψe·ψg / (C·λ·√f'c))·db, con C según db y confinamiento.
    √f'c limitado a 8.3 MPa (art. 25.4.1.4). ld ≥ 300 mm.
    """
    ld, _pasos = ld_traccion_con_pasos(db, horm, acero, confinamiento_favorable,
                                       barra_superior)
    return ld


def ld_traccion_con_pasos(
    db: float, horm: Hormigon, acero: Acero,
    confinamiento_favorable: bool = True, barra_superior: bool = False,
) -> tuple[float, list[str]]:
    """Como `longitud_desarrollo_traccion`, devolviendo además el desarrollo
    paso a paso (para la memoria de cálculo)."""
    fy = acero.fy
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    psi_t = 1.3 if barra_superior else 1.0      # ubicación (Tabla 25.4.2.5)
    psi_e = 1.0                                  # sin epoxi
    psi_g = 1.0 if fy <= 420.0 else 1.15         # grado del acero

    db_mm = db * 1000.0
    if db_mm <= 16.0:
        C = 2.1 if confinamiento_favorable else 1.4
    else:
        C = 1.7 if confinamiento_favorable else 1.1

    ld_mm = (fy * psi_t * psi_e * psi_g / (C * LAMBDA_PESO_NORMAL * raiz_fc)) * db_mm
    ld = max(ld_mm / 1000.0, _LD_MIN)
    pasos = [
        "Longitud de anclaje en tracción (Tabla 25.4.2.3 simplificada): "
        "ld = [fy·ψt·ψe·ψg/(C·λ·√f'c)]·db, con "
        f"ψt = {psi_t:g} ({'barra superior, >300 mm de hormigón fresco debajo' if barra_superior else 'barra inferior'}), "
        f"ψe = {psi_e:g} (sin revestimiento epoxi), "
        f"ψg = {psi_g:g} (fy {'≤' if fy <= 420.0 else '>'} 420 MPa), "
        f"C = {C:g} (db {'≤' if db_mm <= 16.0 else '>'} 16 mm, "
        f"{'condiciones de separación/recubrimiento favorables' if confinamiento_favorable else 'otros casos'}), "
        f"λ = {LAMBDA_PESO_NORMAL:g}, √f'c = {raiz_fc:.3f} MPa (≤ 8.3, art. 25.4.1.4).",
        f"ld = [{fy:g}·{psi_t:g}·{psi_e:g}·{psi_g:g}/({C:g}·{LAMBDA_PESO_NORMAL:g}·"
        f"{raiz_fc:.3f})]·{db_mm:.0f} = {ld_mm:.0f} mm"
        + (f" < 300 mm → se adopta el mínimo ld = 300 mm (art. 25.4.2.1(b))."
           if ld_mm < _LD_MIN * 1000.0 else f" (≥ 300 mm, art. 25.4.2.1(b))."),
    ]
    return ld, pasos


# ---------------------------------------------------------------------------
# B.6b — Gancho estándar a 90° (art. 25.4.3 / 25.3.1), cuando la barra recta
# no alcanza a anclar (verif_anclaje) — longitud de desarrollo con gancho y
# altura de la patilla (tramo recto final del doblado).
# ---------------------------------------------------------------------------
_LDH_MIN_DB = 8
_LDH_MIN_MM = 150.0
_PATILLA_90_DB = 12   # art. 25.3.1: patilla de gancho a 90° = 12·db


def patilla_gancho_90(db: float) -> float:
    """Altura de la patilla (tramo recto final) de un gancho estándar a 90°
    [m], medida desde el punto de tangencia del doblado (art. 25.3.1): 12·db."""
    return _PATILLA_90_DB * db


def ldh_traccion_con_pasos(
    db: float, horm: Hormigon, acero: Acero, confinamiento_favorable: bool = True,
) -> tuple[float, list[str]]:
    """Longitud de desarrollo en tracción con gancho estándar a 90°, ldh [m]
    (art. 25.4.3.1), con el desarrollo paso a paso.

    ldh = [fy·ψe·ψc·ψr / (47.9·λ·√f'c)]·db ; ldh ≥ max(8·db, 150 mm).
    confinamiento_favorable: True si se cumple el recubrimiento lateral y de
    la patilla, y el confinamiento con estribos de la Tabla 25.4.3.2 (ψc=0.7);
    False para "otros casos" (ψc=1.0). Sin epoxi (ψe=1.0) ni barra > db32 (ψr=1.0).
    """
    fy = acero.fy
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    psi_e = 1.0
    psi_c = 0.7 if confinamiento_favorable else 1.0
    psi_r = 1.0
    db_mm = db * 1000.0

    ldh_mm = (fy * psi_e * psi_c * psi_r / (47.9 * LAMBDA_PESO_NORMAL * raiz_fc)) * db_mm
    minimo_mm = max(_LDH_MIN_DB * db_mm, _LDH_MIN_MM)
    ldh = max(ldh_mm, minimo_mm) / 1000.0
    patilla = patilla_gancho_90(db)
    pasos = [
        "Longitud de desarrollo con gancho estándar a 90° (art. 25.4.3.1): "
        "ldh = [fy·ψe·ψc·ψr/(47.9·λ·√f'c)]·db, con "
        f"ψe = {psi_e:g} (sin revestimiento epoxi), "
        f"ψc = {psi_c:g} ({'recubrimiento y confinamiento con estribos favorables, Tabla 25.4.3.2' if confinamiento_favorable else 'otros casos'}), "
        f"ψr = {psi_r:g} (db ≤ 32 mm), λ = {LAMBDA_PESO_NORMAL:g}, "
        f"√f'c = {raiz_fc:.3f} MPa (≤ 8.3, art. 25.4.1.4).",
        f"ldh = [{fy:g}·{psi_e:g}·{psi_c:g}·{psi_r:g}/(47.9·{LAMBDA_PESO_NORMAL:g}·"
        f"{raiz_fc:.3f})]·{db_mm:.0f} = {ldh_mm:.0f} mm "
        f"≥ max(8·db; 150 mm) = {minimo_mm:.0f} mm → ldh = {ldh*1000:.0f} mm.",
        f"Patilla del gancho a 90° (tramo recto final, art. 25.3.1): "
        f"12·db = 12·{db_mm:.0f} = {patilla*1000:.0f} mm.",
    ]
    return ldh, pasos


def verif_anclaje(
    ld: float, base: Base, columna: Columna, direccion: str,
    pasos_ld: list[str] | None = None,
    db: float | None = None, horm: Hormigon | None = None, acero: Acero | None = None,
) -> Verificacion:
    """B.6 — La longitud disponible desde la sección crítica (cara de columna)
    hasta el borde de la base debe alcanzar ld (art. 13.2.8 + 25.4).

    Disponible = distancia (cara de columna -> borde de base) − recubrimiento
    lateral, tomando el lado más corto (con columna excéntrica los dos lados
    de un mismo eje pueden tener distinta longitud disponible; gobierna el
    menor). Si no alcanza, se requieren ganchos (art. 25.4.3).
    demanda = ld, capacidad = disponible.

    db/horm/acero (opcionales): si se pasan, y la barra recta no alcanza a
    anclar, se calcula además la longitud de desarrollo con gancho a 90°
    (ldh) y la altura de patilla correspondiente (12·db, art. 25.3.1).
    """
    if direccion == "x":
        disp_pos = base.L / 2.0 - columna.cara_x_pos - base.recubrimiento
        disp_neg = columna.cara_x_neg - (-base.L / 2.0) - base.recubrimiento
    elif direccion == "y":
        disp_pos = base.B / 2.0 - columna.cara_y_pos - base.recubrimiento
        disp_neg = columna.cara_y_neg - (-base.B / 2.0) - base.recubrimiento
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")
    disponible = min(disp_pos, disp_neg)

    dim_etq = "L" if direccion == "x" else "B"
    pasos = list(pasos_ld or [])
    pasos += [
        "Longitud recta disponible desde la sección crítica (cara de columna) "
        f"hasta el borde de la base, menos el recubrimiento lateral (dirección "
        f"{direccion}, dimensión {dim_etq}): lado + = {disp_pos*1000:.0f} mm, "
        f"lado − = {disp_neg*1000:.0f} mm → gobierna el menor: "
        f"{disponible*1000:.0f} mm.",
        f"Verificación: ld = {ld*1000:.0f} mm {'≤' if ld <= disponible else '>'} "
        f"disponible = {disponible*1000:.0f} mm → "
        + ("VERIFICA (la barra recta ancla sin ganchos)." if ld <= disponible
           else "NO VERIFICA con barra recta → disponer ganchos normales "
                "(art. 25.4.3) o reducir el diámetro de barra."),
    ]
    if ld > disponible and db is not None and horm is not None and acero is not None:
        ldh, pasos_ldh = ldh_traccion_con_pasos(db, horm, acero)
        pasos += pasos_ldh
        pasos.append(
            f"Verificación con gancho: ldh = {ldh*1000:.0f} mm "
            f"{'≤' if ldh <= disponible else '>'} disponible = {disponible*1000:.0f} mm → "
            + ("VERIFICA con gancho a 90°." if ldh <= disponible
               else "NO VERIFICA ni con gancho → reducir diámetro de barra o "
                    "aumentar la base.")
        )
    v = Verificacion(
        nombre=f"B.6 Anclaje armadura ({direccion}) (ld ≤ disponible)",
        demanda=ld,
        capacidad=disponible,
        unidad="m",
        referencia=ref("anclaje"),
        detalle=(
            f"ld={ld*1000:.0f} mm; disponible (recta) = "
            f"{disponible*1000:.0f} mm"
            + ("" if ld <= disponible else "  → requiere ganchos (art. 25.4.3)")
        ),
        pasos=pasos,
    )
    return v


# ---------------------------------------------------------------------------
# B.7 — Transferencia de esfuerzos columna-base
# ---------------------------------------------------------------------------
def _sqrt_A2_A1(columna: Columna, base: Base) -> float:
    """√(A2/A1) para el aplastamiento sobre la base (tronco 1V:2H, art. 22.8.3.2),
    limitado a 2. A2 similar a A1 (misma proporción, centrada en la columna) y
    contenido en la base: crece lo mismo a cada lado del eje de columna, así
    que el crecimiento posible en cada eje queda limitado por el lado más
    corto disponible hasta el borde de la base (con columna centrada esto se
    reduce a L/bx, B/by, como antes).
    """
    bx, by = columna.bx, columna.by
    crecimiento_x = min(
        base.L / 2.0 - columna.cara_x_pos, columna.cara_x_neg - (-base.L / 2.0)
    )
    crecimiento_y = min(
        base.B / 2.0 - columna.cara_y_pos, columna.cara_y_neg - (-base.B / 2.0)
    )
    # Escala máxima por pendiente 1:2 (extensión 2·h por cara) y por contorno.
    k_pendiente = 1.0 + 4.0 * base.h / max(bx, by)
    k_contorno = min((bx + 2.0 * crecimiento_x) / bx, (by + 2.0 * crecimiento_y) / by)
    k = min(k_pendiente, k_contorno)
    return min(k, 2.0)


def verif_aplastamiento(
    Nu: float, columna: Columna, base: Base, horm: Hormigon,
    fc_columna: float | None = None,
) -> Verificacion:
    """B.7 — Aplastamiento Bu ≤ φ·Bn (art. 22.8.3.2 + 16.3.3.4).

    Bn es el MENOR entre el aplastamiento en la base de la columna
    (0.85·f'c_col·A1) y en la cara superior de la base
    (min(√(A2/A1);2)·0.85·f'c_base·A1). φ = 0.65.
    """
    fc_col = fc_columna if fc_columna is not None else horm.fc
    A1_mm2 = columna.area * 1e6                 # mm²

    Bn_col = 0.85 * fc_col * A1_mm2 / 1000.0    # kN
    sqrt_ratio = _sqrt_A2_A1(columna, base)
    Bn_base = sqrt_ratio * 0.85 * horm.fc * A1_mm2 / 1000.0

    Bn = min(Bn_col, Bn_base)
    phi_Bn = PHI_APLASTAMIENTO * Bn

    gobierna = "columna" if Bn_col <= Bn_base else "base"
    pasos = [
        f"Carga a transferir por contacto: Bu = Nu = {Nu:.1f} kN (axial mayorado "
        "de la combinación).",
        f"Área cargada (sección de columna): A1 = bx·by = {columna.bx:g}·"
        f"{columna.by:g} = {columna.area:.4f} m² = {A1_mm2:.0f} mm².",
        "Aplastamiento en el pie de la columna: Bn,col = 0.85·f'c,col·A1 = "
        f"0.85·{fc_col:g}·{A1_mm2:.0f}·10^{{−3}} = {Bn_col:.0f} kN (art. 22.8.3.2).",
        "Aplastamiento en la cara superior de la base, con el aumento por "
        "confinamiento del hormigón circundante: √(A2/A1) = "
        f"{sqrt_ratio:.3f} ≤ 2 (A2: área del tronco 1V:2H contenida en la base, "
        "art. 22.8.3.2) → Bn,base = √(A2/A1)·0.85·f'c,base·A1 = "
        f"{sqrt_ratio:.3f}·0.85·{horm.fc:g}·{A1_mm2:.0f}·10^{{−3}} = {Bn_base:.0f} kN.",
        f"Gobierna el menor: Bn = min({Bn_col:.0f}; {Bn_base:.0f}) = {Bn:.0f} kN "
        f"(gobierna {gobierna}); resistencia de diseño φ·Bn = "
        f"{PHI_APLASTAMIENTO:g}·{Bn:.0f} = {phi_Bn:.0f} kN (φ = "
        f"{PHI_APLASTAMIENTO:g}, aplastamiento, Cap. 21).",
        f"Verificación: Bu = {Nu:.1f} kN {'≤' if Nu <= phi_Bn else '>'} "
        f"φ·Bn = {phi_Bn:.0f} kN → {'VERIFICA' if Nu <= phi_Bn else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="B.7 Aplastamiento (Bu ≤ φ·Bn)",
        demanda=Nu,
        capacidad=phi_Bn,
        unidad="kN",
        referencia=ref("aplastamiento"),
        detalle=(
            f"A1={columna.area*1e4:.0f} cm²; √(A2/A1)={sqrt_ratio:.3f}; "
            f"Bn_col={Bn_col:.0f} kN, Bn_base={Bn_base:.0f} kN → gobierna {gobierna}; "
            f"φ·Bn={phi_Bn:.0f} kN"
        ),
        pasos=pasos,
    )


def armadura_espera_minima(columna: Columna) -> float:
    """As mínima de espera a través de la interfaz [mm²] (art. 16.3.4.1)."""
    return 0.005 * columna.area * 1e6


# Coeficientes de fricción μ (Tabla 22.9.4.2), hormigón de peso normal.
_MU = {"monolitico": 1.4, "rugoso": 1.0, "no_rugoso": 0.6, "acero": 0.7}


def verif_corte_friccion(
    Vu_h: float, As_dowel: float, Nu: float, columna: Columna, horm: Hormigon,
    acero: Acero, superficie: str = "no_rugoso", compresion_permanente: bool = True,
) -> Verificacion:
    """B.7 — Corte por fricción en la junta columna-base (art. 22.9.4).

    Vn = μ·(Avf·fy + Nc), Nc = compresión permanente a través del plano
    (art. 22.9.4.5). Limitado por Tabla 22.9.4.4. φ = 0.75.

    Vu_h: corte horizontal mayorado [kN]; As_dowel: armadura que cruza la junta
    [mm²]; Nu: axial de compresión [kN] (se usa si compresion_permanente).
    """
    mu = _MU[superficie]
    fy = min(acero.fy, 420.0)  # límite fyt para corte por fricción (art. 20.2.1.3)
    Nc = Nu if compresion_permanente else 0.0
    # Avf·fy en kN: As[mm²]·fy[MPa] = N -> /1000.
    Vn_sin_limite = mu * (As_dowel * fy / 1000.0 + Nc)     # kN

    # Límite Tabla 22.9.4.4 (Ac = área de la interfaz ≈ columna). fc en MPa,
    # Ac en mm² -> límites en N -> /1000 kN.
    Ac_mm2 = columna.area * 1e6
    fc = horm.fc
    if superficie in ("monolitico", "rugoso"):
        Vn_max = min(0.2 * fc, 3.3 + 0.08 * fc, 11.0) * Ac_mm2 / 1000.0
    else:
        Vn_max = min(0.2 * fc, 5.5) * Ac_mm2 / 1000.0
    Vn = min(Vn_sin_limite, Vn_max)

    phi_Vn = PHI_CORTE * Vn
    pasos = [
        f"Corte horizontal mayorado en la junta columna-base: Vu = √(Vx²+Vy²) "
        f"= {Vu_h:.1f} kN (cortes de la combinación).",
        f"Coeficiente de fricción: μ = {mu:g} (superficie «{superficie}», "
        "Tabla 22.9.4.2, hormigón de peso normal).",
        f"Armadura que cruza la junta (espera/dowels): Avf = {As_dowel:.0f} mm²; "
        f"fy = {fy:g} MPa (limitado a 420 MPa para corte por fricción, "
        "art. 20.2.1.3); compresión permanente a través del plano: Nc = "
        f"{Nc:.1f} kN (art. 22.9.4.5"
        + (", axial mayorado de la combinación)." if compresion_permanente
           else "; no se computa por tratarse de una combinación de tracción)."),
        f"Vn = μ·(Avf·fy + Nc) = {mu:g}·({As_dowel:.0f}·{fy:g}·10^{{−3}} + {Nc:.1f}) "
        f"= {Vn_sin_limite:.0f} kN.",
        f"Límite superior (Tabla 22.9.4.4, sobre el área de la interfaz "
        f"Ac = {columna.area:.4f} m²): Vn,max = {Vn_max:.0f} kN → "
        f"Vn = min({Vn_sin_limite:.0f}; {Vn_max:.0f}) = {Vn:.0f} kN.",
        f"Resistencia de diseño: φ·Vn = {PHI_CORTE:g}·{Vn:.0f} = {phi_Vn:.0f} kN "
        f"(φ = {PHI_CORTE:g}, corte, Cap. 21).",
        f"Verificación: Vu = {Vu_h:.1f} kN {'≤' if Vu_h <= phi_Vn else '>'} "
        f"φ·Vn = {phi_Vn:.0f} kN → {'VERIFICA' if Vu_h <= phi_Vn else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="B.7 Corte por fricción junta (Vu ≤ φ·Vn)",
        demanda=Vu_h,
        capacidad=phi_Vn,
        unidad="kN",
        referencia=ref("corte_friccion"),
        detalle=(
            f"μ={mu:g} ({superficie}); Vn=μ·(As·fy+Nc)={Vn:.0f} kN "
            f"(límite {Vn_max:.0f} kN); φ·Vn={phi_Vn:.0f} kN"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.7 (cont.) — Anclaje en compresión de la armadura de espera (dowels)
# ---------------------------------------------------------------------------
_LDC_MIN = 0.200  # m (art. 25.4.9.1(b))


def longitud_desarrollo_compresion(
    db: float, horm: Hormigon, acero: Acero, confinada: bool = False,
) -> float:
    """Longitud de anclaje en compresión ldc [m] (art. 25.4.9).

    confinada: True si la barra está dentro de zuncho/estribos cerrados con
    separación ≤ 100 mm (art. 25.4.9.3, ψr=0.75); en dowels de zapata sin
    confinamiento especial, dejar en False (ψr=1.0).
    ldc = max[(0.24·fy·ψr/(λ√f'c)) ; 0.043·fy·ψr] · db ; ldc ≥ 200 mm.
    """
    ldc, _pasos = ldc_compresion_con_pasos(db, horm, acero, confinada)
    return ldc


def ldc_compresion_con_pasos(
    db: float, horm: Hormigon, acero: Acero, confinada: bool = False,
) -> tuple[float, list[str]]:
    """Como `longitud_desarrollo_compresion`, devolviendo además el desarrollo
    paso a paso (para la memoria de cálculo)."""
    fy = acero.fy
    psi_r = 0.75 if confinada else 1.0
    db_mm = db * 1000.0
    a = 0.24 * fy * psi_r / (LAMBDA_PESO_NORMAL * horm.raiz_fc)
    b = 0.043 * fy * psi_r
    ldc_mm = max(a, b) * db_mm
    ldc = max(ldc_mm / 1000.0, _LDC_MIN)
    pasos = [
        "Longitud de anclaje en compresión (art. 25.4.9): "
        "ldc = max[0.24·fy·ψr/(λ·√f'c); 0.043·fy·ψr]·db, con "
        f"ψr = {psi_r:g} ({'con confinamiento (zuncho o estribos, separación ≤100 mm)' if confinada else 'sin confinamiento especial'}, "
        f"art. 25.4.9.3), λ = {LAMBDA_PESO_NORMAL:g}, √f'c = {horm.raiz_fc:.3f} MPa.",
        f"ldc = max[0.24·{fy:g}·{psi_r:g}/({LAMBDA_PESO_NORMAL:g}·{horm.raiz_fc:.3f}); "
        f"0.043·{fy:g}·{psi_r:g}]·{db_mm:.0f} = max[{a:.2f}; {b:.2f}]·{db_mm:.0f} "
        f"= {ldc_mm:.0f} mm"
        + (" < 200 mm → se adopta el mínimo ldc = 200 mm (art. 25.4.9.1(b))."
           if ldc_mm < _LDC_MIN * 1000.0 else " (≥ 200 mm, art. 25.4.9.1(b))."),
    ]
    return ldc, pasos


def verif_anclaje_compresion(
    ldc: float, base: Base, pasos_ldc: list[str] | None = None,
) -> Verificacion:
    """B.7 — La longitud de anclaje en compresión debe caber dentro del
    canto disponible bajo la armadura de la columna (aprox. h − recubrimiento
    inferior − diámetro de la capa de flexión, aquí simplificado a h − recub).
    """
    disponible = base.h - base.recubrimiento
    pasos = list(pasos_ldc or [])
    pasos += [
        "Longitud vertical disponible dentro del canto de la base: "
        f"h − recubrimiento = {base.h*1000:.0f} − {base.recubrimiento*1000:.0f} "
        f"= {disponible*1000:.0f} mm.",
        f"Verificación: ldc = {ldc*1000:.0f} mm "
        f"{'≤' if ldc <= disponible else '>'} disponible = "
        f"{disponible*1000:.0f} mm → "
        f"{'VERIFICA' if ldc <= disponible else 'NO VERIFICA (aumentar h o reducir el diámetro de la espera)'}.",
    ]
    return Verificacion(
        nombre="B.7 Anclaje en compresión (dowels) (ldc ≤ disponible)",
        demanda=ldc,
        capacidad=disponible,
        unidad="m",
        referencia=ref("anclaje_compresion"),
        detalle=f"ldc={ldc*1000:.0f} mm; disponible en el canto = {disponible*1000:.0f} mm",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.9 — Levantamiento (Nu ≤ 0: tracción neta en el arranque de columna)
# ---------------------------------------------------------------------------
def verif_levantamiento(
    combo: Combinacion, base: Base, columna: Columna, suelo: Suelo,
    hormigon: Hormigon, factores_proy: FactoresProyecto | None = None,
    tronco: Tronco | None = None,
) -> Verificacion:
    """B.9 — Equilibrio al levantamiento cuando Nu ≤ 0 (`es_traccion`).

    Sin reacción de suelo que equilibrar, el mecanismo resistente es el peso
    propio de la base, el suelo de relleno que la cubre y, si está cargado,
    el peso propio del tronco de columna sobre la base (empuje pasivo
    lateral y fricción del fuste NO se incluyen, del lado de la seguridad).
    Misma lógica de FS que A.3 Vuelco (`geotecnia.verif_vuelco`), aplicada acá
    a la combinación MAYORADA porque el Bloque A solo evalúa combinaciones de
    servicio.

    tronco: datos del tronco de columna (altura); si se pasa, su peso propio
        (columna.area · tronco.altura · hormigon.peso_especifico) suma al
        peso resistente al levantamiento.

    demanda = FS requerido (`factores_proy.fs_levantamiento`);
    capacidad = FS obtenido = peso_resistente / |Nu|.
    """
    factores_proy = factores_proy or FactoresProyecto()
    W_base = peso_propio_base(base, hormigon)
    W_relleno = peso_relleno(base, columna, suelo)
    W_tronco = peso_tronco(tronco, columna, hormigon)
    peso_resistente = W_base + W_relleno + W_tronco
    Nu_traccion = -combo.N
    fs_obtenido = peso_resistente / Nu_traccion if Nu_traccion > 1e-9 else math.inf
    pasos = [
        f"La combinación da axial neto de TRACCIÓN en el arranque de columna: "
        f"Nu = {combo.N:.1f} kN ≤ 0 → tracción a equilibrar = {Nu_traccion:.1f} kN. "
        "No hay reacción de suelo: no aplican los chequeos por presión de "
        "contacto; se verifica el equilibrio global al levantamiento.",
        f"Peso propio de la base: W_base = L·B·h·γ_hormigón = {base.L:g}·{base.B:g}·"
        f"{base.h:g}·{hormigon.peso_especifico:g} = {W_base:.1f} kN.",
        f"Peso del relleno sobre la base: W_relleno = (A_base − A_col)·(Df − h)·"
        f"γ_suelo = {W_relleno:.1f} kN.",
    ]
    if tronco is not None:
        pasos.append(
            f"Peso propio del tronco de columna: W_tronco = A_col·altura_tronco·"
            f"γ_hormigón = {columna.area:.3f}·{tronco.altura:g}·"
            f"{hormigon.peso_especifico:g} = {W_tronco:.1f} kN."
        )
    pasos += [
        f"Peso resistente total: W = W_base + W_relleno"
        f"{' + W_tronco' if tronco is not None else ''} = {W_base:.1f} + "
        f"{W_relleno:.1f}"
        f"{f' + {W_tronco:.1f}' if tronco is not None else ''} = "
        f"{peso_resistente:.1f} kN (el empuje pasivo lateral y "
        "la fricción del fuste NO se incluyen, del lado de la seguridad).",
        (f"FS = W/|Nu| = {peso_resistente:.1f}/{Nu_traccion:.1f} = "
         f"{fs_obtenido:.2f} "
         f"{'≥' if fs_obtenido >= factores_proy.fs_levantamiento else '<'} "
         f"FS_requerido = {factores_proy.fs_levantamiento:g} → "
         f"{'VERIFICA' if fs_obtenido >= factores_proy.fs_levantamiento else 'NO VERIFICA'}."
         if Nu_traccion > 1e-9 else
         "Tracción neta nula → FS = ∞. VERIFICA."),
    ]
    return Verificacion(
        nombre="B.9 Levantamiento (arranque de columna en tracción)",
        demanda=factores_proy.fs_levantamiento,
        capacidad=fs_obtenido,
        unidad="(FS)",
        referencia=ref("levantamiento"),
        detalle=(
            f"Nu (tracción) = {Nu_traccion:.1f} kN; peso resistente "
            f"(base+relleno{'+tronco' if tronco is not None else ''}) = "
            f"{peso_resistente:.1f} kN; FS={fs_obtenido:.2f} ≥ {factores_proy.fs_levantamiento:g}"
        ),
        pasos=pasos,
    )


def verif_anclaje_traccion_espera(
    ld: float, base: Base, pasos_ld: list[str] | None = None,
    db: float | None = None, horm: Hormigon | None = None, acero: Acero | None = None,
    con_gancho: bool = False, confinamiento_favorable: bool = True,
) -> Verificacion:
    """B.9 — Anclaje en tracción de la armadura de espera (dowels) cuando el
    arranque de columna trabaja en tracción neta (Nu ≤ 0).

    La longitud disponible es el canto de la base menos el recubrimiento
    inferior (anclaje vertical; mismo criterio geométrico que
    `verif_anclaje_compresion`, pero con `ld` de tracción —
    `longitud_desarrollo_traccion`— en vez de compresión).

    con_gancho: True si los hierros de espera (o longitudinales del tronco,
        `Tronco.gancho_espera`) llevan gancho estándar a 90° en su extremo
        (art. 25.4.3). En ese caso la longitud requerida es ldh (más corta
        que ld) — aumenta la capacidad de anclaje y, con ella, la capacidad
        al levantamiento por tracción. Requiere db/horm/acero para calcular
        ldh (`ldh_traccion_con_pasos`); si no se pasan, se ignora.
    demanda = ld (o ldh con gancho), capacidad = disponible.
    """
    disponible = base.h - base.recubrimiento
    pasos = list(pasos_ld or [])
    pasos += [
        "Con el arranque de columna en tracción, la espera debe anclar en "
        "TRACCIÓN dentro del canto de la base. Longitud vertical disponible: "
        f"h − recubrimiento = {base.h*1000:.0f} − {base.recubrimiento*1000:.0f} "
        f"= {disponible*1000:.0f} mm.",
        f"Verificación con barra recta: ld = {ld*1000:.0f} mm "
        f"{'≤' if ld <= disponible else '>'} disponible = {disponible*1000:.0f} mm → "
        + ("VERIFICA." if ld <= disponible else "NO VERIFICA con barra recta."),
    ]

    demanda = ld
    con_gancho_calc = con_gancho and db is not None and horm is not None and acero is not None
    if con_gancho_calc:
        ldh, pasos_ldh = ldh_traccion_con_pasos(db, horm, acero, confinamiento_favorable)
        pasos.append(
            "Los hierros de espera (o longitudinales del tronco) se disponen "
            "con gancho estándar a 90° en su extremo (art. 25.4.3), para "
            "reducir la longitud de anclaje requerida y aumentar la capacidad "
            "al levantamiento por tracción:"
        )
        pasos += pasos_ldh
        pasos.append(
            f"Verificación con gancho: ldh = {ldh*1000:.0f} mm "
            f"{'≤' if ldh <= disponible else '>'} disponible = {disponible*1000:.0f} mm → "
            + ("VERIFICA con gancho a 90°." if ldh <= disponible else
               "NO VERIFICA ni con gancho → reducir diámetro de barra o aumentar el canto.")
        )
        demanda = ldh
    elif ld > disponible:
        pasos.append(
            "→ usar gancho, cabeza de anclaje o placa/perno de anclaje "
            "(configurar patilla/gancho en los hierros de espera del tronco "
            "de columna, `Tronco.gancho_espera`, para aumentar la capacidad "
            "al levantamiento)."
        )

    v_nombre = "B.9 Anclaje en tracción de la espera (ld ≤ disponible)"
    if con_gancho_calc:
        v_nombre += " — con gancho"
    return Verificacion(
        nombre=v_nombre,
        demanda=demanda,
        capacidad=disponible,
        unidad="m",
        referencia=ref("anclaje"),
        detalle=(
            f"{'ldh' if con_gancho_calc else 'ld'}={demanda*1000:.0f} mm; "
            f"disponible en el canto = {disponible*1000:.0f} mm"
            + ("" if demanda <= disponible else
               "  → longitud insuficiente: usar gancho, cabeza de anclaje o placa/perno de anclaje")
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.9 (cont.) — Flexión invertida y armadura SUPERIOR bajo levantamiento
# ---------------------------------------------------------------------------
def momento_levantamiento_con_pasos(
    base: Base, columna: Columna, direccion: str, hormigon: Hormigon, suelo: Suelo,
    ancho: float | None = None,
) -> tuple[float, list[str]]:
    """Mu [kN·m] en la sección crítica (cara de columna) de la flexión
    INVERTIDA que arma la cara SUPERIOR cuando Nu ≤ 0 (B.9, levantamiento).

    Sin reacción de suelo, el peso propio de la base y el del relleno sobre
    ella —cargas gravitatorias UNIFORMES, w = γ_hormigón·h + γ_suelo·(Df−h)
    [kPa]— "cuelgan" del único apoyo (la columna, en tracción): el voladizo
    se flexiona en sentido opuesto al de la presión de contacto habitual y
    traicona la cara SUPERIOR. Corte de cuerpo libre estáticamente
    determinado (el momento en la cara de columna depende solo del peso
    sobre el voladizo y su brazo, no requiere conocer la reacción en la
    columna): Mu = w·ancho·voladizo²/2, tomando el mayor de los dos lados (±).

    ancho: ancho de la franja de diseño [m] (por defecto, todo el lado
        perpendicular de la base: B para dirección x, L para dirección y —
        igual criterio que B.4/`momento_mayorado`). Pasar la longitud
        tributaria de una columna para usarlo en una base combinada.

    El peso propio del tronco de columna NO se incluye: baja directo por la
    columna al suelo (o, en tracción, es sostenido directamente por ella) y
    no flexiona el voladizo de la base.
    """
    w = hormigon.peso_especifico * base.h + suelo.peso_especifico * base.suelo_sobre_base

    if direccion == "x":
        b = ancho if ancho is not None else base.B
        vol_pos = base.L / 2.0 - columna.cara_x_pos
        vol_neg = columna.cara_x_neg - (-base.L / 2.0)
    elif direccion == "y":
        b = ancho if ancho is not None else base.L
        vol_pos = base.B / 2.0 - columna.cara_y_pos
        vol_neg = columna.cara_y_neg - (-base.B / 2.0)
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")

    m_pos = w * b * vol_pos ** 2 / 2.0
    m_neg = w * b * vol_neg ** 2 / 2.0
    Mu = max(m_pos, m_neg)
    voladizo_gob = vol_pos if m_pos >= m_neg else vol_neg

    pasos = [
        "Con Nu ≤ 0 (tracción neta en el arranque de columna, B.9) no hay "
        "reacción de suelo: el peso propio de la base y el del relleno sobre "
        "ella flexionan el voladizo en sentido INVERTIDO al habitual (la base "
        "\"cuelga\" del único apoyo, la columna en tracción), traccionando la "
        "cara SUPERIOR — se arma esa cara con el mismo procedimiento de B.4/B.5.",
        f"Carga gravitatoria uniforme: w = γ_hormigón·h + γ_suelo·(Df−h) = "
        f"{hormigon.peso_especifico:g}·{base.h:g} + {suelo.peso_especifico:g}·"
        f"{base.suelo_sobre_base:g} = {w:.2f} kPa (no incluye el peso del tronco "
        "de columna, que no flexiona el voladizo de la base).",
        f"Momento en la sección crítica (cara de columna, mismo criterio de "
        f"B.4, art. 13.2.7.1), corte de cuerpo libre del voladizo: "
        f"Mu = w·ancho·voladizo²/2, con voladizo + = {vol_pos:.3f} m, "
        f"voladizo − = {vol_neg:.3f} m (ancho = {b:g} m) → gobierna "
        f"voladizo = {voladizo_gob:.3f} m → Mu = {Mu:.1f} kN·m.",
    ]
    return Mu, pasos


def dimensionar_armadura_superior_levantamiento(
    base: Base, columna: Columna, direccion: str, hormigon: Hormigon, acero: Acero,
    suelo: Suelo, d: float, ancho: float | None = None,
) -> ResultadoFlexion:
    """B.9 — Arma la cara SUPERIOR de la base para la flexión invertida bajo
    levantamiento (Nu ≤ 0), reutilizando `dimensionar_flexion` con el Mu de
    `momento_levantamiento_con_pasos`.

    d: altura útil de la capa superior correspondiente a esta dirección. La
    geometría (`Base`) no distingue recubrimiento superior/inferior, así que
    se reutiliza el mismo `d` calculado para la capa inferior de esa
    dirección (`altura_util`) — válido si el recubrimiento adoptado es igual
    en ambas caras.
    """
    Mu, pasos_mu = momento_levantamiento_con_pasos(base, columna, direccion, hormigon, suelo, ancho)
    b = ancho if ancho is not None else (base.B if direccion == "x" else base.L)
    rf = dimensionar_flexion(Mu, b, d, base, hormigon, acero)
    v = rf.verificacion
    # El primer paso de `dimensionar_flexion` describe la obtención de Mu por
    # integración de la presión de contacto — no aplica acá (Mu viene del
    # peso propio + relleno, ver `pasos_mu`) — se reemplaza por ese desarrollo.
    v2 = replace(
        v,
        nombre=f"B.9 Flexión armadura superior — levantamiento (dir. {direccion})",
        pasos=pasos_mu + v.pasos[1:],
    )
    return replace(rf, verificacion=v2)


# ---------------------------------------------------------------------------
# Distribución de armadura en franja central (bases rectangulares, art. 13.3.3.3)
# ---------------------------------------------------------------------------
@dataclass
class DistribucionFranja:
    """Reparto de la armadura de la dirección corta en bases rectangulares.

    banda_ancho: ancho de la franja central (= lado corto), centrada en la
        columna [m]. As_banda: armadura concentrada en esa franja [mm²].
    As_resto: armadura repartida en las dos zonas exteriores [mm²] (total).
    gamma_s: fracción de As en la franja central.
    """

    direccion_corta: str       # "x" o "y": cuál de las dos armaduras se bandea
    beta: float
    gamma_s: float
    banda_ancho: float
    As_banda: float
    As_resto: float


def distribucion_franja_central(
    base: Base, As_x: float, As_y: float,
) -> DistribucionFranja | None:
    """Reparto en franja central para bases rectangulares (art. 13.3.3.3).

    La armadura en la dirección LARGA se distribuye uniforme en todo el ancho
    (ya lo hace `dimensionar_flexion`); la de la dirección CORTA concentra una
    fracción γs=2/(β+1) en una franja central de ancho = lado corto.

    As_x es la armadura cuyas barras corren paralelas a x (resiste el volado en
    x, repartida sobre el ancho B); As_y corre paralela a y (repartida sobre L).
    Si L=B (base cuadrada) no aplica banda (devuelve None; art. 13.3.3.2:
    uniforme en ambas direcciones).
    """
    L, B = base.L, base.B
    if math.isclose(L, B, rel_tol=1e-9):
        return None

    beta = max(L, B) / min(L, B)
    gamma_s = 2.0 / (beta + 1.0)

    if L > B:
        # B es el lado corto -> As_y (repartida sobre L) es la de dirección corta.
        direccion_corta, As_corta, banda_ancho = "y", As_y, B
    else:
        direccion_corta, As_corta, banda_ancho = "x", As_x, L

    return DistribucionFranja(
        direccion_corta=direccion_corta,
        beta=beta,
        gamma_s=gamma_s,
        banda_ancho=banda_ancho,
        As_banda=gamma_s * As_corta,
        As_resto=(1.0 - gamma_s) * As_corta,
    )


# ---------------------------------------------------------------------------
# B.8 — Separación de armadura
# ---------------------------------------------------------------------------
def area_barra(db: float) -> float:
    """Área de una barra circular de diámetro db [m] -> [mm²]."""
    db_mm = db * 1000.0
    return math.pi * db_mm**2 / 4.0


def separacion_barras(As_total: float, ancho: float, db: float, recub: float) -> tuple[int, float]:
    """Número de barras y separación entre ejes [m] para cubrir As_total en un
    ancho dado, con diámetro db y recubrimiento lateral recub.

    Devuelve (n_barras, separacion_centro_a_centro).
    """
    n = max(2, math.ceil(As_total / area_barra(db)))
    disponible = ancho - 2.0 * (recub + db / 2.0)
    s = disponible / (n - 1)
    return n, s


def verif_separacion_maxima(s: float, base: Base, seccion_critica: bool = True) -> Verificacion:
    """B.8 — s ≤ min(2h;300mm) en sección crítica, min(3h;300mm) en otras
    (art. 8.7.2.2). demanda=s, capacidad=s_max.
    """
    factor = 2.0 if seccion_critica else 3.0
    s_max = min(factor * base.h, 0.300)
    pasos = [
        f"Separación máxima admitida en la sección "
        f"{'crítica' if seccion_critica else 'no crítica'} (art. 8.7.2.2): "
        f"s_max = min({factor:g}·h; 300 mm) = min({factor:g}·{base.h*1000:.0f}; "
        f"300) = {s_max*1000:.0f} mm.",
        f"Verificación: s = {s*1000:.0f} mm (separación entre ejes de barras "
        f"adoptada) {'≤' if s <= s_max else '>'} s_max = {s_max*1000:.0f} mm → "
        f"{'VERIFICA' if s <= s_max else 'NO VERIFICA (agregar barras)'}.",
    ]
    return Verificacion(
        nombre="B.8 Separación máxima de armadura",
        demanda=s,
        capacidad=s_max,
        unidad="m",
        referencia=ref("separacion_maxima"),
        detalle=f"s={s*1000:.0f} mm ≤ min({factor:g}h; 300mm) = {s_max*1000:.0f} mm",
        pasos=pasos,
    )


def verif_separacion_minima(
    s: float, db: float, d_agg: float = 0.020,
) -> Verificacion:
    """B.8 — separación libre ≥ max(25mm; db; (4/3)dagg) (art. 25.2.1).

    d_agg: tamaño máximo nominal del agregado grueso [m]; 20 mm por defecto
    (valor típico a confirmar contra la granulometría real del hormigón).
    demanda = s_min requerida, capacidad = separación libre disponible.
    """
    s_libre = s - db   # separación entre ejes menos un diámetro = libre
    s_min = max(0.025, db, (4.0 / 3.0) * d_agg)
    pasos = [
        f"Separación libre entre barras: s_libre = s − db = {s*1000:.0f} − "
        f"{db*1000:.0f} = {s_libre*1000:.0f} mm (separación entre ejes menos "
        "un diámetro).",
        "Mínimo reglamentario (art. 25.2.1): s_min = max(25 mm; db; (4/3)·dagg) "
        f"= max(25; {db*1000:.0f}; (4/3)·{d_agg*1000:.0f}) = {s_min*1000:.0f} mm "
        f"(dagg = {d_agg*1000:.0f} mm supuesto — confirmar contra la "
        "granulometría real del hormigón).",
        f"Verificación: s_libre = {s_libre*1000:.0f} mm "
        f"{'≥' if s_libre >= s_min else '<'} s_min = {s_min*1000:.0f} mm → "
        f"{'VERIFICA' if s_libre >= s_min else 'NO VERIFICA (menos barras o mayor diámetro)'}.",
    ]
    return Verificacion(
        nombre="B.8 Separación mínima de armadura",
        demanda=s_min,
        capacidad=s_libre,
        unidad="m",
        referencia=ref("separacion_minima"),
        detalle=(
            f"s_libre={s_libre*1000:.0f} mm ≥ max(25; db={db*1000:.0f}; "
            f"(4/3)·dagg={(4/3)*d_agg*1000:.0f}) mm = {s_min*1000:.0f} mm"
            "  [dagg supuesto: confirmar contra granulometría real]"
        ),
        pasos=pasos,
    )


# ===========================================================================
# Bloque C — Tronco de columna (pedestal)
# ===========================================================================
# El tronco se verifica con la MISMA sección que la columna (`Columna.bx/by`,
# `Columna.area`); su armadura, estribos y recubrimiento son los de `Tronco`.
# Las solicitaciones se toman en la sección crítica del tronco (su apoyo
# sobre la base): el corte de la combinación se traslada a través de la
# altura del tronco de la misma forma que en B.3/§4 (momento adicional
# Vx·h_tronco, Vy·h_tronco); el axial se toma igual al de la combinación (no
# se le suma el peso propio del tronco, del lado de la seguridad).
_CUANTIA_MIN_TRONCO = CUANTIA_MIN_COLUMNA
_CUANTIA_MAX_TRONCO = CUANTIA_MAX_COLUMNA
_N_BARRAS_MIN_TRONCO = N_BARRAS_MIN_COLUMNA_ESTRIBOS
PHI_COMPRESION_TRONCO = PHI_COMPRESION_CONTROLADA_ESTRIBOS
_ESBELTEZ_LIMITE_PEDESTAL_SIMPLE = 3.0  # altura/menor lado (Cap. 14)


def area_acero_tronco(tronco: Tronco) -> float:
    """Área total de armadura longitudinal del tronco [mm²]. Si se cargó la
    armadura barra a barra (`n_esquina`/`n_cara_x`/`n_cara_y`) y los grupos
    tienen distinto diámetro, suma el área de cada grupo con su propio
    diámetro; si no, usa `n_barras_long`·área(`d_barras_long`)."""
    if tronco.n_esquina or tronco.n_cara_x or tronco.n_cara_y:
        return (
            tronco.n_esquina * area_barra(tronco.diametro_esquina)
            + 2 * tronco.n_cara_x * area_barra(tronco.diametro_cara_x)
            + 2 * tronco.n_cara_y * area_barra(tronco.diametro_cara_y)
        )
    return tronco.n_barras_long * area_barra(tronco.d_barras_long)


def _demanda_tronco(combo: Combinacion, tronco: Tronco) -> tuple[float, float, float]:
    """(N, Mx_pie, My_pie) [kN, kN·m] en la sección crítica del tronco (su
    apoyo sobre la base), trasladando el corte a través de la altura del
    tronco. N no incluye el peso propio del tronco (del lado de la
    seguridad, ver `verif_levantamiento` para el peso propio)."""
    h = tronco.altura
    return combo.N, combo.Mx + combo.Vy * h, combo.My + combo.Vx * h


# ---------------------------------------------------------------------------
# C.1 — Recubrimiento
# ---------------------------------------------------------------------------
def verif_recubrimiento_tronco(
    tronco: Tronco, con_capa_limpieza: bool = False, control_ejecucion: bool = False,
) -> Verificacion:
    """C.1 — Recubrimiento adoptado del tronco ≥ mínimo reglamentario (Tabla
    20.5.1.3.1). Por defecto se toma el caso (b), contacto directo con el
    suelo/aire libre (el tronco sobresale de la base; no se cuela sobre capa
    de limpieza como la base misma).
    """
    db_gob = tronco.diametro_max_long
    r_min = recubrimiento_minimo(db_gob, con_capa_limpieza, control_ejecucion)
    caso = "sobre capa de limpieza" if con_capa_limpieza else "contacto directo con el suelo/aire libre"
    pasos = [
        f"Caso de la Tabla 20.5.1.3.1 para el tronco: hormigón {caso}"
        + (f", db = {db_gob*1000:.0f} mm (mayor diámetro entre los grupos de "
           "armadura longitudinal, si difieren)" if not con_capa_limpieza else "")
        + f" → recubrimiento mínimo = {r_min*1000:.0f} mm.",
        f"Verificación: adoptado = {tronco.recubrimiento*1000:.0f} mm "
        f"{'≥' if tronco.recubrimiento >= r_min else '<'} mínimo = {r_min*1000:.0f} mm → "
        f"{'VERIFICA' if tronco.recubrimiento >= r_min else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="C.1 Recubrimiento mínimo (tronco)",
        demanda=r_min,
        capacidad=tronco.recubrimiento,
        unidad="m",
        referencia=ref("recubrimiento_minimo"),
        detalle=f"mínimo={r_min*1000:.0f} mm; adoptado={tronco.recubrimiento*1000:.0f} mm",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.2 — Cuantía de armadura longitudinal (tronco armado)
# ---------------------------------------------------------------------------
def verif_cuantia_minima_tronco(tronco: Tronco, columna: Columna) -> Verificacion:
    """C.2 — ρg = Ast/Ag ≥ 1% (art. 10.6.1.1). Solo aplica si el tronco lleva
    armadura longitudinal (`n_barras_long > 0`); para tronco sin armar ver
    `verif_esbeltez_pedestal_simple`/`verif_compresion_pedestal_simple`."""
    Ag = columna.area * 1e6
    Ast = area_acero_tronco(tronco)
    rho = Ast / Ag
    if tronco.n_esquina or tronco.n_cara_x or tronco.n_cara_y:
        detalle_ast = (
            f"Ast = 4·Ab(Ø{tronco.diametro_esquina*1000:.0f}) + "
            f"2·{tronco.n_cara_x}·Ab(Ø{tronco.diametro_cara_x*1000:.0f}) + "
            f"2·{tronco.n_cara_y}·Ab(Ø{tronco.diametro_cara_y*1000:.0f}) = {Ast:.0f} mm²"
            if tronco.n_esquina else
            f"Ast = 2·{tronco.n_cara_x}·Ab(Ø{tronco.diametro_cara_x*1000:.0f}) + "
            f"2·{tronco.n_cara_y}·Ab(Ø{tronco.diametro_cara_y*1000:.0f}) = {Ast:.0f} mm²"
        )
    else:
        detalle_ast = (
            f"Ast = n·Ab = {tronco.n_barras_long}·"
            f"{area_barra(tronco.d_barras_long):.0f} = {Ast:.0f} mm²"
        )
    pasos = [
        f"Armadura longitudinal adoptada: {detalle_ast}; "
        f"Ag = bx·by = {columna.bx:g}·{columna.by:g}·10^6 = {Ag:.0f} mm².",
        f"Cuantía: ρg = Ast/Ag = {Ast:.0f}/{Ag:.0f} = {rho:.4f}.",
        f"Verificación: ρg = {rho:.4f} {'≥' if rho >= _CUANTIA_MIN_TRONCO else '<'} "
        f"1% (art. 10.6.1.1) → {'VERIFICA' if rho >= _CUANTIA_MIN_TRONCO else 'NO VERIFICA (agregar barras o mayor diámetro)'}.",
    ]
    return Verificacion(
        nombre="C.2 Cuantía mínima de armadura longitudinal (tronco)",
        demanda=_CUANTIA_MIN_TRONCO,
        capacidad=rho,
        unidad="(ρg)",
        referencia=ref("cuantia_tronco"),
        detalle=f"ρg={rho:.4f} ≥ {_CUANTIA_MIN_TRONCO:g}",
        pasos=pasos,
    )


def verif_cuantia_maxima_tronco(tronco: Tronco, columna: Columna) -> Verificacion:
    """C.2 — ρg = Ast/Ag ≤ 8% (art. 10.6.1.1)."""
    Ag = columna.area * 1e6
    Ast = area_acero_tronco(tronco)
    rho = Ast / Ag
    pasos = [
        f"Cuantía adoptada: ρg = Ast/Ag = {Ast:.0f}/{Ag:.0f} = {rho:.4f}.",
        f"Verificación: ρg = {rho:.4f} {'≤' if rho <= _CUANTIA_MAX_TRONCO else '>'} "
        f"8% (art. 10.6.1.1) → {'VERIFICA' if rho <= _CUANTIA_MAX_TRONCO else 'NO VERIFICA (reducir barras/diámetro o aumentar la sección)'}.",
    ]
    return Verificacion(
        nombre="C.2 Cuantía máxima de armadura longitudinal (tronco)",
        demanda=rho,
        capacidad=_CUANTIA_MAX_TRONCO,
        unidad="(ρg)",
        referencia=ref("cuantia_tronco"),
        detalle=f"ρg={rho:.4f} ≤ {_CUANTIA_MAX_TRONCO:g}",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.2 (alternativa) — Pedestal de hormigón simple (tronco sin armar)
# ---------------------------------------------------------------------------
def verif_esbeltez_pedestal_simple(tronco: Tronco, columna: Columna) -> Verificacion:
    """C.2 — Cuando el tronco no lleva armadura longitudinal (pedestal de
    hormigón simple, Cap. 14): relación altura/menor lado ≤ 3."""
    menor_lado = min(columna.bx, columna.by)
    esbeltez = tronco.altura / menor_lado
    pasos = [
        f"Tronco sin armadura longitudinal (n_barras_long=0): se verifica "
        "como pedestal de hormigón SIMPLE (Cap. 14).",
        f"Esbeltez: altura/menor lado = {tronco.altura:g}/{menor_lado:g} = {esbeltez:.2f}.",
        f"Verificación: {esbeltez:.2f} {'≤' if esbeltez <= _ESBELTEZ_LIMITE_PEDESTAL_SIMPLE else '>'} "
        f"3 → {'VERIFICA' if esbeltez <= _ESBELTEZ_LIMITE_PEDESTAL_SIMPLE else 'NO VERIFICA (armar el tronco o reducir su altura)'}.",
    ]
    return Verificacion(
        nombre="C.2 Esbeltez del pedestal de hormigón simple (tronco)",
        demanda=esbeltez,
        capacidad=_ESBELTEZ_LIMITE_PEDESTAL_SIMPLE,
        unidad="(altura/lado)",
        referencia=ref("pedestal_simple_tronco"),
        detalle=f"altura/menor lado={esbeltez:.2f} ≤ 3",
        pasos=pasos,
    )


def verif_compresion_pedestal_simple(
    combo: Combinacion, tronco: Tronco, columna: Columna, hormigon: Hormigon,
) -> Verificacion:
    """C.2 — Resistencia a compresión pura del pedestal de hormigón simple:
    φPn = φ·0.85·f'c·Ag (φ=0.60), válida solo si la excentricidad de la
    combinación cae dentro del núcleo central de la sección (e ≤ h/6 en
    ambas direcciones) y el axial es de compresión — un pedestal sin armar
    no admite tracción ni excentricidades apreciables.
    """
    N, Mx_pie, My_pie = _demanda_tronco(combo, tronco)
    ex = abs(My_pie) / N if N > 0 else math.inf
    ey = abs(Mx_pie) / N if N > 0 else math.inf
    dentro_nucleo = N > 0 and ex <= columna.bx / 6.0 and ey <= columna.by / 6.0

    Ag_mm2 = columna.area * 1e6
    Pn = 0.85 * hormigon.fc * Ag_mm2 / 1000.0    # kN
    phi_Pn = PHI_PEDESTAL_SIMPLE * Pn

    pasos = [
        f"Excentricidades en la sección crítica del tronco: ex = |My_pie|/N = "
        f"{ex*1000:.0f} mm, ey = |Mx_pie|/N = {ey*1000:.0f} mm "
        f"(N = {N:.1f} kN; My_pie = {My_pie:.1f}, Mx_pie = {Mx_pie:.1f} kN·m, "
        "trasladados a través de la altura del tronco).",
        f"Núcleo central de la sección: ex ≤ bx/6 = {columna.bx/6*1000:.0f} mm, "
        f"ey ≤ by/6 = {columna.by/6*1000:.0f} mm → "
        + ("dentro del núcleo, sin tracción." if dentro_nucleo
           else "FUERA del núcleo o con tracción neta: un pedestal sin armar "
                "no admite esta solicitación → requiere armadura longitudinal."),
    ]
    if dentro_nucleo:
        pasos += [
            f"Resistencia a compresión pura: Pn = 0.85·f'c·Ag = 0.85·{hormigon.fc:g}·"
            f"{Ag_mm2:.0f}·10^{{−3}} = {Pn:.0f} kN; φPn = {PHI_PEDESTAL_SIMPLE:g}·"
            f"{Pn:.0f} = {phi_Pn:.0f} kN (φ = {PHI_PEDESTAL_SIMPLE:g}, hormigón "
            "estructural simple, Cap. 14).",
            f"Verificación: N = {N:.1f} kN {'≤' if N <= phi_Pn else '>'} φPn = "
            f"{phi_Pn:.0f} kN → {'VERIFICA' if N <= phi_Pn else 'NO VERIFICA'}.",
        ]
        demanda, capacidad = N, phi_Pn
    else:
        demanda, capacidad = 1.0, 0.0

    return Verificacion(
        nombre="C.2 Compresión del pedestal de hormigón simple (tronco)",
        demanda=demanda,
        capacidad=capacidad,
        unidad="kN",
        referencia=ref("pedestal_simple_tronco"),
        detalle=(
            f"N={N:.1f} kN; φPn={phi_Pn:.0f} kN"
            if dentro_nucleo else
            "Excentricidad fuera del núcleo o tracción neta: requiere armadura longitudinal"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.3 — Cantidad mínima de barras longitudinales
# ---------------------------------------------------------------------------
def verif_n_barras_tronco(tronco: Tronco) -> Verificacion:
    """C.3 — n_barras_long ≥ 4 (art. 10.7.3.1, columnas con estribos
    rectangulares)."""
    pasos = [
        f"Cantidad de barras longitudinales adoptada: n = {tronco.n_barras_long}.",
        f"Verificación: n = {tronco.n_barras_long} {'≥' if tronco.n_barras_long >= _N_BARRAS_MIN_TRONCO else '<'} "
        f"{_N_BARRAS_MIN_TRONCO} (art. 10.7.3.1, columnas con estribos rectangulares) → "
        f"{'VERIFICA' if tronco.n_barras_long >= _N_BARRAS_MIN_TRONCO else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="C.3 Cantidad mínima de barras longitudinales (tronco)",
        demanda=_N_BARRAS_MIN_TRONCO,
        capacidad=tronco.n_barras_long,
        unidad="barras",
        referencia=ref("n_barras_tronco"),
        detalle=f"n={tronco.n_barras_long} ≥ {_N_BARRAS_MIN_TRONCO}",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.4 — Separación de armadura longitudinal (posiciones reales alrededor del
# núcleo de la sección — reutilizadas también por la flexocompresión, C.7)
# ---------------------------------------------------------------------------
def _d_prima_tronco(tronco: Tronco, diametro: float | None = None) -> float:
    """Distancia del borde de la sección al eje de una barra longitudinal
    [m]: recubrimiento + diámetro de estribo + diámetro de barra/2.
    `diametro`: diámetro de la barra en cuestión [m]; si no se indica, se usa
    `tronco.d_barras_long` (grupo único, sin distinguir esquina/cara)."""
    db = tronco.d_barras_long if diametro is None else diametro
    return tronco.recubrimiento + tronco.d_estribos + db / 2.0


def _posiciones_y_diametros_barras_tronco(
    tronco: Tronco, columna: Columna,
) -> list[tuple[float, float, float]]:
    """Coordenadas (x, y) [m] y diámetro [m] de cada barra longitudinal del
    tronco, respecto del centro de la sección, recorriendo el núcleo de la
    sección en sentido antihorario a partir de la esquina (cx, −cy).

    Si se cargaron `n_esquina`/`n_cara_x`/`n_cara_y` (armadura descripta
    barra a barra: esquinas + intermedias por cara), se ubica cada barra en
    su posición real —una en cada esquina y las intermedias de cada cara
    equiespaciadas entre sus dos esquinas— con el diámetro propio de su
    grupo (`Tronco.diametro_esquina`/`diametro_cara_x`/`diametro_cara_y`),
    que puede diferir entre esquina y caras: la coordenada normal a la cara
    de cada grupo (x para las caras ±x, y para las ±y) se calcula con el
    diámetro de ESE grupo, así que barras de distinto diámetro no quedan
    forzadas a compartir el mismo recubrimiento efectivo. Si no se cargó la
    descripción barra a barra (sólo `n_barras_long`), se usa una
    distribución uniforme por longitud de arco en el perímetro del núcleo,
    todas con `d_barras_long` — idealización habitual para diagramas de
    interacción cuando no se conoce la distribución barra a barra exacta;
    conservadora frente a concentrar toda la armadura en dos capas extremas
    (que sobrestima el brazo de palanca disponible)."""
    if tronco.n_esquina or tronco.n_cara_x or tronco.n_cara_y:
        d_esq = tronco.diametro_esquina
        d_cx = tronco.diametro_cara_x
        d_cy = tronco.diametro_cara_y
        if tronco.n_esquina:
            cx_ref = columna.bx / 2.0 - _d_prima_tronco(tronco, d_esq)
            cy_ref = columna.by / 2.0 - _d_prima_tronco(tronco, d_esq)
        else:
            # Sin esquineros: los vértices son sólo una referencia geométrica
            # para interpolar las barras de cara a lo largo del perímetro.
            cx_ref = columna.bx / 2.0 - _d_prima_tronco(tronco, tronco.d_barras_long)
            cy_ref = columna.by / 2.0 - _d_prima_tronco(tronco, tronco.d_barras_long)
        cx_cara_x = columna.bx / 2.0 - _d_prima_tronco(tronco, d_cx)
        cy_cara_y = columna.by / 2.0 - _d_prima_tronco(tronco, d_cy)
        if cx_ref <= 0 or cy_ref <= 0 or cx_cara_x <= 0 or cy_cara_y <= 0:
            raise ValueError(
                "El tronco no tiene lugar para alojar la armadura longitudinal "
                "con el recubrimiento y los diámetros indicados (revisar bx/by, "
                "recubrimiento, d_estribos y los diámetros de esquina/cara)."
            )

        esquinas = (
            [(cx_ref, -cy_ref, d_esq), (cx_ref, cy_ref, d_esq),
             (-cx_ref, cy_ref, d_esq), (-cx_ref, -cy_ref, d_esq)]
            if tronco.n_esquina else [None] * 4
        )
        vertices = [(cx_ref, -cy_ref), (cx_ref, cy_ref), (-cx_ref, cy_ref), (-cx_ref, -cy_ref)]
        # (eje normal a la cara, cantidad de barras, coordenada fija en ese
        # eje —con el diámetro propio del grupo—, diámetro del grupo).
        caras = [
            ("x", tronco.n_cara_x, cx_cara_x, d_cx),     # cara +x
            ("y", tronco.n_cara_y, cy_cara_y, d_cy),     # cara +y
            ("x", tronco.n_cara_x, -cx_cara_x, d_cx),    # cara -x
            ("y", tronco.n_cara_y, -cy_cara_y, d_cy),    # cara -y
        ]
        pts: list[tuple[float, float, float]] = []
        for i in range(4):
            if esquinas[i] is not None:
                pts.append(esquinas[i])
            (x0, y0), (x1, y1) = vertices[i], vertices[(i + 1) % 4]
            eje, n_cara, fijo, d_cara = caras[i]
            for k in range(1, n_cara + 1):
                t = k / (n_cara + 1)
                if eje == "x":
                    pts.append((fijo, y0 + (y1 - y0) * t, d_cara))
                else:
                    pts.append((x0 + (x1 - x0) * t, fijo, d_cara))
        return pts

    d_prima = _d_prima_tronco(tronco, tronco.d_barras_long)
    cx = columna.bx / 2.0 - d_prima
    cy = columna.by / 2.0 - d_prima
    if cx <= 0 or cy <= 0:
        raise ValueError(
            "El tronco no tiene lugar para alojar la armadura longitudinal "
            "con el recubrimiento y el diámetro de estribo indicados "
            "(revisar bx/by, recubrimiento y d_estribos)."
        )

    n = tronco.n_barras_long
    perim = 4.0 * (cx + cy)
    pts = []
    for i in range(n):
        s = (perim * i) / n
        if s < 2.0 * cy:
            x, y = cx, -cy + s
        elif s < 2.0 * cy + 2.0 * cx:
            x, y = cx - (s - 2.0 * cy), cy
        elif s < 4.0 * cy + 2.0 * cx:
            x, y = -cx, cy - (s - 2.0 * cy - 2.0 * cx)
        else:
            x, y = -cx + (s - 4.0 * cy - 2.0 * cx), -cy
        pts.append((x, y, tronco.d_barras_long))
    return pts


def _posiciones_barras_tronco(tronco: Tronco, columna: Columna) -> list[tuple[float, float]]:
    """Coordenadas (x, y) [m] de las barras longitudinales del tronco (ver
    `_posiciones_y_diametros_barras_tronco`), sin el diámetro por barra."""
    return [(x, y) for x, y, _d in _posiciones_y_diametros_barras_tronco(tronco, columna)]


def verif_separacion_barras_tronco(
    tronco: Tronco, columna: Columna, d_agg: float = 0.020,
) -> Verificacion:
    """C.4 — Separación libre entre barras longitudinales del tronco ≥
    max(25 mm; db; (4/3)·dagg) (art. 25.2.1), tomando el par de barras
    adyacentes con menor separación libre en su distribución real alrededor
    del núcleo (`_posiciones_y_diametros_barras_tronco`). Si las barras
    adyacentes tienen distinto diámetro (p. ej. esquina vs. cara), se toma
    el mayor de los dos para la separación libre y el mínimo reglamentario,
    del lado de la seguridad."""
    pts = _posiciones_y_diametros_barras_tronco(tronco, columna)
    n = len(pts)
    if n >= 2:
        pares = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
        p1, p2 = min(
            pares,
            key=lambda par: math.dist(par[0][:2], par[1][:2]) - max(par[0][2], par[1][2]),
        )
        s_centro = math.dist(p1[:2], p2[:2])
        db_par = max(p1[2], p2[2])
    else:
        s_centro = columna.bx
        db_par = tronco.diametro_max_long
    v = verif_separacion_minima(s_centro, db_par, d_agg)
    return replace(
        v, nombre="C.4 Separación mínima de armadura longitudinal (tronco)",
        pasos=[
            f"Separación entre ejes de barras adyacentes (distribución real "
            f"alrededor del núcleo de la sección): s = {s_centro*1000:.0f} mm "
            "(el par de barras adyacentes con menor separación libre; se toma "
            f"el mayor diámetro del par, Ø{db_par*1000:.0f} mm, del lado de la "
            "seguridad, si difieren)."
        ] + v.pasos,
    )


# ---------------------------------------------------------------------------
# C.5 — Estribos: separación máxima
# ---------------------------------------------------------------------------
def verif_estribos_tronco(tronco: Tronco, columna: Columna) -> Verificacion:
    """C.5 — Separación máxima de estribos del tronco (art. 25.7.2.1):
    s ≤ min(16·db_long; 48·db_estribo; menor lado de la sección)."""
    if tronco.d_estribos <= 0 or tronco.sep_estribos <= 0:
        return Verificacion(
            nombre="C.5 Separación de estribos (tronco)",
            demanda=1.0,
            capacidad=0.0,
            unidad="m",
            referencia=ref("estribos_tronco"),
            detalle="No se cargó diámetro/separación de estribos del tronco",
            pasos=["No se cargó diámetro o separación de estribos del tronco: "
                   "un tronco armado con barras longitudinales requiere "
                   "estribos (art. 25.7.2) → NO VERIFICA."],
        )
    menor_lado = min(columna.bx, columna.by)
    db_gob = tronco.diametro_min_long
    lim = min(16.0 * db_gob, 48.0 * tronco.d_estribos, menor_lado)
    pasos = [
        "Separación máxima admitida (art. 25.7.2.1): s ≤ min(16·db_long; "
        f"48·db_estribo; menor lado) = min(16·{db_gob*1000:.0f}"
        + (" [menor diámetro entre los grupos de armadura longitudinal, del "
           "lado de la seguridad]" if len(set(tronco.diametros_presentes)) > 1 else "")
        + f"; 48·{tronco.d_estribos*1000:.0f}; {menor_lado*1000:.0f}) = {lim*1000:.0f} mm.",
        f"Verificación: s = {tronco.sep_estribos*1000:.0f} mm "
        f"{'≤' if tronco.sep_estribos <= lim else '>'} {lim*1000:.0f} mm → "
        f"{'VERIFICA' if tronco.sep_estribos <= lim else 'NO VERIFICA (reducir la separación)'}.",
    ]
    return Verificacion(
        nombre="C.5 Separación de estribos (tronco)",
        demanda=tronco.sep_estribos,
        capacidad=lim,
        unidad="m",
        referencia=ref("estribos_tronco"),
        detalle=f"s={tronco.sep_estribos*1000:.0f} mm ≤ {lim*1000:.0f} mm",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.6 — Empalme por yuxtaposición espera → armadura longitudinal del tronco
# ---------------------------------------------------------------------------
def verif_empalme_compresion_tronco(
    tronco: Tronco, db_espera: float, hormigon: Hormigon, acero: Acero,
) -> Verificacion:
    """C.6 — Empalme por yuxtaposición en COMPRESIÓN (art. 25.5.5.1) entre la
    armadura de espera (dowels, diámetro db_espera) y la armadura
    longitudinal del tronco: la longitud de solape debe caber dentro de la
    altura del tronco. Se toma ldc de la barra de MAYOR diámetro entre
    ambas, del lado de la seguridad."""
    db_tronco = tronco.diametro_max_long
    db_mayor = max(db_espera, db_tronco)
    ldc, pasos_ldc = ldc_compresion_con_pasos(db_mayor, hormigon, acero, confinada=False)
    disponible = tronco.altura
    pasos = [
        f"Empalme por yuxtaposición en compresión entre la espera (Ø{db_espera*1000:.0f} mm) "
        f"y la armadura longitudinal del tronco (Ø{db_tronco*1000:.0f} mm"
        + (" [mayor diámetro entre los grupos de armadura del tronco]"
           if len(set(tronco.diametros_presentes)) > 1 else "") + "): "
        f"se adopta ldc de la barra de mayor diámetro, Ø{db_mayor*1000:.0f} mm "
        "(art. 25.5.5.1).",
    ] + pasos_ldc + [
        f"Longitud disponible: la altura del tronco = {disponible*1000:.0f} mm.",
        f"Verificación: ldc = {ldc*1000:.0f} mm {'≤' if ldc <= disponible else '>'} "
        f"disponible = {disponible*1000:.0f} mm → "
        f"{'VERIFICA' if ldc <= disponible else 'NO VERIFICA (aumentar la altura del tronco o reducir el diámetro de barra)'}.",
    ]
    return Verificacion(
        nombre="C.6 Empalme espera-tronco en compresión (ldc ≤ altura tronco)",
        demanda=ldc,
        capacidad=disponible,
        unidad="m",
        referencia=ref("empalme_tronco"),
        detalle=f"ldc={ldc*1000:.0f} mm ≤ altura tronco={disponible*1000:.0f} mm",
        pasos=pasos,
    )


def verif_empalme_traccion_tronco(
    tronco: Tronco, db_espera: float, hormigon: Hormigon, acero: Acero,
) -> Verificacion:
    """C.6 — Empalme por yuxtaposición en TRACCIÓN, Clase B (art. 25.5.2.1:
    factor 1.3, ya que el 100% de las barras se empalma en la misma
    sección), cuando el arranque del tronco trabaja en tracción neta (B.9).
    Se toma ld de la barra de MAYOR diámetro entre espera y tronco."""
    db_tronco = tronco.diametro_max_long
    db_mayor = max(db_espera, db_tronco)
    ld, pasos_ld = ld_traccion_con_pasos(db_mayor, hormigon, acero, confinamiento_favorable=False)
    ld_clase_b = 1.3 * ld
    disponible = tronco.altura
    pasos = [
        f"Empalme por yuxtaposición en tracción entre la espera (Ø{db_espera*1000:.0f} mm) "
        f"y la armadura longitudinal del tronco (Ø{db_tronco*1000:.0f} mm"
        + (" [mayor diámetro entre los grupos de armadura del tronco]"
           if len(set(tronco.diametros_presentes)) > 1 else "") + "): "
        f"se adopta ld de la barra de mayor diámetro, Ø{db_mayor*1000:.0f} mm.",
    ] + pasos_ld + [
        "Empalme Clase B (art. 25.5.2.1: se empalma el 100% de las barras en "
        f"la misma sección): longitud = 1.3·ld = 1.3·{ld*1000:.0f} = {ld_clase_b*1000:.0f} mm.",
        f"Longitud disponible: la altura del tronco = {disponible*1000:.0f} mm.",
        f"Verificación: 1.3·ld = {ld_clase_b*1000:.0f} mm "
        f"{'≤' if ld_clase_b <= disponible else '>'} disponible = {disponible*1000:.0f} mm → "
        f"{'VERIFICA' if ld_clase_b <= disponible else 'NO VERIFICA (aumentar la altura del tronco, usar ganchos o reducir el diámetro de barra)'}.",
    ]
    return Verificacion(
        nombre="C.6 Empalme espera-tronco en tracción, Clase B (1.3·ld ≤ altura tronco)",
        demanda=ld_clase_b,
        capacidad=disponible,
        unidad="m",
        referencia=ref("empalme_tronco"),
        detalle=f"1.3·ld={ld_clase_b*1000:.0f} mm ≤ altura tronco={disponible*1000:.0f} mm",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.7 — Flexocompresión biaxial (diagrama de interacción, bloque rectangular)
# ---------------------------------------------------------------------------
def _interaccion_tronco(
    c: float, direccion: str, columna: Columna, tronco: Tronco,
    hormigon: Hormigon, acero: Acero,
) -> tuple[float, float, float]:
    """Punto (Pn, Mn, φ) [kN, kN·m, -] del diagrama de interacción NOMINAL de
    la sección del tronco, para profundidad de eje neutro c [m], en flexión
    según `direccion` ("x": eje neutro perpendicular a x, flexión que hace
    variar la tensión a lo largo de x, asociada al momento My; "y": análogo,
    asociada a Mx). Bloque rectangular de tensiones (art. 22.2.2.4);
    armadura longitudinal discretizada en su posición real alrededor del
    perímetro del núcleo (`_posiciones_barras_tronco`); se descuenta el
    hormigón desplazado por las barras comprimidas dentro del bloque a.
    """
    fc, fy, Es = hormigon.fc, acero.fy, acero.Es
    h = columna.bx if direccion == "x" else columna.by
    b = columna.by if direccion == "x" else columna.bx
    beta1 = _beta1(fc)
    pts = _posiciones_y_diametros_barras_tronco(tronco, columna)
    coords_areas = [
        (p[0] if direccion == "x" else p[1], area_barra(p[2])) for p in pts
    ]

    h_mm, b_mm, c_mm = h * 1000.0, b * 1000.0, c * 1000.0
    a_mm = min(beta1 * c_mm, h_mm)
    Cc = 0.85 * fc * b_mm * a_mm             # N

    Pn = Cc
    Mn = Cc * (h_mm / 2.0 - a_mm / 2.0)
    eps_t = math.inf
    for x, Ab in coords_areas:
        di_mm = h_mm / 2.0 - x * 1000.0       # profundidad desde la fibra extrema comprimida
        eps_i = 0.003 * (c_mm - di_mm) / c_mm if c_mm > 1e-9 else -math.inf
        fs_i = max(-fy, min(fy, Es * eps_i))
        Fi = fs_i * Ab                        # N (+compresión)
        if fs_i > 0 and di_mm <= a_mm:
            Fi -= 0.85 * fc * Ab              # hormigón desplazado por la barra
        Pn += Fi
        Mn += Fi * (h_mm / 2.0 - di_mm)
        eps_t = min(eps_t, eps_i)
    Pn /= 1000.0                              # kN
    Mn /= 1e6                                 # kN·m

    eps_y = fy / Es
    if eps_t >= EPS_CONTROL_TRACCION:
        phi = PHI_FLEXION_TRACCION
    elif eps_t <= eps_y:
        phi = PHI_COMPRESION_TRONCO
    else:
        phi = PHI_COMPRESION_TRONCO + (eps_t - eps_y) / (EPS_CONTROL_TRACCION - eps_y) * (
            PHI_FLEXION_TRACCION - PHI_COMPRESION_TRONCO
        )
    return Pn, Mn, phi


def _po_tronco(columna: Columna, tronco: Tronco, hormigon: Hormigon, acero: Acero) -> float:
    """Resistencia axial nominal a compresión pura Po [kN]."""
    Ag = columna.area * 1e6
    Ast = area_acero_tronco(tronco)
    return (0.85 * hormigon.fc * (Ag - Ast) + acero.fy * Ast) / 1000.0


def _pnt_tronco(tronco: Tronco, acero: Acero) -> float:
    """Resistencia nominal a tracción pura (magnitud) Pnt [kN]."""
    return area_acero_tronco(tronco) * acero.fy / 1000.0


def _capacidad_en_excentricidad(
    e: float, direccion: str, columna: Columna, tronco: Tronco,
    hormigon: Hormigon, acero: Acero,
) -> tuple[float, float, float]:
    """Punto (Pn, Mn, φ) del diagrama de interacción sobre el rayo de
    excentricidad e = M/N (e ≥ 0), por bisección sobre c. Limita Pn a
    0.80·Po (art. 22.4.2.1, columnas con estribos: máxima resistencia axial
    admitida, independiente de la excentricidad)."""
    h = columna.bx if direccion == "x" else columna.by
    c_lo, c_hi = 1e-4 * h, 20.0 * h

    def g(c: float) -> float:
        Pn, Mn, _phi = _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)
        return Mn - e * Pn

    g_lo, g_hi = g(c_lo), g(c_hi)
    if g_lo * g_hi > 0:
        c = c_lo if abs(g_lo) < abs(g_hi) else c_hi
    else:
        for _ in range(60):
            c_mid = 0.5 * (c_lo + c_hi)
            g_mid = g(c_mid)
            if g_lo * g_mid <= 0:
                c_hi, g_hi = c_mid, g_mid
            else:
                c_lo, g_lo = c_mid, g_mid
        c = 0.5 * (c_lo + c_hi)

    Pn, Mn, phi = _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)
    Pn_max = 0.80 * _po_tronco(columna, tronco, hormigon, acero)
    if Pn > Pn_max:
        Pn, Mn, phi = Pn_max, e * Pn_max, PHI_COMPRESION_TRONCO
    return Pn, Mn, phi


def _mn0_tronco(
    direccion: str, columna: Columna, tronco: Tronco, hormigon: Hormigon, acero: Acero,
) -> tuple[float, float]:
    """(Mn0, φ) de flexión pura (Pn=0), por bisección sobre c."""
    h = columna.bx if direccion == "x" else columna.by
    c_lo, c_hi = 1e-4 * h, 20.0 * h

    def Pn_de(c: float) -> float:
        return _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)[0]

    p_lo, p_hi = Pn_de(c_lo), Pn_de(c_hi)
    for _ in range(60):
        c_mid = 0.5 * (c_lo + c_hi)
        p_mid = Pn_de(c_mid)
        if p_lo * p_mid <= 0:
            c_hi, p_hi = c_mid, p_mid
        else:
            c_lo, p_lo = c_mid, p_mid
    c = 0.5 * (c_lo + c_hi)
    _, Mn, phi = _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)
    return Mn, phi


def verif_flexocompresion_tronco(
    combo: Combinacion, columna: Columna, tronco: Tronco, hormigon: Hormigon, acero: Acero,
) -> Verificacion:
    """C.7 — Resistencia combinada axial-flexión biaxial del tronco armado,
    mediante diagramas de interacción uniaxiales (bloque rectangular,
    art. 22.4.2/22.2.2.4) combinados con la carga recíproca de Bresler
    (1960) para la interacción biaxial, válida para Pu ≥ 0.10·Po; con axial
    menor (o neto de tracción), se usa la interacción LINEAL de momentos
    (Mux/Mnx0 + Muy/Mny0 + |Nu|/Pnt ≤ 1, más conservadora).
    """
    N, Mx_pie, My_pie = _demanda_tronco(combo, tronco)
    Mx_b, My_b = abs(Mx_pie), abs(My_pie)
    Po = _po_tronco(columna, tronco, hormigon, acero)

    pasos = [
        f"Solicitación trasladada a la sección crítica del tronco (su apoyo "
        f"sobre la base), sumando el momento introducido por el corte a lo "
        f"largo de la altura del tronco: N = {N:.1f} kN; "
        f"Mx_pie = Mx + Vy·h_tronco = {combo.Mx:.1f} + {combo.Vy:.1f}·{tronco.altura:g} "
        f"= {Mx_pie:.1f} kN·m; My_pie = My + Vx·h_tronco = {combo.My:.1f} + "
        f"{combo.Vx:.1f}·{tronco.altura:g} = {My_pie:.1f} kN·m (no se suma el "
        "peso propio del tronco a N, del lado de la seguridad).",
        f"Resistencia axial pura: Po = 0.85·f'c·(Ag−Ast) + fy·Ast = {Po:.0f} kN.",
    ]

    if N > 0.10 * Po:
        e_x = My_b / N
        e_y = Mx_b / N
        Pnx, Mnx, phix = _capacidad_en_excentricidad(e_x, "x", columna, tronco, hormigon, acero)
        Pny, Mny, phiy = _capacidad_en_excentricidad(e_y, "y", columna, tronco, hormigon, acero)
        pasos += [
            f"Nu = {N:.1f} kN ≥ 0.10·Po = {0.10*Po:.0f} kN → se combina por "
            "carga recíproca de Bresler.",
            f"Dirección x (excentricidad ex = My_pie/N = {e_x*1000:.0f} mm): "
            f"Pnx = {Pnx:.0f} kN, Mnx = {Mnx:.1f} kN·m, φx = {phix:.2f}.",
            f"Dirección y (excentricidad ey = Mx_pie/N = {e_y*1000:.0f} mm): "
            f"Pny = {Pny:.0f} kN, Mny = {Mny:.1f} kN·m, φy = {phiy:.2f}.",
        ]
        if Pnx > 0 and Pny > 0:
            Pn_biax = 1.0 / (1.0 / Pnx + 1.0 / Pny - 1.0 / Po)
        else:
            Pn_biax = 0.0
        Pn_max = 0.80 * Po
        Pn_biax = min(Pn_biax, Pn_max)
        phi = min(phix, phiy)
        capacidad = phi * Pn_biax
        demanda = N
        pasos.append(
            f"1/Pn = 1/Pnx + 1/Pny − 1/Po = 1/{Pnx:.0f} + 1/{Pny:.0f} − 1/{Po:.0f} "
            f"→ Pn = {Pn_biax:.0f} kN (limitado a 0.80·Po = {Pn_max:.0f} kN); "
            f"φ = min(φx; φy) = {phi:.2f} → φPn = {capacidad:.0f} kN."
        )
        pasos.append(
            f"Verificación: Nu = {demanda:.1f} kN {'≤' if demanda <= capacidad else '>'} "
            f"φPn = {capacidad:.0f} kN → {'VERIFICA' if demanda <= capacidad else 'NO VERIFICA'}."
        )
        unidad = "kN"
    else:
        Mnx0, _ = _mn0_tronco("y", columna, tronco, hormigon, acero)   # Mx_pie <-> dirección "y"
        Mny0, _ = _mn0_tronco("x", columna, tronco, hormigon, acero)   # My_pie <-> dirección "x"
        Pnt = _pnt_tronco(tronco, acero)
        phi = PHI_FLEXION_TRACCION
        aprov_N = abs(N) / (phi * Pnt) if N < 0 else 0.0
        aprov_Mx = Mx_b / (phi * Mnx0) if Mnx0 > 0 else math.inf
        aprov_My = My_b / (phi * Mny0) if Mny0 > 0 else math.inf
        razon = aprov_N + aprov_Mx + aprov_My
        pasos += [
            f"Nu = {N:.1f} kN < 0.10·Po (o tracción neta): se usa la interacción "
            "LINEAL de momentos (más conservadora que Bresler para bajo axial).",
            f"Flexión pura: Mnx0 = {Mnx0:.1f} kN·m, Mny0 = {Mny0:.1f} kN·m; "
            f"tracción pura: Pnt = Ast·fy = {Pnt:.0f} kN; φ = {phi:g} "
            "(tracción-controlada en todo este rango).",
            f"Razón de interacción: |Nu|/(φ·Pnt) + Mx_pie/(φ·Mnx0) + "
            f"My_pie/(φ·Mny0) = {aprov_N:.3f} + {aprov_Mx:.3f} + {aprov_My:.3f} "
            f"= {razon:.3f}.",
            f"Verificación: razón = {razon:.3f} {'≤' if razon <= 1.0 else '>'} 1.0 → "
            f"{'VERIFICA' if razon <= 1.0 else 'NO VERIFICA'}.",
        ]
        demanda, capacidad = razon, 1.0
        unidad = "(razón)"

    return Verificacion(
        nombre="C.7 Flexocompresión biaxial (tronco)",
        demanda=demanda,
        capacidad=capacidad,
        unidad=unidad,
        referencia=ref("flexocompresion_tronco"),
        detalle=f"demanda={demanda:.2f} {unidad} ≤ capacidad={capacidad:.2f} {unidad}",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# C.8 — Esbeltez
# ---------------------------------------------------------------------------
def verif_esbeltez_tronco(columna: Columna, tronco: Tronco) -> Verificacion:
    """C.8 — El tronco debe ser "columna corta" (no requiere amplificación de
    momentos por efectos de segundo orden, art. 6.2.5): k·Lu/r ≤ 22, con
    r = 0.3·h (art. 6.2.5.1) y Lu = altura del tronco. Se adopta el límite
    más exigente (curvatura simple/no arriostrada) del lado de la
    seguridad, ya que el modelo no distingue M1/M2 en los extremos del
    tronco. Chequeo informativo: si resulta esbelto, se señala que
    corresponde amplificar momentos (fuera de alcance), en vez de calcularlo.
    """
    valores = []
    for direccion, h in (("x", columna.bx), ("y", columna.by)):
        r = 0.3 * h
        kLu_r = tronco.k_pandeo * tronco.altura / r
        valores.append((direccion, kLu_r, r))
    direccion_g, kLu_r_max, _r_g = max(valores, key=lambda t: t[1])
    corta = kLu_r_max <= ESBELTEZ_LIMITE_TRONCO
    pasos = [
        f"Radio de giro (art. 6.2.5.1): r = 0.3·h → r_x = 0.3·{columna.bx:g} = "
        f"{0.3*columna.bx:.3f} m, r_y = 0.3·{columna.by:g} = {0.3*columna.by:.3f} m.",
        f"Esbeltez k·Lu/r con k = {tronco.k_pandeo:g} (factor de longitud "
        f"efectiva adoptado) y Lu = altura del tronco = {tronco.altura:g} m: "
        f"dirección x = {tronco.k_pandeo*tronco.altura/(0.3*columna.bx):.1f}, "
        f"dirección y = {tronco.k_pandeo*tronco.altura/(0.3*columna.by):.1f} → "
        f"gobierna dirección {direccion_g} = {kLu_r_max:.1f}.",
        f"Verificación: k·Lu/r = {kLu_r_max:.1f} {'≤' if corta else '>'} "
        f"{ESBELTEZ_LIMITE_TRONCO:g} (art. 6.2.5) → "
        + ("columna corta, VERIFICA (no requiere amplificar momentos)." if corta
           else "columna ESBELTA: NO VERIFICA como columna corta — corresponde "
                "amplificar los momentos por efectos de segundo orden "
                "(fuera del alcance de este cálculo; reducir la altura libre "
                "o arriostrar el tronco)."),
    ]
    return Verificacion(
        nombre="C.8 Esbeltez del tronco (columna corta)",
        demanda=kLu_r_max,
        capacidad=ESBELTEZ_LIMITE_TRONCO,
        unidad="(k·Lu/r)",
        referencia=ref("esbeltez_tronco"),
        detalle=f"k·Lu/r={kLu_r_max:.1f} ≤ {ESBELTEZ_LIMITE_TRONCO:g} (dir. {direccion_g})",
        pasos=pasos,
    )
