"""
Bloque B — Verificaciones estructurales H°A° (cargas MAYORADAS), CIRSOC 201-2025.

Implementado en este módulo:
  B.0  Estabilidad al vuelco mayorada     verif_estabilidad_vuelco
  B.1  Altura útil / recubrimiento        altura_util, verif_altura_util_min, verif_recubrimiento_minimo
  B.2  Corte en una dirección             corte_una_direccion_Vu, verif_corte_una_direccion
  B.3  Punzonado biaxial                  secciones_criticas_punzonado, verif_punzonado_biaxial
  B.4  Flexión (armadura inferior)        momentos_mayorados, dimensionar_flexion
  B.5  Armadura mínima / control tracc.   armadura_minima (dentro de dimensionar_flexion)
  B.6  Anclaje en tracción                ld_traccion_con_pasos, ldh_traccion_con_pasos, verif_anclaje
  B.7  Transferencia columna-base         verifs_transferencia: verif_aplastamiento, armadura_espera,
                                          verif_corte_friccion, verif_anclaje_compresion y, con Nu ≤ 0,
                                          verif_traccion_espera y verif_anclaje_traccion_espera
  B.8  Separación de armadura             separacion_barras, verif_separacion_minima/maxima
  B.9  Levantamiento y cara superior      verif_levantamiento, dimensionar_armadura_superior_levantamiento,
                                          cara_superior_sin_armar
  Distribución en franja central (bases rectangulares, art. 13.3.3.3): distribucion_franja_central

Bloque C — Tronco de columna (pedestal), sobre la MISMA sección de `Columna` (`verifs_tronco` reúne lo
que no depende de la combinación y `verif_resistencia_tronco`, lo que sí):
  C.1  Recubrimiento                      verif_recubrimiento_tronco
  C.2  Cuantía longitudinal / pedestal simple
                                          verif_cuantia_minima_tronco, verif_cuantia_maxima_tronco,
                                          verif_esbeltez_pedestal_simple, verif_compresion_pedestal_simple
  C.3  Cantidad mínima de barras          verif_n_barras_tronco
  C.4  Separación armadura longitudinal   verif_separacion_barras_tronco
  C.5  Estribos                           verif_estribos_tronco, verif_diametro_estribos_tronco
  C.6  Empalme espera-tronco              verif_empalme_compresion_tronco, verif_empalme_traccion_tronco
  C.7  Flexocompresión (biaxial)          verif_flexocompresion_tronco
  C.8  Esbeltez                           verif_esbeltez_tronco

Presión de contacto: el campo mayorado (`campo_presion_mayorada`, `contacto.py`) sale del equilibrio
de la columna MÁS el peso propio de la base y el relleno, con el factor de la carga permanente de la
combinación, y admite despegue parcial. Los esfuerzos de la base se calculan con la presión NETA
(contacto menos peso propio), que es la que la flexiona.

Levantamiento: con Nu ≤ 0 en el arranque de columna no hay aplastamiento y la espera trabaja a tracción
(B.7). Mientras el peso propio mantenga contacto con el suelo los chequeos B.2–B.4 se hacen igual, con el
campo de presión que quede; sin contacto solo queda el equilibrio global de B.9.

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
from ..core.resultado import Verificacion, cumple
from ..core.solicitaciones import Combinacion
from ..core.suelo import Suelo
from .contacto import CampoPresion, campo_neto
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


def momentos_en_fundacion(combo: Combinacion, base: Base, columna: Columna) -> tuple[float, float]:
    """(Mx, My) [kN·m] de una columna respecto del CENTRO de la base, en el plano
    de fundación: el corte baja el canto h y el axial aporta N·pos por el
    corrimiento del eje de la columna (0 si está centrada)."""
    return (combo.Mx + combo.Vy * base.h + combo.N * columna.pos_y,
            combo.My + combo.Vx * base.h + combo.N * columna.pos_x)


def peso_base_mayorado(
    combo: Combinacion, base: Base, columna: Columna, suelo: Suelo, hormigon: Hormigon,
) -> float:
    """Peso de la base y del relleno [kN] con el factor de la carga permanente de
    la combinación (`Combinacion.factor_D`)."""
    return combo.factor_D * (peso_propio_base(base, hormigon) + peso_relleno(base, columna, suelo))


def campo_presion_mayorada(
    combo: Combinacion, base: Base, columna: Columna, suelo: Suelo, hormigon: Hormigon,
) -> CampoPresion | None:
    """Reacción NETA del suelo bajo cargas mayoradas (ver `contacto.campo_neto`), o
    None si no hay contacto de equilibrio: la base se levanta (N + γD·W ≤ 0) o la
    resultante cae fuera de la planta (vuelco, B.0)."""
    Mx, My = momentos_en_fundacion(combo, base, columna)
    return campo_neto(combo.N, Mx, My, base.L, base.B,
                      peso_base_mayorado(combo, base, columna, suelo, hormigon))


def paso_campo(N: float, campo: CampoPresion, base: Base) -> str:
    """Renglón de la memoria con el campo de presiones usado en B.2, B.3 y B.4."""
    W = campo.w * base.area
    contacto = campo.area_contacto / base.area
    return (
        "Presión neta del suelo q_u: se resuelve el contacto con la carga total "
        f"N + γD·W = {N:.1f} + {W:.1f} = {N + W:.1f} kN (W: base y relleno, con el factor de la carga "
        f"permanente) y se descuenta γD·W/A = {campo.w:.1f} kPa, que no flexiona la base (C 13.2.6.3). "
        f"Zona en contacto: {contacto * 100:.0f} % de la planta; presión neta máxima: "
        f"{campo.sigma_max - campo.w:.1f} kPa."
    )


def verif_estabilidad_vuelco(
    N: float, Mx: float, My: float, W: float, factor_D: float, base: Base,
) -> Verificacion:
    """B.0 — Estabilidad al vuelco bajo cargas mayoradas: la resultante de TODAS
    las cargas verticales (columna, base y relleno) debe caer dentro de la planta
    de la base; si no, la base gira como cuerpo rígido.

    El peso propio es una fuerza estabilizante y se incluye con el factor de la
    carga permanente de la combinación (0,9 en las de viento y sismo con carga
    favorable), igual que en el campo de presiones de B.2/B.3/B.4.

    N, Mx, My: cargas de columna referidas al centro de la base en el plano de
    fundación (`momentos_en_fundacion`). W: peso de la base y del relleno, ya con
    `factor_D` (`peso_base_mayorado`).

    demanda = posición relativa de la resultante, máx(2·|e_x|/L; 2·|e_y|/B);
    capacidad = 1 (borde de la base).

    El margen de seguridad (FS ≥ FS_vuelco) se exige con las combinaciones de
    SERVICIO en A.3 (`geotecnia.verif_vuelco`). Este chequeo mayorado es la
    condición de existencia de la presión de contacto.
    """
    N_total = N + W
    if N_total <= 0.0:
        raise ValueError("N + W ≤ 0: la base se levanta (ver `verif_levantamiento`).")
    e_x, e_y = My / N_total, Mx / N_total
    idx_x, idx_y = 2.0 * abs(e_x) / base.L, 2.0 * abs(e_y) / base.B
    idx = max(idx_x, idx_y)
    verifica = idx <= 1.0
    pasos = [
        "Momentos de las cargas de columna respecto del centro de la base, en el plano de "
        f"fundación (§4): M_y = {My:.1f} kN·m, M_x = {Mx:.1f} kN·m.",
        "El peso de la base y del relleno es ESTABILIZANTE y suma a la resultante vertical, con el "
        f"factor de la carga permanente de la combinación: γD·W = {factor_D:g}·"
        f"{W / factor_D:.1f} = {W:.1f} kN → N + γD·W = {N:.1f} + {W:.1f} = {N_total:.1f} kN.",
        f"Excentricidad de la resultante total: e_x = {e_x:.3f} m (L/2 = {base.L / 2.0:.3f} m), "
        f"e_y = {e_y:.3f} m (B/2 = {base.B / 2.0:.3f} m).",
        "Índice de posición de la resultante: max(2·|e_x|/L; 2·|e_y|/B) = "
        f"max({idx_x:.3f}; {idx_y:.3f}) = {idx:.3f} {'≤' if verifica else '>'} 1 → "
        + ("la resultante cae dentro de la base: no hay vuelco (VERIFICA)."
           if verifica else
           "la resultante cae FUERA de la base: vuelca bajo esta combinación aun contando el peso "
           "propio (NO VERIFICA). No hay presión de contacto de equilibrio, así que el corte (B.2), "
           "el punzonado (B.3) y la flexión (B.4) no se pueden evaluar para esta combinación. "
           "Ampliar la planta en la dirección de la excentricidad, centrar la columna o aumentar el "
           "peso estabilizante (canto o relleno)."),
    ]
    return Verificacion(
        nombre="B.0 Estabilidad al vuelco (cargas mayoradas)",
        demanda=idx,
        capacidad=1.0,
        unidad="",
        referencia=ref("vuelco"),
        detalle=(
            f"e_x={e_x:.3f} m (L/2={base.L / 2.0:.3f}), e_y={e_y:.3f} m (B/2={base.B / 2.0:.3f}) con "
            f"e=M/(N+γD·W), γD·W={W:.1f} kN; max(2|e_x|/L; 2|e_y|/B)={idx:.3f} "
            f"{'≤' if verifica else '>'} 1"
        ),
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.4 — Momento mayorado en la cara de columna
# ---------------------------------------------------------------------------
def momentos_en_caras(
    campo: CampoPresion, base: Base, columna: Columna, direccion: str,
    franja: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """(M−, M+) [kN·m] del voladizo hacia el lado negativo y hacia el positivo, cada uno
    en su cara de columna (sección crítica del art. 13.2.7.1). Positivo = tracciona la
    cara inferior; negativo = la superior (parte de la base separada del suelo cuelga).

    direccion="x": flexión que toman las barras paralelas a x (voladizo en x);
    "y": análogo.
    franja: límites del ancho considerado en la dirección perpendicular; por defecto
        toda la base (la combinada pasa la franja tributaria de cada columna)."""
    L2, B2 = base.L / 2.0, base.B / 2.0
    if direccion == "x":
        lo, hi = franja or (-B2, B2)
        F, X, _ = campo.integrar(columna.cara_x_pos, L2, lo, hi)
        m_pos = X - F * columna.cara_x_pos
        F, X, _ = campo.integrar(-L2, columna.cara_x_neg, lo, hi)
        m_neg = F * columna.cara_x_neg - X
    elif direccion == "y":
        lo, hi = franja or (-L2, L2)
        F, _, Y = campo.integrar(lo, hi, columna.cara_y_pos, B2)
        m_pos = Y - F * columna.cara_y_pos
        F, _, Y = campo.integrar(lo, hi, -B2, columna.cara_y_neg)
        m_neg = F * columna.cara_y_neg - Y
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")
    return m_neg, m_pos


def momentos_mayorados(
    campo: CampoPresion, base: Base, columna: Columna, direccion: str,
    franja: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """(Mu_inf, Mu_sup) [kN·m]: el mayor momento que tracciona la cara inferior y el
    mayor que tracciona la superior entre los dos voladizos (`momentos_en_caras`)."""
    caras = momentos_en_caras(campo, base, columna, direccion, franja)
    return max(*caras, 0.0), max(-min(caras), 0.0)


@dataclass
class ResultadoFlexion:
    As_requerida: float     # mm² (por flexión)
    As_minima: float        # mm² (retracción/temperatura)
    As_adoptada: float      # mm² = max(req, min)
    rho: float
    controlada_por_traccion: bool
    verificacion: Verificacion


def armadura_minima(b: float, base: Base) -> float:
    """As mínima [mm²] de retracción y temperatura en un ancho b [m] (art. 8.6.1.1):
    0.0018·Ag."""
    return 0.0018 * (b * 1000.0) * (base.h * 1000.0)


def dimensionar_flexion(
    Mu: float, b: float, d: float, base: Base, horm: Hormigon, acero: Acero,
) -> ResultadoFlexion:
    """B.4/B.5 — Arma a flexión una franja de ancho b [m], altura útil d [m].

    Mu [kN·m]. Devuelve As requerida, mínima (art. 8.6.1.1: 0.0018·Ag) y adoptada,
    la cuantía, si la sección es controlada por tracción (εt ≥ εty+0.003 → φ=0.90) y
    la Verificación φMn ≥ Mu.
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
    seccion_insuficiente = Mu > phiMn_max
    if seccion_insuficiente:
        # La sección no alcanza a resistir Mu simplemente armada y controlada por
        # tracción, que es lo que se exige a las losas y bases (art. 8.3.3.1). Se
        # arma al máximo y la Verificación (Mu > φMn_max) informa NO VERIFICA.
        rho = As_tc / (b_mm * d_mm)
        As_req = As_tc
    else:
        rho = (0.85 * fc / fy) * (1.0 - math.sqrt(1.0 - 2.0 * Rn / (0.85 * fc)))
        As_req = rho * b_mm * d_mm

    As_min = armadura_minima(b, base)

    As_adopt = max(As_req, As_min)

    # Verificación de resistencia con As adoptada y chequeo de tracción-control.
    a_mm = As_adopt * fy / (0.85 * fc * b_mm)
    Mn_Nmm = As_adopt * fy * (d_mm - a_mm / 2.0)
    phiMn = phi * Mn_Nmm / 1e6  # kN·m

    c_mm = a_mm / beta1
    eps_t = 0.003 * (d_mm - c_mm) / c_mm if c_mm > 0 else float("inf")
    # Controlada por tracción (φ=0.90): εt ≥ εty + 0.003 (Tabla 21.2.2).
    controlada = eps_t >= eps_limite - 1e-9

    pasos = [
        "Momento mayorado en la sección crítica (cara de columna, art. 13.2.7.1): "
        f"Mu = {Mu:.1f} kN·m — integral de la presión neta del suelo q_u(x,y) por su "
        "brazo respecto de la cara, en el voladizo más desfavorable.",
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
        f"As_min = 0.0018·Ag = 0.0018·{b_mm:.0f}·{base.h*1000:.0f} = {As_min:.0f} mm².",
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
        f"Verificación: Mu = {Mu:.1f} kN·m {'≤' if cumple(Mu, phiMn) else '>'} "
        f"φMn = {phiMn:.1f} kN·m → {'VERIFICA' if cumple(Mu, phiMn) else 'NO VERIFICA'}.",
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
    campo: CampoPresion, base: Base, columna: Columna, d: float, direccion: str,
    franja: tuple[float, float] | None = None,
) -> float:
    """Vu [kN] en la sección crítica a 'd' de la cara (art. 13.2.7.2): resultante
    de la presión neta más allá de esa sección, en el voladizo más desfavorable.

    direccion="x": plano perpendicular a x. franja: ver `momentos_mayorados`."""
    L2, B2 = base.L / 2.0, base.B / 2.0
    if direccion == "x":
        lo, hi = franja or (-B2, B2)
        v_pos = campo.integrar(columna.cara_x_pos + d, L2, lo, hi)[0]
        v_neg = campo.integrar(-L2, columna.cara_x_neg - d, lo, hi)[0]
    elif direccion == "y":
        lo, hi = franja or (-L2, L2)
        v_pos = campo.integrar(lo, hi, columna.cara_y_pos + d, B2)[0]
        v_neg = campo.integrar(lo, hi, -B2, columna.cara_y_neg - d)[0]
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")
    return max(abs(v_pos), abs(v_neg))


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
        "presión neta del suelo q_u(x,y) en la zona de base que queda más allá de "
        "esa sección (voladizo más desfavorable).",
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
    horm: Hormigon, beta_col: float, d: float, bo: float, alfa_s: float,
) -> float:
    """vc de punzonado [MPa] (Tabla 22.6.5.2), menor de las tres expresiones.

    beta_col = lado largo / lado corto de la columna.
    El factor de efecto tamaño λs es 1.0 en bases (art. 13.2.6.2(b)).
    √f'c limitado a 8.3 MPa (art. 22.6.3.1).
    """
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    vc_a = 0.33 * raiz_fc
    vc_b = 0.17 * (1.0 + 2.0 / beta_col) * raiz_fc
    vc_c = 0.083 * (2.0 + alfa_s * d / bo) * raiz_fc
    return min(vc_a, vc_b, vc_c)


def _gamma_v(b1: float, b2: float) -> float:
    """Fracción del momento transferida por excentricidad de corte (art. 8.4.4.2):
    γv = 1 − 1/(1 + (2/3)·√(b1/b2)); b1 = lado del perímetro crítico en la
    dirección del momento, b2 = el perpendicular."""
    return 1.0 - 1.0 / (1.0 + (2.0 / 3.0) * math.sqrt(b1 / b2))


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


def secciones_criticas_punzonado(base: Base, columna: Columna, d: float) -> list[SeccionCriticaPunzonado]:
    """Perímetros críticos posibles, a d/2 de la cara de la columna (art. 22.6.4.1).

    El primero es el cerrado; un lado que cae fuera de la base (columna a menos de
    d/2 del borde) no existe, y los contiguos se acortan hasta el borde. Si además la
    cara de la columna está a menos de d de un borde, la rotura puede ser abierta
    hacia él (C 22.6.4.1): el lado se elimina y los contiguos se prolongan hasta el
    borde. Se agrega cuando así bo es menor. Gobierna la de mayor vu/φ·vc y no la de
    menor bo a secas: un perímetro abierto encierra más reacción del suelo."""
    L2, B2 = base.L / 2.0, base.B / 2.0
    distancia = {"xa": columna.cara_x_neg + L2, "xb": L2 - columna.cara_x_pos,
                 "ya": columna.cara_y_neg + B2, "yb": B2 - columna.cara_y_pos}
    fuera = {k for k, v in distancia.items() if v < d / 2.0 - 1e-9}

    def armar(sin_lado: set[str]) -> SeccionCriticaPunzonado:
        xa = -L2 if "xa" in sin_lado else columna.cara_x_neg - d / 2.0
        xb = L2 if "xb" in sin_lado else columna.cara_x_pos + d / 2.0
        ya = -B2 if "ya" in sin_lado else columna.cara_y_neg - d / 2.0
        yb = B2 if "yb" in sin_lado else columna.cara_y_pos + d / 2.0
        todos = {"xa": ("v", xa, ya, yb), "xb": ("v", xb, ya, yb),
                 "ya": ("h", ya, xa, xb), "yb": ("h", yb, xa, xb)}
        return SeccionCriticaPunzonado(xa, xb, ya, yb, tuple(t for k, t in todos.items() if k not in sin_lado))

    cerrada = armar(fuera)
    secciones = [cerrada]
    # En cada eje se abre a lo sumo un lado, y ninguno si ya falta uno.
    opciones = [[()] if fuera & set(eje) else [()] + [(k,) for k in eje if distancia[k] < d]
                for eje in (("xa", "xb"), ("ya", "yb"))]
    for ox in opciones[0]:
        for oy in opciones[1]:
            if ox or oy:
                abierta = armar(fuera | set(ox + oy))
                if abierta.bo < cerrada.bo:
                    secciones.append(abierta)
    return secciones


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


ORDEN_TIPO_COLUMNA = {"interior": 0, "borde": 1, "esquina": 2}


def verif_punzonado_biaxial(
    combo: Combinacion, base: Base, columna: Columna,
    d_x: float, d_y: float, horm: Hormigon, campo: CampoPresion,
    tipo_columna: str = "interior",
) -> Verificacion:
    """B.3 — Punzonado con transferencia de momento en dos direcciones.

    Sección crítica a d/2 de la cara, con d = promedio de d_x y d_y (art. 22.6.2.1):
    de las posibles (`secciones_criticas_punzonado`) gobierna la de mayor vu/φ·vc. La
    ubicación de la columna se deduce de la cantidad de lados; `tipo_columna` es un
    mínimo declarado: para αs (art. 22.6.5.3) se usa la más desfavorable de las dos.

    Tensión combinada (art. 8.4.4.2), con los momentos por el centroide de la
    sección crítica:
        v(P) = Vu/Ac + [γv,My·Msc,y + Vu·g_x]·(x_P − x_c)/Jc_x
                     + [γv,Mx·Msc,x + Vu·g_y]·(y_P − y_c)/Jc_y
    evaluada en los vértices del perímetro; g = corrimiento entre el centroide de la
    columna y el de la sección crítica (0 en columnas interiores). Con
    Vu = Nu − (reacción neta del suelo dentro de la sección crítica); si la columna
    tira hacia arriba, Vu es negativo y el mecanismo es el mismo hacia arriba: se
    toma el mayor |v|.

    combo: solicitación de ESTA columna en la cara superior de la base.
    campo: presión neta del suelo (en una base combinada, la de todas las columnas).
    """
    d = 0.5 * (d_x + d_y)
    h = base.h
    beta_col = max(columna.bx, columna.by) / min(columna.bx, columna.by)
    Msc_y = combo.My + combo.Vx * h        # con signo: + = carga hacia +x
    Msc_x = combo.Mx + combo.Vy * h        # con signo: + = carga hacia +y

    secciones = secciones_criticas_punzonado(base, columna, d)
    evaluadas = []
    for sec in secciones:
        props = propiedades_seccion_critica(sec, d)
        reaccion_interna = campo.integrar(sec.xa, sec.xb, sec.ya, sec.yb)[0]
        Vu = combo.N - reaccion_interna       # kN
        b1x, b1y = sec.xb - sec.xa, sec.yb - sec.ya
        gv_My, gv_Mx = _gamma_v(b1x, b1y), _gamma_v(b1y, b1x)
        My_cort = gv_My * Msc_y + Vu * (columna.pos_x - props.xc)     # momento resistido por corte, eje y
        Mx_cort = gv_Mx * Msc_x + Vu * (columna.pos_y - props.yc)
        v_con_signo, x_crit, y_crit = max(
            ((Vu / props.Ac + My_cort * (xp - props.xc) / props.Jx + Mx_cort * (yp - props.yc) / props.Jy, xp, yp)
             for xp, yp in sec.vertices),
            key=lambda t: abs(t[0]))
        tipo_efectivo = max(tipo_columna, sec.tipo or "esquina", key=ORDEN_TIPO_COLUMNA.__getitem__)
        alfa_s = _ALFA_S[tipo_efectivo]
        vc = vc_punzonado(horm, beta_col, d, sec.bo, alfa_s)
        evaluadas.append((abs(v_con_signo) / vc, sec, props, reaccion_interna, Vu, gv_My, gv_Mx, My_cort, Mx_cort,
                          abs(v_con_signo), x_crit, y_crit, tipo_efectivo, alfa_s, vc))
    (_, sec, props, reaccion_interna, Vu, gv_My, gv_Mx, My_cort, Mx_cort,
     vu_kPa, x_crit, y_crit, tipo_efectivo, alfa_s, vc) = max(evaluadas, key=lambda e: e[0])
    bo, Ac = sec.bo, props.Ac
    b1x, b1y = sec.xb - sec.xa, sec.yb - sec.ya
    g_x, g_y = columna.pos_x - props.xc, columna.pos_y - props.yc
    tipo_geom = sec.tipo or "esquina"
    vu = vu_kPa / 1000.0                  # MPa
    phi_vc = PHI_CORTE * vc

    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    vc_a = 0.33 * raiz_fc
    vc_b = 0.17 * (1.0 + 2.0 / beta_col) * raiz_fc
    vc_c = 0.083 * (2.0 + alfa_s * d / bo) * raiz_fc
    nota_perimetro = ""
    if sec.n_lados < 4:
        nota_perimetro = (
            f" La columna está cerca del borde de la base: el perímetro crítico tiene "
            f"{sec.n_lados} lados ({tipo_geom}) y llega hasta el borde.")
    if len(secciones) > 1:
        nota_perimetro += (
            f" Se evaluaron {len(secciones)} perímetros (cerrado y abiertos hacia los bordes a menos de d, "
            "C 22.6.4.1); se informa el de mayor vu/φ·vc.")
    if tipo_efectivo != tipo_columna:
        nota_perimetro += (f" La ubicación declarada era «{tipo_columna}»; se usa «{tipo_efectivo}», "
                           "más desfavorable.")
    pasos = [
        f"Sección crítica de punzonado a d/2 de cada cara de columna (art. 22.6.4.1), con "
        f"d = (d_x + d_y)/2 = ({d_x*1000:.0f} + {d_y*1000:.0f})/2 = {d*1000:.0f} mm (art. 22.6.2.1): "
        f"b1 = {b1x:.3f} m (x), b2 = {b1y:.3f} m (y)." + nota_perimetro,
        f"Perímetro crítico: bo = {bo:.3f} m ({sec.n_lados} lados); área de corte Ac = bo·d = "
        f"{bo:.3f}·{d:.3f} = {Ac:.4f} m²."
        + (f" Centroide de la sección crítica: x_c = {props.xc:+.3f} m, y_c = {props.yc:+.3f} m (columna "
           f"en ({columna.pos_x:+.3f}; {columna.pos_y:+.3f}) m → g_x = {g_x:+.3f} m, g_y = {g_y:+.3f} m)."
           if sec.n_lados < 4 else ""),
        f"Corte directo: Vu = Nu − reacción neta del suelo dentro del perímetro crítico = "
        f"{combo.N:.1f} − ({reaccion_interna:.1f}) = {Vu:.1f} kN.",
        "Momentos desbalanceados transferidos a la base, llevados al plano de fundación: "
        f"Msc,y = My + Vx·h = {combo.My:.1f} + {combo.Vx:.1f}·{h:g} = {Msc_y:.1f} kN·m; "
        f"Msc,x = Mx + Vy·h = {combo.Mx:.1f} + {combo.Vy:.1f}·{h:g} = {Msc_x:.1f} kN·m.",
        "Fracción transferida por excentricidad de corte (art. 8.4.4.2): "
        f"γv = 1 − 1/(1 + (2/3)·√(b1/b2)) → γv,My = {gv_My:.3f}, γv,Mx = {gv_Mx:.3f}. Momentos tomados por "
        f"corte{' (incluyen Vu·g)' if sec.n_lados < 4 else ''}: M'y = {My_cort:.1f} kN·m, "
        f"M'x = {Mx_cort:.1f} kN·m; Jc,x = {props.Jx:.5f} m⁴, Jc,y = {props.Jy:.5f} m⁴.",
        "Tensión máxima: vu = |Vu/Ac + M'y·(x − x_c)/Jc,x + M'x·(y − y_c)/Jc,y| en los vértices del "
        f"perímetro; gobierna ({x_crit:+.3f}; {y_crit:+.3f}) m: vu = {vu_kPa:.1f} kPa = {vu:.3f} MPa.",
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


def ld_traccion_con_pasos(
    db: float, horm: Hormigon, acero: Acero,
    confinamiento_favorable: bool = True, barra_superior: bool = False,
) -> tuple[float, list[str]]:
    """Longitud de anclaje en tracción ld [m] (art. 25.4.2) de una barra recta y el desarrollo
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
        + (" < 300 mm → se adopta el mínimo ld = 300 mm (art. 25.4.2.1(b))."
           if ld_mm < _LD_MIN * 1000.0 else " (≥ 300 mm, art. 25.4.2.1(b))."),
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
    db: float, horm: Hormigon, acero: Acero, recub_lateral: float, recub_prolongacion: float,
) -> tuple[float, list[str]]:
    """Longitud de anclaje en tracción con gancho normal a 90°, ldh [m]
    (art. 25.4.3.1), con el desarrollo paso a paso.

    ldh = [0,24·fy·ψe·ψs·ψcc·ψr/(λ·√f'c)]·db ≥ máx(8·db; 150 mm)

    Factores de la Tabla 25.4.3.2: ψs según el diámetro (1,0 / 1,15 / 1,3);
    ψcc = 0,7 con db ≤ 32 mm, recubrimiento lateral (normal al plano del gancho)
    ≥ 65 mm y sobre la prolongación recta ≥ 50 mm; ψr = 1,0 (sin estribos que
    rodeen el gancho); ψe = 1,0 (sin epoxi).
    """
    fy = acero.fy
    raiz_fc = min(horm.raiz_fc, _RAIZ_FC_MAX)
    db_mm = db * 1000.0
    psi_s = 1.0 if db_mm <= 25.0 else 1.15 if db_mm <= 32.0 else 1.3
    recubierto = db_mm <= 32.0 and recub_lateral >= 0.065 - 1e-9 and recub_prolongacion >= 0.050 - 1e-9
    psi_cc = 0.7 if recubierto else 1.0

    ldh_mm = 0.24 * fy * psi_s * psi_cc / (LAMBDA_PESO_NORMAL * raiz_fc) * db_mm
    minimo_mm = max(_LDH_MIN_DB * db_mm, _LDH_MIN_MM)
    ldh = max(ldh_mm, minimo_mm) / 1000.0
    pasos = [
        "Longitud de anclaje con gancho normal a 90° (art. 25.4.3.1): "
        "ldh = [0.24·fy·ψe·ψs·ψcc·ψr/(λ·√f'c)]·db, con (Tabla 25.4.3.2) "
        f"ψe = 1 (sin epoxi), ψs = {psi_s:g} (db = {db_mm:.0f} mm), "
        f"ψcc = {psi_cc:g} (recubrimiento lateral {recub_lateral*1000:.0f} mm "
        f"{'≥' if recub_lateral >= 0.065 - 1e-9 else '<'} 65 mm y sobre la prolongación "
        f"{recub_prolongacion*1000:.0f} mm {'≥' if recub_prolongacion >= 0.050 - 1e-9 else '<'} 50 mm), "
        f"ψr = 1 (sin estribos en el gancho), λ = {LAMBDA_PESO_NORMAL:g}, "
        f"√f'c = {raiz_fc:.3f} MPa (≤ 8.3, art. 25.4.1.4).",
        f"ldh = [0.24·{fy:g}·{psi_s:g}·{psi_cc:g}/({LAMBDA_PESO_NORMAL:g}·{raiz_fc:.3f})]·{db_mm:.0f} = "
        f"{ldh_mm:.0f} mm; mínimo max(8·db; 150 mm) = {minimo_mm:.0f} mm → ldh = {ldh*1000:.0f} mm.",
        f"Prolongación recta del gancho a 90° (art. 25.3.1): 12·db = {patilla_gancho_90(db)*1000:.0f} mm.",
    ]
    return ldh, pasos


def verif_anclaje(
    base: Base, columna: Columna, direccion: str, db: float, horm: Hormigon, acero: Acero,
    confinamiento_favorable: bool = True, *,
    Mu_caras: tuple[float, float] | None = None, ancho: float | None = None,
) -> Verificacion:
    """B.6 — La armadura inferior debe anclar entre la sección crítica (cara de
    columna) y el borde de la base (art. 13.2.8 + 25.4).

    Disponible = distancia de la cara al borde − recubrimiento, en el lado más corto.
    Primero se prueba la barra recta (ld); si no alcanza, el gancho a 90° (ldh), que
    la armadura inferior siempre lleva. demanda = la longitud que se usa.

    Mu_caras: momentos envolventes que traccionan la cara inferior en la cara − y en la
        cara + de la columna, sobre `ancho`. Con ellos se resuelve la columna de
        medianera: si en la cara del voladizo corto el hormigón simple ya resiste el
        momento, ahí la barra no trabaja (art. 13.2.8.2: se ancla la fuerza calculada en
        cada sección) y lo que hay que anclar es la tracción de la cara opuesta, que
        cuenta además con el ancho de la columna.
    """
    if direccion == "x":
        voladizos = (columna.cara_x_neg + base.L / 2.0, base.L / 2.0 - columna.cara_x_pos)
        lado, b = columna.bx, ancho or base.B
    elif direccion == "y":
        voladizos = (columna.cara_y_neg + base.B / 2.0, base.B / 2.0 - columna.cara_y_pos)
        lado, b = columna.by, ancho or base.L
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")
    libres = [v - base.recubrimiento for v in voladizos]

    ld, pasos = ld_traccion_con_pasos(db, horm, acero, confinamiento_favorable)
    ldh, pasos_ldh = ldh_traccion_con_pasos(db, horm, acero, base.recubrimiento, base.recubrimiento)
    pasos.append(
        "Longitud disponible desde la sección crítica (cara de columna) hasta el borde de la base, "
        f"menos el recubrimiento (dirección {direccion}): lado − = {libres[0]*1000:.0f} mm, "
        f"lado + = {libres[1]*1000:.0f} mm.")
    if Mu_caras is not None:
        phiMn = phi_mn_hormigon_simple(b, base, horm)
        for k, signo in enumerate("−+"):
            if libres[k] < ldh and Mu_caras[k] <= phiMn:
                libres[k] += lado
                pasos.append(
                    f"En la cara del lado {signo} el momento es Mu = {Mu_caras[k]:.1f} kN·m ≤ φ·Mn = {phiMn:.1f} kN·m "
                    "del hormigón simple (art. 14.5.2.1): esa sección no necesita la armadura. Lo que se ancla de "
                    "ese lado es la tracción de la cara opuesta (art. 13.2.8.2), con el ancho de la columna: "
                    f"{libres[k]*1000:.0f} mm.")
    disponible = max(min(libres), 0.0)
    recta = ld <= disponible
    pasos.append(
        f"Barra recta: ld = {ld*1000:.0f} mm {'≤' if recta else '>'} disponible = {disponible*1000:.0f} mm → "
        + ("VERIFICA sin contar el gancho." if recta else "no alcanza; se cuenta el gancho a 90°."))
    demanda = ld if recta else ldh
    if not recta:
        pasos += pasos_ldh
        pasos.append(
            f"Verificación con gancho: ldh = {ldh*1000:.0f} mm {'≤' if ldh <= disponible else '>'} "
            f"disponible = {disponible*1000:.0f} mm → "
            + ("VERIFICA con gancho a 90°." if ldh <= disponible else
               "NO VERIFICA ni con gancho: reducir el diámetro de barra o ampliar la base."))
    return Verificacion(
        nombre=f"B.6 Anclaje de la armadura inferior ({direccion})",
        demanda=demanda,
        capacidad=disponible,
        unidad="m",
        referencia=ref("anclaje"),
        detalle=(
            f"{'ld' if recta else 'ldh'}={demanda*1000:.0f} mm "
            f"({'barra recta' if recta else f'con gancho; recta ld={ld*1000:.0f} mm'}); "
            f"disponible = {disponible*1000:.0f} mm"
        ),
        pasos=pasos,
    )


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


def _compresion_permanente(combo: Combinacion) -> float:
    """Nc [kN]: compresión PERMANENTE que ayuda en la fricción de la junta (art.
    22.9.4.5): la de la combinación, pero no más que 0,9 veces el axial de la carga
    permanente cuando se lo conoce (la sobrecarga puede no estar)."""
    limite = combo.N if combo.N_permanente is None else min(combo.N, 0.9 * combo.N_permanente)
    return max(limite, 0.0)


def armadura_espera(
    combos: list[Combinacion], columna: Columna, acero: Acero, superficie: str = "no_rugoso",
) -> float:
    """Armadura de espera necesaria [mm²]: la mínima de la interfaz (0,005·Ag) o la
    que pidan las combinaciones últimas, que es la suma de la tracción neta (art.
    16.3.1.2(b): la espera la toma toda) y la de corte por fricción que la compresión
    permanente no cubre (art. 22.9.4.6). Se limita al 8 % de la sección."""
    As = armadura_espera_minima(columna)
    mu, fy_v = _MU[superficie], min(acero.fy, 420.0)
    for c in combos:
        As_t = max(-c.N, 0.0) * 1000.0 / (PHI_FLEXION_TRACCION * acero.fy)
        Avf = (math.hypot(c.Vx, c.Vy) / (PHI_CORTE * mu) - _compresion_permanente(c)) * 1000.0 / fy_v
        As = max(As, As_t + max(Avf, 0.0))
    return min(As, CUANTIA_MAX_COLUMNA * columna.area * 1e6)


# Coeficientes de fricción μ (Tabla 22.9.4.2), hormigón de peso normal.
_MU = {"monolitico": 1.4, "rugoso": 1.0, "no_rugoso": 0.6, "acero": 0.7}


def verif_corte_friccion(
    combo: Combinacion, As_espera: float, columna: Columna, horm: Hormigon,
    acero: Acero, superficie: str = "no_rugoso",
) -> Verificacion:
    """B.7 — Corte por fricción en la junta columna-base (art. 22.9.4).

    Vn = μ·(Avf·fy + Nc), limitado por la Tabla 22.9.4.4; φ = 0.75. Nc es solo la
    compresión permanente (art. 22.9.4.5) y, con tracción neta, la armadura que la
    toma no cuenta para la fricción (art. 22.9.4.6).
    """
    Vu_h = math.hypot(combo.Vx, combo.Vy)
    mu = _MU[superficie]
    fy = min(acero.fy, 420.0)  # límite fyt para corte por fricción (art. 20.2.1.3)
    Nc = _compresion_permanente(combo)
    As_t = max(-combo.N, 0.0) * 1000.0 / (PHI_FLEXION_TRACCION * acero.fy)
    Avf = max(As_espera - As_t, 0.0)
    # Avf·fy en kN: As[mm²]·fy[MPa] = N -> /1000.
    Vn_sin_limite = mu * (Avf * fy / 1000.0 + Nc)     # kN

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

    texto_Nc = ("no hay compresión permanente que ayude" if Nc == 0.0 else
                "compresión permanente a través del plano (art. 22.9.4.5)"
                + ("" if combo.N_permanente is None else
                   f": min(Nu; 0.9·N_D) = min({combo.N:.1f}; 0.9·{combo.N_permanente:.1f})"))
    pasos = [
        f"Corte horizontal mayorado en la junta columna-base: Vu = √(Vx²+Vy²) = {Vu_h:.1f} kN.",
        f"Coeficiente de fricción: μ = {mu:g} (superficie «{superficie}», Tabla 22.9.4.2, hormigón de "
        "peso normal).",
        f"Armadura de espera que cruza la junta: As = {As_espera:.0f} mm²"
        + (f", menos la que toma la tracción neta (art. 22.9.4.6), |Nu|/(φ·fy) = {As_t:.0f} mm²" if As_t else "")
        + f" → Avf = {Avf:.0f} mm²; fy = {fy:g} MPa (≤ 420 MPa, art. 20.2.1.3). "
        f"Nc = {Nc:.1f} kN: {texto_Nc}.",
        f"Vn = μ·(Avf·fy + Nc) = {mu:g}·({Avf:.0f}·{fy:g}·10^{{−3}} + {Nc:.1f}) = {Vn_sin_limite:.0f} kN.",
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
            f"μ={mu:g} ({superficie}); Vn=μ·(Avf·fy+Nc)={Vn:.0f} kN "
            f"(Avf={Avf:.0f} mm², Nc={Nc:.1f} kN; límite {Vn_max:.0f} kN); φ·Vn={phi_Vn:.0f} kN"
        ),
        pasos=pasos,
    )


def verif_traccion_espera(
    combo: Combinacion, As_espera: float, columna: Columna, acero: Acero,
) -> Verificacion:
    """B.9 — Con tracción neta, la armadura de espera toma toda la fuerza que cruza
    la junta (art. 16.3.1.2(b)): φ·As·fy ≥ |Nu|, φ = 0.90."""
    Nt = max(-combo.N, 0.0)
    capacidad = PHI_FLEXION_TRACCION * As_espera * acero.fy / 1000.0
    ok = Nt <= capacidad
    pasos = [
        f"El hormigón de la junta no toma tracción: |Nu| = {Nt:.1f} kN pasa completo por la armadura de "
        "espera (art. 16.3.1.2(b)).",
        f"Resistencia: φ·As·fy = {PHI_FLEXION_TRACCION:g}·{As_espera:.0f}·{acero.fy:g}·10^{{−3}} = "
        f"{capacidad:.0f} kN.",
        f"Verificación: |Nu| = {Nt:.1f} kN {'≤' if ok else '>'} {capacidad:.0f} kN → "
        + ("VERIFICA." if ok else "NO VERIFICA: la espera necesaria supera el 8 % de la sección; "
                                  "agrandar la columna."),
    ]
    return Verificacion(
        nombre="B.9 Tracción en la armadura de espera (|Nu| ≤ φ·As·fy)",
        demanda=Nt,
        capacidad=capacidad,
        unidad="kN",
        referencia=ref("traccion_espera"),
        detalle=f"|Nu|={Nt:.1f} kN; As={As_espera:.0f} mm²; φ·As·fy={capacidad:.0f} kN",
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# B.7 (cont.) — Anclaje en compresión de la armadura de espera (dowels)
# ---------------------------------------------------------------------------
_LDC_MIN = 0.200  # m (art. 25.4.9.1(b))


def ldc_compresion_con_pasos(
    db: float, horm: Hormigon, acero: Acero, confinada: bool = False,
) -> tuple[float, list[str]]:
    """Longitud de anclaje en compresión ldc [m] (art. 25.4.9) y el desarrollo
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


def _disponible_espera(base: Base, db_flexion: float) -> tuple[float, str]:
    """Longitud vertical [m] para anclar la espera: se apoya sobre las dos capas de
    la armadura inferior de la base."""
    disponible = base.h - base.recubrimiento - 2.0 * db_flexion
    return disponible, (
        "Longitud vertical disponible dentro de la base, hasta la armadura inferior: h − recubrimiento "
        f"− 2·db = {base.h*1000:.0f} − {base.recubrimiento*1000:.0f} − 2·{db_flexion*1000:.0f} = "
        f"{disponible*1000:.0f} mm.")


def verif_anclaje_compresion(
    base: Base, db_espera: float, db_flexion: float, horm: Hormigon, acero: Acero,
    confinada: bool = False,
) -> Verificacion:
    """B.7 — La longitud de anclaje en compresión de la espera (ldc) debe caber en
    el canto de la base."""
    ldc, pasos = ldc_compresion_con_pasos(db_espera, horm, acero, confinada)
    disponible, texto = _disponible_espera(base, db_flexion)
    pasos += [
        texto,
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

    El mecanismo resistente es el peso propio de la base, el suelo de relleno que la cubre y, si está cargado,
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
        "Se verifica el equilibrio global al levantamiento.",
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
    base: Base, columna: Columna, db_espera: float, db_flexion: float, horm: Hormigon, acero: Acero,
    con_gancho: bool = False, confinamiento_favorable: bool = False, recub_columna: float = 0.0,
) -> Verificacion:
    """B.9 — Anclaje en tracción de la armadura de espera dentro del canto de la
    base, cuando el arranque de columna trabaja en tracción neta (Nu ≤ 0).

    con_gancho: la espera termina en gancho a 90° (`Tronco.gancho_espera`): se
        exige ldh en vez de ld.
    recub_columna: distancia de la cara de la columna a la espera [m], que se suma a
        la distancia al borde de la base para el recubrimiento lateral del gancho.
    """
    disponible, texto = _disponible_espera(base, db_flexion)
    ld, pasos = ld_traccion_con_pasos(db_espera, horm, acero, confinamiento_favorable)
    pasos += [texto]
    if con_gancho:
        al_borde = min(base.L / 2.0 - abs(columna.pos_x) - columna.bx / 2.0,
                       base.B / 2.0 - abs(columna.pos_y) - columna.by / 2.0)
        demanda, pasos_ldh = ldh_traccion_con_pasos(
            db_espera, horm, acero, al_borde + recub_columna, base.recubrimiento)
        pasos += ["La espera termina en gancho normal a 90° apoyado en la armadura inferior de la base."]
        pasos += pasos_ldh
    else:
        demanda = ld
    etiqueta = "ldh" if con_gancho else "ld"
    ok = demanda <= disponible
    consejo = ("reducir el diámetro de barra o aumentar el canto" if con_gancho else
               "usar gancho a 90° en la espera, reducir el diámetro de barra o aumentar el canto")
    pasos.append(
        f"Verificación: {etiqueta} = {demanda*1000:.0f} mm {'≤' if ok else '>'} disponible = "
        f"{disponible*1000:.0f} mm → " + ("VERIFICA." if ok else f"NO VERIFICA: {consejo}."))
    return Verificacion(
        nombre="B.9 Anclaje en tracción de la espera" + (" (con gancho)" if con_gancho else " (barra recta)"),
        demanda=demanda,
        capacidad=disponible,
        unidad="m",
        referencia=ref("anclaje"),
        detalle=(f"{etiqueta}={demanda*1000:.0f} mm; disponible en el canto = {disponible*1000:.0f} mm"
                 + ("" if ok else f"  → {consejo}")),
        pasos=pasos,
    )


def verifs_transferencia(
    combo: Combinacion, base: Base, columna: Columna, hormigon: Hormigon, acero: Acero,
    As_espera: float, *, db_espera: float, db_flexion: float, superficie_junta: str = "no_rugoso",
    confinamiento_dowels: bool = False, tronco: Tronco | None = None,
) -> list[Verificacion]:
    """Transferencia de esfuerzos en la junta columna-base para una combinación
    última: B.7 si la columna comprime, B.9 si tira hacia arriba."""
    friccion = verif_corte_friccion(combo, As_espera, columna, hormigon, acero, superficie_junta)
    if not es_traccion(combo):
        return [
            verif_aplastamiento(combo.N, columna, base, hormigon),
            friccion,
            verif_anclaje_compresion(base, db_espera, db_flexion, hormigon, acero, confinamiento_dowels),
        ]
    return [
        friccion,
        verif_traccion_espera(combo, As_espera, columna, acero),
        verif_anclaje_traccion_espera(
            base, columna, db_espera, db_flexion, hormigon, acero,
            con_gancho=bool(tronco and tronco.gancho_espera),
            confinamiento_favorable=confinamiento_dowels,
            recub_columna=tronco.recubrimiento if tronco else 0.0),
    ]


# ---------------------------------------------------------------------------
# B.9 (cont.) — Flexión invertida y armadura SUPERIOR bajo levantamiento
# ---------------------------------------------------------------------------
def momento_levantamiento_con_pasos(
    base: Base, columna: Columna, direccion: str, hormigon: Hormigon, suelo: Suelo,
    factor_D: float = 1.0,
) -> tuple[float, list[str]]:
    """Mu [kN·m] en la sección crítica (cara de columna) de la flexión
    INVERTIDA que arma la cara SUPERIOR cuando Nu ≤ 0 (B.9, levantamiento).

    El peso de la base y el del relleno —carga uniforme w = γ_hormigón·h +
    γ_suelo·(Df−h) [kPa]— "cuelgan" de la columna: el voladizo flexiona al revés
    que con la presión de contacto y tracciona la cara SUPERIOR. Con la base del
    todo despegada, Mu = w·ancho·voladizo²/2 (lado más largo); si queda contacto en
    parte de la planta el momento es menor, así que esto es una cota segura.

    factor_D: factor de la carga permanente de la combinación; w se mayora con él
        cuando supera 1.

    El peso del tronco NO se incluye: lo sostiene directamente la columna.
    """
    w = max(factor_D, 1.0) * (hormigon.peso_especifico * base.h + suelo.peso_especifico * base.suelo_sobre_base)

    if direccion == "x":
        b = base.B
        vol_pos = base.L / 2.0 - columna.cara_x_pos
        vol_neg = columna.cara_x_neg - (-base.L / 2.0)
    elif direccion == "y":
        b = base.L
        vol_pos = base.B / 2.0 - columna.cara_y_pos
        vol_neg = columna.cara_y_neg - (-base.B / 2.0)
    else:
        raise ValueError("direccion debe ser 'x' o 'y'")

    m_pos = w * b * vol_pos ** 2 / 2.0
    m_neg = w * b * vol_neg ** 2 / 2.0
    Mu = max(m_pos, m_neg)
    voladizo_gob = vol_pos if m_pos >= m_neg else vol_neg

    pasos = [
        "Con Nu ≤ 0 (la columna tira hacia arriba, B.9) el peso de la base y el del relleno "
        "cuelgan de la columna y flexionan el voladizo al revés que la presión de contacto, "
        "traccionando la cara SUPERIOR: se arma esa cara con el procedimiento de B.4/B.5.",
        f"Carga gravitatoria uniforme: w = {f'{factor_D:g}·' if factor_D > 1.0 else ''}"
        f"[γ_hormigón·h + γ_suelo·(Df−h)] = {w:.2f} kPa (el peso del tronco no flexiona el voladizo).",
        f"Momento en la sección crítica (cara de columna, mismo criterio de "
        f"B.4, art. 13.2.7.1), corte de cuerpo libre del voladizo: "
        f"Mu = w·ancho·voladizo²/2, con voladizo + = {vol_pos:.3f} m, "
        f"voladizo − = {vol_neg:.3f} m (ancho = {b:g} m) → gobierna "
        f"voladizo = {voladizo_gob:.3f} m → Mu = {Mu:.1f} kN·m.",
    ]
    return Mu, pasos


def dimensionar_armadura_superior_levantamiento(
    base: Base, columna: Columna, direccion: str, hormigon: Hormigon, acero: Acero,
    suelo: Suelo, d: float, factor_D: float = 1.0,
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
    Mu, pasos_mu = momento_levantamiento_con_pasos(base, columna, direccion, hormigon, suelo, factor_D)
    b = base.B if direccion == "x" else base.L
    rf = dimensionar_flexion(Mu, b, d, base, hormigon, acero)
    v = rf.verificacion
    # El primer paso de `dimensionar_flexion` describe la obtención de Mu por
    # integración de la presión de contacto; acá viene del peso de la base y del relleno.
    v2 = replace(
        v,
        nombre=f"B.9 Flexión armadura superior — levantamiento (dir. {direccion})",
        pasos=pasos_mu + v.pasos[1:],
    )
    return replace(rf, verificacion=v2)


def phi_mn_hormigon_simple(ancho: float, base: Base, horm: Hormigon) -> float:
    """φ·Mn [kN·m] de la base sin armadura (art. 14.5.2.1): φ·0.42·λ·√f'c·Sm, con φ = 0.60 y
    Sm con h − 50 mm, por estar hormigonada contra el suelo (art. 14.5.1.7)."""
    Sm = ancho * max(base.h - 0.050, 0.0) ** 2 / 6.0                          # m³
    return PHI_PEDESTAL_SIMPLE * 0.42 * LAMBDA_PESO_NORMAL * horm.raiz_fc * 1000.0 * Sm


def cara_superior_sin_armar(
    Mu: float, ancho: float, base: Base, horm: Hormigon, direccion: str,
) -> Verificacion:
    """B.4 — Con despegue parcial, la parte de la base que se separa del suelo cuelga
    y tracciona la cara superior. Si el hormigón simple la resiste
    (`phi_mn_hormigon_simple`) no hace falta armadura superior."""
    phiMn = phi_mn_hormigon_simple(ancho, base, horm)
    Sm = ancho * max(base.h - 0.050, 0.0) ** 2 / 6.0
    ft = 0.42 * LAMBDA_PESO_NORMAL * horm.raiz_fc                             # MPa
    ok = Mu <= phiMn
    pasos = [
        "Con esta combinación parte de la base se separa del suelo y su peso (con el del relleno) cuelga: "
        f"tracciona la cara superior con Mu = {Mu:.1f} kN·m en la cara de columna (dirección {direccion}).",
        f"Resistencia sin armadura (hormigón simple, art. 14.5.2.1): φ·Mn = φ·0.42·λ·√f'c·Sm = "
        f"{PHI_PEDESTAL_SIMPLE:g}·{ft:.2f}·10³·{Sm:.4f} = {phiMn:.1f} kN·m, con Sm = b·(h − 50 mm)²/6 "
        "(art. 14.5.1.7).",
        f"Verificación: Mu = {Mu:.1f} kN·m {'≤' if ok else '>'} {phiMn:.1f} kN·m → "
        + ("no hace falta armadura superior." if ok else "hace falta armadura superior."),
    ]
    return Verificacion(
        nombre=f"B.4 Cara superior sin armadura (despegue parcial, dir. {direccion})",
        demanda=Mu,
        capacidad=phiMn,
        unidad="kN·m",
        referencia=ref("cara_superior_simple"),
        detalle=f"Mu,sup={Mu:.1f} kN·m; φMn (hormigón simple)={phiMn:.1f} kN·m",
        pasos=pasos,
    )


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


def separacion_barras(
    As_total: float, ancho: float, db: float, recub: float, s_max: float | None = None,
) -> tuple[int, float, list[str]]:
    """Barras de diámetro db para cubrir As_total [mm²] en un ancho dado [m], con
    recubrimiento lateral recub y separación entre ejes no mayor que s_max.

    Devuelve (n_barras, separación entre ejes [m], desarrollo para la memoria).
    """
    disponible = ancho - 2.0 * (recub + db / 2.0)
    n_As = max(2, math.ceil(As_total / area_barra(db) - 1e-9))
    n_s = math.ceil(disponible / s_max - 1e-9) + 1 if s_max else 2
    n = max(n_As, n_s)
    s = disponible / (n - 1)
    pasos = [
        f"Barras para As = {As_total:.0f} mm² con Ø{db*1000:.0f} (Ab = {area_barra(db):.0f} mm²): "
        f"n = As/Ab → {n_As}"
        + (f"; por la separación máxima de {s_max*1000:.0f} mm → {n_s}" if s_max else "")
        + f" → {n} barras. Separación entre ejes: s = [ancho − 2·(recub + db/2)]/(n − 1) = "
        f"[{ancho*1000:.0f} − 2·({recub*1000:.0f} + {db*1000:.0f}/2)]/{n - 1} = {s*1000:.0f} mm.",
    ]
    return n, s, pasos


def separacion_maxima(base: Base) -> float:
    """Separación máxima en la sección crítica [m]: min(2h; 300 mm) (art. 8.7.2.2)."""
    return min(2.0 * base.h, 0.300)


def verif_separacion_maxima(s: float, base: Base) -> Verificacion:
    """B.8 — s ≤ min(2h; 300 mm) en la sección crítica (art. 8.7.2.2)."""
    s_max = separacion_maxima(base)
    pasos = [
        f"Separación máxima admitida en la sección crítica (art. 8.7.2.2): s_max = min(2·h; 300 mm) = "
        f"min(2·{base.h*1000:.0f}; 300) = {s_max*1000:.0f} mm.",
        f"Verificación: s = {s*1000:.0f} mm {'≤' if s <= s_max + 1e-9 else '>'} s_max = {s_max*1000:.0f} mm → "
        f"{'VERIFICA' if s <= s_max + 1e-9 else 'NO VERIFICA (agregar barras)'}.",
    ]
    return Verificacion(
        nombre="B.8 Separación máxima de armadura",
        demanda=min(s, s_max) if s <= s_max + 1e-9 else s,
        capacidad=s_max,
        unidad="m",
        referencia=ref("separacion_maxima"),
        detalle=f"s={s*1000:.0f} mm ≤ min(2h; 300 mm) = {s_max*1000:.0f} mm",
        pasos=pasos,
    )


def verif_separacion_minima(
    s: float, db: float, d_agg: float = 0.020, columna: bool = False,
) -> Verificacion:
    """B.8/C.4 — Separación libre mínima entre barras: máx(25 mm; db; 4/3·dagg) en una
    capa horizontal (art. 25.2.1) y máx(40 mm; 1,5·db; 4/3·dagg) en la armadura
    longitudinal de columnas (art. 25.2.3).

    d_agg: tamaño máximo nominal del agregado grueso [m].
    demanda = s_min requerida, capacidad = separación libre disponible.
    """
    s_libre = s - db   # separación entre ejes menos un diámetro = libre
    piso, k, articulo = (0.040, 1.5, "25.2.3") if columna else (0.025, 1.0, "25.2.1")
    s_min = max(piso, k * db, (4.0 / 3.0) * d_agg)
    k_db = "1.5·db" if columna else "db"
    ok = s_libre >= s_min
    pasos = [
        f"Separación libre entre barras: s_libre = s − db = {s*1000:.0f} − "
        f"{db*1000:.0f} = {s_libre*1000:.0f} mm.",
        f"Mínimo reglamentario (art. {articulo}): s_min = max({piso*1000:.0f} mm; {k_db}; (4/3)·dagg) "
        f"= max({piso*1000:.0f}; {k*db*1000:.0f}; (4/3)·{d_agg*1000:.0f}) = {s_min*1000:.0f} mm "
        f"(dagg = {d_agg*1000:.0f} mm, tamaño máximo del agregado).",
        f"Verificación: s_libre = {s_libre*1000:.0f} mm {'≥' if ok else '<'} s_min = {s_min*1000:.0f} mm → "
        f"{'VERIFICA' if ok else 'NO VERIFICA (menos barras o de mayor diámetro)'}.",
    ]
    return Verificacion(
        nombre="B.8 Separación mínima de armadura",
        demanda=s_min,
        capacidad=s_libre,
        unidad="m",
        referencia=ref("separacion_minima"),
        detalle=(f"s_libre={s_libre*1000:.0f} mm ≥ max({piso*1000:.0f}; {k_db}={k*db*1000:.0f}; "
                 f"(4/3)·dagg={(4/3)*d_agg*1000:.0f}) mm = {s_min*1000:.0f} mm"),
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
        "Tronco sin armadura longitudinal (n_barras_long=0): se verifica "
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
    """C.2 — Pedestal de hormigón simple con carga axial y flexión biaxial (Tabla
    14.5.4.1), en el pie del tronco. Se verifican las dos caras:

        comprimida:   Mux/φMnx + Muy/φMny + Pu/φPn ≤ 1
        traccionada:  Mux/Sx + Muy/Sy − Pu/Ag ≤ φ·0.42·λ·√f'c

    con Pn = 0.60·f'c·Ag·[1 − (lc/(32·h))²] (art. 14.5.3.1), Mn = 0.85·f'c·S (art.
    14.5.2.1(b)) y φ = 0.60. La tracción neta no se admite sin armadura.
    """
    N, Mx, My = _demanda_tronco(combo, tronco)
    Mx, My = abs(Mx), abs(My)
    fc, bx, by, Ag = hormigon.fc, columna.bx, columna.by, columna.area
    phi = PHI_PEDESTAL_SIMPLE
    Sx, Sy = bx * by ** 2 / 6.0, by * bx ** 2 / 6.0           # m³, para Mx y para My
    esbeltez = min(tronco.altura / (32.0 * min(bx, by)), 1.0)
    phi_Pn = phi * 0.60 * fc * 1000.0 * Ag * (1.0 - esbeltez ** 2)               # kN
    phi_Mnx, phi_Mny = (phi * 0.85 * fc * 1000.0 * S for S in (Sx, Sy))          # kN·m
    phi_ft = phi * 0.42 * LAMBDA_PESO_NORMAL * hormigon.raiz_fc                  # MPa

    compresion = Mx / phi_Mnx + My / phi_Mny + max(N, 0.0) / phi_Pn if phi_Pn > 0.0 else math.inf
    sigma_t = (Mx / Sx + My / Sy - N / Ag) / 1000.0                              # MPa
    traccion = max(sigma_t, 0.0) / phi_ft
    pasos = [
        f"Solicitación en el pie del tronco: N = {N:.1f} kN, |Mx| = {Mx:.1f} kN·m, |My| = {My:.1f} kN·m "
        "(el corte suma momento en la altura del tronco).",
        f"Sección: Ag = {Ag:.4f} m², Sx = bx·by²/6 = {Sx:.5f} m³, Sy = by·bx²/6 = {Sy:.5f} m³.",
    ]
    if N <= 0.0:
        razon = math.inf
        pasos.append("Hay tracción neta: un tronco sin armadura longitudinal no la toma (NO VERIFICA). "
                     "Armar el tronco.")
    else:
        razon = max(compresion, traccion)
        pasos += [
            f"Resistencias (φ = {phi:g}): φPn = φ·0.60·f'c·Ag·[1 − (lc/(32·h))²] = {phi_Pn:.0f} kN (art. "
            f"14.5.3.1); φMn = φ·0.85·f'c·S = {phi_Mnx:.1f} kN·m (Mx) y {phi_Mny:.1f} kN·m (My) (art. "
            f"14.5.2.1); tracción φ·0.42·λ·√f'c = {phi_ft:.2f} MPa.",
            f"Cara comprimida (Tabla 14.5.4.1): Mux/φMnx + Muy/φMny + Pu/φPn = {Mx/phi_Mnx:.3f} + "
            f"{My/phi_Mny:.3f} + {N/phi_Pn:.3f} = {compresion:.3f}.",
            f"Cara traccionada: Mux/Sx + Muy/Sy − Pu/Ag = {sigma_t:.2f} MPa → {traccion:.3f} de la "
            "resistencia a tracción.",
            f"Verificación: máx({compresion:.3f}; {traccion:.3f}) = {razon:.3f} {'≤' if razon <= 1 else '>'} 1 → "
            + ("VERIFICA." if razon <= 1.0 else "NO VERIFICA: armar el tronco o agrandar la sección."),
        ]
    return Verificacion(
        nombre="C.2 Resistencia del pedestal de hormigón simple (tronco)",
        demanda=razon if N > 0.0 else 1.0,
        capacidad=1.0 if N > 0.0 else 0.0,
        unidad="(razón)",
        referencia=ref("pedestal_simple_tronco"),
        detalle=(f"cara comprimida {compresion:.3f}; cara traccionada {traccion:.3f} ≤ 1" if N > 0.0 else
                 f"N={N:.1f} kN: tracción neta, requiere armadura longitudinal"),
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


def verif_separacion_barras_tronco(
    tronco: Tronco, columna: Columna, d_agg: float = 0.020,
) -> Verificacion:
    """C.4 — Separación libre entre barras longitudinales del tronco ≥
    max(40 mm; 1.5·db; (4/3)·dagg) (art. 25.2.3), tomando el par de barras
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
    v = verif_separacion_minima(s_centro, db_par, d_agg, columna=True)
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


def verif_diametro_estribos_tronco(tronco: Tronco) -> Verificacion:
    """C.5 — Diámetro mínimo de los estribos según el de las barras longitudinales
    (art. 25.7.2.2)."""
    db = tronco.diametro_max_long
    minimo = 0.006 if db <= 0.016 else 0.008 if db <= 0.025 else 0.010 if db <= 0.032 else 0.012
    ok = tronco.d_estribos >= minimo - 1e-9
    return Verificacion(
        nombre="C.5 Diámetro de estribos (tronco)",
        demanda=minimo,
        capacidad=max(tronco.d_estribos, minimo) if ok else tronco.d_estribos,
        unidad="m",
        referencia=ref("estribos_tronco"),
        detalle=f"Ø{tronco.d_estribos*1000:.0f} ≥ Ø{minimo*1000:.0f} para barras Ø{db*1000:.0f}",
        pasos=[
            f"Diámetro mínimo de estribo para barras longitudinales Ø{db*1000:.0f} (art. 25.7.2.2: Ø6 hasta "
            f"Ø16; Ø8 hasta Ø25; Ø10 hasta Ø32; Ø12 más allá): Ø{minimo*1000:.0f}.",
            f"Verificación: Ø{tronco.d_estribos*1000:.0f} {'≥' if ok else '<'} Ø{minimo*1000:.0f} → "
            f"{'VERIFICA' if ok else 'NO VERIFICA'}.",
        ],
    )


# ---------------------------------------------------------------------------
# C.6 — Empalme por yuxtaposición espera → armadura longitudinal del tronco
# ---------------------------------------------------------------------------
def lsc_empalme_compresion(db: float, acero: Acero) -> float:
    """Longitud de empalme por yuxtaposición en compresión lsc [m] (art. 25.5.5.1,
    f'c ≥ 20 MPa): 0.07·fy·db con fy ≤ 420 MPa, (0.13·fy − 24)·db si es mayor; ≥ 300 mm."""
    k = 0.07 * acero.fy if acero.fy <= 420.0 else 0.13 * acero.fy - 24.0
    return max(k * db, 0.300)


def verif_empalme_compresion_tronco(
    tronco: Tronco, db_espera: float, hormigon: Hormigon, acero: Acero,
) -> Verificacion:
    """C.6 — Empalme por yuxtaposición en COMPRESIÓN entre la armadura de espera
    (db_espera) y la longitudinal del tronco: debe caber en la altura del tronco.
    Con barras de distinto diámetro, el mayor entre ldc de la más gruesa y lsc de la
    más fina (art. 25.5.5.4)."""
    db_menor = min(db_espera, tronco.diametro_min_long)
    db_mayor = max(db_espera, tronco.diametro_max_long)
    lsc = lsc_empalme_compresion(db_menor, acero)
    formula = ("0.07·fy·db" if acero.fy <= 420.0 else "(0.13·fy − 24)·db")
    pasos = [
        f"Empalme en compresión entre la espera (Ø{db_espera*1000:.0f}) y la armadura longitudinal del "
        f"tronco (Ø{' y Ø'.join(f'{x*1000:.0f}' for x in sorted(set(tronco.diametros_presentes)))}): "
        f"lsc = {formula} ≥ 300 mm (art. 25.5.5.1) = {lsc*1000:.0f} mm con Ø{db_menor*1000:.0f}.",
    ]
    requerida = lsc
    if db_mayor > db_menor + 1e-9:
        ldc, pasos_ldc = ldc_compresion_con_pasos(db_mayor, hormigon, acero)
        requerida = max(lsc, ldc)
        pasos += [f"Las barras tienen distinto diámetro: también debe cubrir ldc de la mayor, "
                  f"Ø{db_mayor*1000:.0f} (art. 25.5.5.4)."] + pasos_ldc
    disponible = tronco.altura
    ok = requerida <= disponible
    pasos.append(
        f"Verificación: empalme = {requerida*1000:.0f} mm {'≤' if ok else '>'} altura del tronco = "
        f"{disponible*1000:.0f} mm → "
        f"{'VERIFICA' if ok else 'NO VERIFICA (aumentar la altura del tronco o reducir el diámetro de barra)'}.")
    return Verificacion(
        nombre="C.6 Empalme espera-tronco en compresión (≤ altura del tronco)",
        demanda=requerida,
        capacidad=disponible,
        unidad="m",
        referencia=ref("empalme_tronco"),
        detalle=f"empalme={requerida*1000:.0f} mm ≤ altura tronco={disponible*1000:.0f} mm",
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
    perímetro del núcleo; se descuenta el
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
    eps_tc = eps_y + 0.003                    # controlada por tracción (Tabla 21.2.2)
    if eps_t >= eps_tc:
        phi = PHI_FLEXION_TRACCION
    elif eps_t <= eps_y:
        phi = PHI_COMPRESION_TRONCO
    else:
        phi = PHI_COMPRESION_TRONCO + (eps_t - eps_y) / (eps_tc - eps_y) * (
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
    excentricidad e = M/N (e ≥ 0), por bisección sobre c. Sin el tope de 0.80·Po
    (art. 22.4.2.1), que se aplica al final sobre el Pn biaxial: recortar Pnx y Pny
    antes de la fórmula de Bresler lo castigaría dos veces."""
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

    return _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)


def _mn0_tronco(
    direccion: str, columna: Columna, tronco: Tronco, hormigon: Hormigon, acero: Acero,
) -> tuple[float, float]:
    """(Mn0, φ) de flexión pura (Pn=0), por bisección sobre c."""
    h = columna.bx if direccion == "x" else columna.by
    c_lo, c_hi = 1e-4 * h, 20.0 * h

    def Pn_de(c: float) -> float:
        return _interaccion_tronco(c, direccion, columna, tronco, hormigon, acero)[0]

    p_lo = Pn_de(c_lo)
    for _ in range(60):
        c_mid = 0.5 * (c_lo + c_hi)
        p_mid = Pn_de(c_mid)
        if p_lo * p_mid <= 0:
            c_hi = c_mid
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
        Mnx0, phi_x = _mn0_tronco("y", columna, tronco, hormigon, acero)   # Mx_pie <-> dirección "y"
        Mny0, phi_y = _mn0_tronco("x", columna, tronco, hormigon, acero)   # My_pie <-> dirección "x"
        Pnt = _pnt_tronco(tronco, acero)
        phi = min(phi_x, phi_y)
        aprov_N = abs(N) / (phi * Pnt) if N < 0 else 0.0
        aprov_Mx = Mx_b / (phi * Mnx0) if Mnx0 > 0 else math.inf
        aprov_My = My_b / (phi * Mny0) if Mny0 > 0 else math.inf
        razon = aprov_N + aprov_Mx + aprov_My
        pasos += [
            f"Nu = {N:.1f} kN < 0.10·Po (o tracción neta): se usa la interacción "
            "LINEAL de momentos (más conservadora que Bresler para bajo axial).",
            f"Flexión pura: Mnx0 = {Mnx0:.1f} kN·m, Mny0 = {Mny0:.1f} kN·m; "
            f"tracción pura: Pnt = Ast·fy = {Pnt:.0f} kN; φ = {phi:.2f} "
            "(según εt en flexión pura, Tabla 21.2.2).",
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


# ---------------------------------------------------------------------------
# Bloque C completo, para la zapata aislada y para cada columna de la combinada
# ---------------------------------------------------------------------------
def verifs_tronco(
    tronco: Tronco, columna: Columna, hormigon: Hormigon, acero: Acero, *,
    db_espera: float, d_agg: float, hay_traccion: bool,
) -> list[Verificacion]:
    """Chequeos del tronco que no dependen de la combinación."""
    v = [verif_recubrimiento_tronco(tronco)]
    if tronco.n_barras_long > 0:
        v += [
            verif_cuantia_minima_tronco(tronco, columna),
            verif_cuantia_maxima_tronco(tronco, columna),
            verif_n_barras_tronco(tronco),
            verif_separacion_barras_tronco(tronco, columna, d_agg),
            verif_estribos_tronco(tronco, columna),
        ]
        if tronco.d_estribos > 0.0:
            v.append(verif_diametro_estribos_tronco(tronco))
        v.append(verif_empalme_compresion_tronco(tronco, db_espera, hormigon, acero))
        if hay_traccion:
            v.append(verif_empalme_traccion_tronco(tronco, db_espera, hormigon, acero))
    else:
        v.append(verif_esbeltez_pedestal_simple(tronco, columna))
    v.append(verif_esbeltez_tronco(columna, tronco))
    return v


def verif_resistencia_tronco(
    combo: Combinacion, tronco: Tronco, columna: Columna, hormigon: Hormigon, acero: Acero,
) -> Verificacion:
    """Resistencia del tronco para una combinación última: C.7 si está armado, C.2 si
    es un pedestal de hormigón simple."""
    if tronco.n_barras_long > 0:
        return verif_flexocompresion_tronco(combo, columna, tronco, hormigon, acero)
    return verif_compresion_pedestal_simple(combo, tronco, columna, hormigon)
