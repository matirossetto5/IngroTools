"""
Bloque A — Verificaciones geotécnicas (cargas de SERVICIO).

  A.2  Capacidad portante        verif_capacidad_portante
  A.3  Vuelco                    verif_vuelco
  A.4  Deslizamiento             verif_deslizamiento
  A.5  Asentamientos             asentamiento_inmediato, asentamiento_consolidacion,
                                 verif_asentamiento_total
  A.6  Despegue (límite)         verif_despegue

(A.1 distribución de presiones está en `presiones.py`.)

A.5 es opcional por componente: el asentamiento inmediato solo se evalúa si
el Suelo trae `Es`; el de consolidación solo si trae `Cc`, `e0` y
`H_compresible`. Si no hay datos para ninguno, `verif_asentamiento_total`
devuelve None y el pipeline simplemente no agrega la verificación (no fuerza
al usuario a completar parámetros de compresibilidad que puede no tener).

Unidades: fuerzas kN, longitudes m, presiones kPa, ángulos en grados.

Capacidad portante — ecuación general de capacidad de carga con:
  - factores Nc, Nq, Nγ de Vesić,
  - factores de forma y profundidad (Vesić/Hansen) sobre dimensiones efectivas,
  - factores de inclinación (Vesić) por la resultante horizontal Vx, Vy,
  - área efectiva de Meyerhof B'=B-2·e_B, L'=L-2·e_L.
Referencias: Terzaghi–Peck; Meyerhof (1963); Brinch Hansen (1970);
Vesić (1973/75); Bowles §4; Das. CIRSOC 201-2025 Cap. 13 remite a esta
bibliografía. (Ver también `normativa.ref("capacidad_portante")`.)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.geometria import Base
from ..core.normativa import ref
from ..core.parametros import FactoresProyecto
from ..core.resultado import Verificacion
from ..core.solicitaciones import EsfuerzosFundacion
from ..core.suelo import Suelo, ModoPortante
from .presiones import PresionesContacto


# ---------------------------------------------------------------------------
# Factores de capacidad de carga (Vesić)
# ---------------------------------------------------------------------------
def factores_capacidad(phi_grados: float) -> tuple[float, float, float]:
    """Devuelve (Nc, Nq, Nγ) de Vesić.

    φ=0:  Nc = π+2 = 5.14, Nq = 1, Nγ = 0.
    φ>0:  Nq = e^(π·tanφ)·tan²(45+φ/2);  Nc = (Nq-1)/tanφ;
          Nγ = 2·(Nq+1)·tanφ   (Vesić).
    """
    phi = math.radians(phi_grados)
    if phi_grados <= 0:
        return (math.pi + 2.0, 1.0, 0.0)
    Nq = math.exp(math.pi * math.tan(phi)) * math.tan(math.pi / 4 + phi / 2) ** 2
    Nc = (Nq - 1.0) / math.tan(phi)
    Ng = 2.0 * (Nq + 1.0) * math.tan(phi)
    return (Nc, Nq, Ng)


@dataclass
class ResultadoCapacidad:
    """Detalle de la capacidad de carga (para la memoria de cálculo)."""

    q_ult: float           # kPa
    q_adm: float           # kPa
    B_ef: float            # m
    L_ef: float            # m
    factores: dict         # Nc, Nq, Ng, s*, d*, i*
    detalle: str
    pasos: list[str] = None  # desarrollo paso a paso (para la memoria)


def capacidad_carga_ultima(
    esf: EsfuerzosFundacion,
    base: Base,
    suelo: Suelo,
    factores_proy: FactoresProyecto,
) -> ResultadoCapacidad:
    """Capacidad de carga última q_ult y admisible q_adm = q_ult/FS (modo CÁLCULO).

    Usa dimensiones efectivas de Meyerhof por la excentricidad y factores de
    forma, profundidad e inclinación (Vesić). Todo en kPa.
    """
    phi_g = suelo.phi or 0.0
    phi = math.radians(phi_g)
    c = suelo.cohesion or 0.0                      # kPa
    gamma = suelo.peso_especifico                  # kN/m³
    q_sobrecarga = gamma * base.Df                 # kPa (presión de tapada)

    # Dimensiones efectivas de Meyerhof (área comprimida equivalente centrada).
    B_prima = base.B - 2.0 * abs(esf.e_y)          # e_y actúa sobre B
    L_prima = base.L - 2.0 * abs(esf.e_x)          # e_x actúa sobre L
    if B_prima <= 0 or L_prima <= 0:
        raise ValueError(
            "Excentricidad excesiva: dimensión efectiva <= 0 (resultante fuera "
            "de la base). Redimensionar."
        )
    B_ef = min(B_prima, L_prima)                   # ancho efectivo (menor)
    L_ef = max(B_prima, L_prima)
    r = B_ef / L_ef

    Nc, Nq, Ng = factores_capacidad(phi_g)

    # Factores de forma (Vesić).
    sc = 1.0 + (Nq / Nc) * r
    sq = 1.0 + r * math.tan(phi)
    sg = max(1.0 - 0.4 * r, 0.6)

    # Factores de profundidad (Hansen/Vesić), con k = Df/B (o atan si Df/B>1).
    # B es el ancho REAL de la base (lado menor), no el efectivo B': Bowles usa
    # B' solo en los factores de forma, inclinación y en el término de γ.
    B_real = min(base.B, base.L)
    ratio = base.Df / B_real
    k = ratio if ratio <= 1.0 else math.atan(ratio)
    dc = 1.0 + 0.4 * k
    dq = 1.0 + 2.0 * math.tan(phi) * (1.0 - math.sin(phi)) ** 2 * k
    dg = 1.0

    # Factores de inclinación (Vesić) por la resultante horizontal.
    H = esf.V_resultante
    V = esf.N_total
    A_ef = B_ef * L_ef
    if H <= 1e-12:
        ic = iq = ig = 1.0
    else:
        # Exponente m combinando direcciones. mB corresponde a H paralela al lado
        # EFECTIVO MENOR (B_ef) y mL a H paralela al lado efectivo mayor (L_ef).
        # Vx actúa según x (lado L' de la base) y Vy según y (lado B'): cuál de los
        # dos es el menor depende de las dimensiones y de la excentricidad.
        mB = (2.0 + B_ef / L_ef) / (1.0 + B_ef / L_ef)
        mL = (2.0 + L_ef / B_ef) / (1.0 + L_ef / B_ef)
        frac_x = (esf.Vx ** 2) / (H ** 2)
        frac_y = (esf.Vy ** 2) / (H ** 2)
        if L_prima >= B_prima:      # x es el lado efectivo mayor
            m = mL * frac_x + mB * frac_y
        else:                       # x es el lado efectivo menor
            m = mB * frac_x + mL * frac_y
        if phi_g <= 0:
            iq = 1.0
            ig = 1.0
            ic = 1.0 - m * H / (A_ef * c * Nc) if c > 0 else 0.0
        else:
            cot_phi = 1.0 / math.tan(phi)
            base_term = 1.0 - H / (V + A_ef * c * cot_phi)
            if base_term <= 0:
                raise ValueError(
                    "Carga horizontal excesiva: no hay capacidad portante "
                    "(gobierna deslizamiento). Redimensionar."
                )
            iq = base_term ** m
            ig = base_term ** (m + 1.0)
            ic = iq - (1.0 - iq) / (Nc * math.tan(phi))

    term_c = c * Nc * sc * dc * ic
    term_q = q_sobrecarga * Nq * sq * dq * iq
    term_g = 0.5 * gamma * B_ef * Ng * sg * dg * ig
    q_ult = term_c + term_q + term_g

    q_adm = q_ult / factores_proy.fs_capacidad_portante

    detalle = (
        f"Nc={Nc:.2f}, Nq={Nq:.2f}, Nγ={Ng:.2f}; "
        f"B'={B_ef:.3f} m, L'={L_ef:.3f} m; "
        f"q_ult={q_ult:.1f} kPa; FS={factores_proy.fs_capacidad_portante:g} "
        f"-> q_adm={q_adm:.1f} kPa"
    )
    pasos = [
        f"Datos del suelo (estudio geotécnico): c = {c:g} kPa, φ = {phi_g:g}°, "
        f"γ = {gamma:g} kN/m³.",
        f"Sobrecarga de tapada al nivel de fundación: q = γ·Df = {gamma:g}·{base.Df:g} "
        f"= {q_sobrecarga:.1f} kPa.",
        "Dimensiones efectivas de Meyerhof (por la excentricidad de la resultante, "
        "paso previo §4): B' = B − 2·|e_y|, L' = L − 2·|e_x| → "
        f"B' = {base.B:g} − 2·{abs(esf.e_y):.4f} = {B_prima:.3f} m; "
        f"L' = {base.L:g} − 2·{abs(esf.e_x):.4f} = {L_prima:.3f} m "
        f"(ancho efectivo = menor: B' = {B_ef:.3f} m, L' = {L_ef:.3f} m).",
        "Factores de capacidad de carga (Vesić): "
        "Nq = e^{π·tanφ}·tan²(45+φ/2); Nc = (Nq−1)/tanφ; Nγ = 2·(Nq+1)·tanφ → "
        f"Nq = {Nq:.2f}, Nc = {Nc:.2f}, Nγ = {Ng:.2f}."
        + (" (φ = 0: Nc = π+2 = 5.14, Nq = 1, Nγ = 0.)" if phi_g <= 0 else ""),
        "Factores de forma (Vesić), con r = B'/L' = "
        f"{r:.3f}: sc = 1 + (Nq/Nc)·r = {sc:.3f}; sq = 1 + r·tanφ = {sq:.3f}; "
        f"sγ = max(1 − 0.4·r; 0.6) = {sg:.3f}.",
        f"Factores de profundidad (Hansen/Vesić), con k = Df/B = {ratio:.3f} "
        f"(B = {B_real:g} m, ancho real de la base)"
        + (" (>1: se usa k = atan(Df/B))" if ratio > 1.0 else "")
        + f": dc = 1 + 0.4·k = {dc:.3f}; "
        f"dq = 1 + 2·tanφ·(1−sinφ)²·k = {dq:.3f}; dγ = 1.",
        (
            f"Factores de inclinación (Vesić) por la carga horizontal "
            f"H = √(Vx²+Vy²) = {H:.2f} kN (cortes de la combinación): "
            f"ic = {ic:.3f}, iq = {iq:.3f}, iγ = {ig:.3f}."
            if H > 1e-12 else
            "Sin carga horizontal (H = 0): factores de inclinación ic = iq = iγ = 1."
        ),
        "Ecuación general de capacidad de carga: "
        "q_ult = c·Nc·sc·dc·ic + q·Nq·sq·dq·iq + 0.5·γ·B'·Nγ·sγ·dγ·iγ",
        f"    término de cohesión: {c:g}·{Nc:.2f}·{sc:.3f}·{dc:.3f}·{ic:.3f} "
        f"= {term_c:.1f} kPa",
        f"    término de sobrecarga: {q_sobrecarga:.1f}·{Nq:.2f}·{sq:.3f}·{dq:.3f}·{iq:.3f} "
        f"= {term_q:.1f} kPa",
        f"    término de peso propio del suelo: 0.5·{gamma:g}·{B_ef:.3f}·{Ng:.2f}·"
        f"{sg:.3f}·1·{ig:.3f} = {term_g:.1f} kPa",
        f"    q_ult = {term_c:.1f} + {term_q:.1f} + {term_g:.1f} = {q_ult:.1f} kPa",
        f"Capacidad admisible: q_adm = q_ult/FS = {q_ult:.1f}/"
        f"{factores_proy.fs_capacidad_portante:g} = {q_adm:.1f} kPa "
        f"(FS = {factores_proy.fs_capacidad_portante:g}, factor de seguridad "
        "geotécnico adoptado por el proyecto).",
    ]
    return ResultadoCapacidad(
        q_ult=q_ult,
        q_adm=q_adm,
        B_ef=B_ef,
        L_ef=L_ef,
        factores={
            "Nc": Nc, "Nq": Nq, "Ng": Ng,
            "sc": sc, "sq": sq, "sg": sg,
            "dc": dc, "dq": dq, "dg": dg,
            "ic": ic, "iq": iq, "ig": ig,
        },
        detalle=detalle,
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# A.2 — Capacidad portante (verificación)
# ---------------------------------------------------------------------------
def verif_capacidad_portante(
    esf: EsfuerzosFundacion,
    base: Base,
    suelo: Suelo,
    presiones: PresionesContacto,
    factores_proy: FactoresProyecto | None = None,
) -> Verificacion:
    """A.2 — Verifica σ_max ≤ q_adm.

    - Modo DIRECTO: q_adm es dato del estudio geotécnico.
    - Modo CÁLCULO: q_adm = q_ult/FS por la ecuación general de capacidad.
    """
    factores_proy = factores_proy or FactoresProyecto()

    if suelo.modo is ModoPortante.DIRECTO:
        q_adm = suelo.q_adm  # kPa
        detalle = f"q_adm (dato de estudio geotécnico) = {q_adm:.1f} kPa"
        pasos = [
            f"Capacidad admisible del suelo: q_adm = {q_adm:.1f} kPa, "
            "ingresada como dato directo del estudio geotécnico (modo DIRECTO; "
            "no se aplica la ecuación de capacidad de carga).",
        ]
    else:
        rc = capacidad_carga_ultima(esf, base, suelo, factores_proy)
        q_adm = rc.q_adm
        detalle = rc.detalle
        pasos = list(rc.pasos or [])

    pasos.append(
        f"Presión máxima de contacto (A.1, distribución de presiones de servicio): "
        f"σ_max = {presiones.sigma_max:.1f} kPa.",
    )
    pasos.append(
        f"Verificación: σ_max = {presiones.sigma_max:.1f} kPa "
        f"{'≤' if presiones.sigma_max <= q_adm else '>'} q_adm = {q_adm:.1f} kPa "
        f"→ {'VERIFICA' if presiones.sigma_max <= q_adm else 'NO VERIFICA'}.",
    )
    return Verificacion(
        nombre="A.2 Capacidad portante (σ_max ≤ q_adm)",
        demanda=presiones.sigma_max,
        capacidad=q_adm,
        unidad="kPa",
        referencia=ref("capacidad_portante") if suelo.modo is ModoPortante.CALCULO
        else ref("presion_suelo_servicio"),
        detalle=detalle,
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# A.3 — Vuelco
# ---------------------------------------------------------------------------
def verif_vuelco(
    esf: EsfuerzosFundacion,
    base: Base,
    factores_proy: FactoresProyecto | None = None,
) -> Verificacion:
    """A.3 — FS al vuelco = M_estabilizante / M_volcador ≥ FS_vuelco.

    Con excentricidades: FS_dir = (dim/2) / e_dir. Se toma la dirección más
    desfavorable (mayor e/(dim/2)). Convención demanda≤capacidad:
    demanda = FS requerido, capacidad = FS obtenido.
    """
    factores_proy = factores_proy or FactoresProyecto()

    # FS por dirección (infinito si no hay excentricidad en esa dirección).
    fs_x = (base.L / 2.0) / abs(esf.e_x) if esf.e_x != 0 else math.inf
    fs_y = (base.B / 2.0) / abs(esf.e_y) if esf.e_y != 0 else math.inf
    fs_obtenido = min(fs_x, fs_y)

    detalle = (
        f"e_x={esf.e_x:.4f} m (L/2={base.L/2:.3f}) -> FS_x={fs_x:.2f}; "
        f"e_y={esf.e_y:.4f} m (B/2={base.B/2:.3f}) -> FS_y={fs_y:.2f}; "
        f"FS_min={fs_obtenido:.2f} ≥ {factores_proy.fs_vuelco:g}"
    )

    def _fmt_fs(fs: float) -> str:
        return "∞ (sin excentricidad)" if math.isinf(fs) else f"{fs:.2f}"

    pasos = [
        "Excentricidades de la resultante en el plano de fundación (paso previo "
        f"§4): e_x = {esf.e_x:.4f} m, e_y = {esf.e_y:.4f} m.",
        "El FS al vuelco expresado con excentricidades: "
        "FS = M_estabilizante/M_volcador = (N_total·dim/2)/(N_total·e) = (dim/2)/e "
        "en cada dirección (el momento estabilizante es el del peso total respecto "
        "del borde de giro; el volcador, el de la excentricidad de la resultante).",
        f"Dirección x: FS_x = (L/2)/|e_x| = {base.L/2:.3f}/{abs(esf.e_x):.4f} "
        f"= {_fmt_fs(fs_x)}." if esf.e_x != 0 else
        "Dirección x: e_x = 0 → sin momento volcador, FS_x = ∞.",
        f"Dirección y: FS_y = (B/2)/|e_y| = {base.B/2:.3f}/{abs(esf.e_y):.4f} "
        f"= {_fmt_fs(fs_y)}." if esf.e_y != 0 else
        "Dirección y: e_y = 0 → sin momento volcador, FS_y = ∞.",
        f"Gobierna la dirección más desfavorable: FS_min = {_fmt_fs(fs_obtenido)} "
        f"{'≥' if fs_obtenido >= factores_proy.fs_vuelco else '<'} "
        f"FS_requerido = {factores_proy.fs_vuelco:g} → "
        f"{'VERIFICA' if fs_obtenido >= factores_proy.fs_vuelco else 'NO VERIFICA'}.",
    ]
    return Verificacion(
        nombre="A.3 Vuelco",
        demanda=factores_proy.fs_vuelco,
        capacidad=fs_obtenido,
        unidad="(FS)",
        referencia=ref("vuelco"),
        detalle=detalle,
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# A.4 — Deslizamiento
# ---------------------------------------------------------------------------
def verif_deslizamiento(
    esf: EsfuerzosFundacion,
    base: Base,
    suelo: Suelo,
    presiones: PresionesContacto,
    factores_proy: FactoresProyecto | None = None,
) -> Verificacion:
    """A.4 — FS al deslizamiento = (N·tanδ + c_a·A) / H ≥ FS_deslizamiento.

    Empuje pasivo no incluido (del lado de la seguridad). Se usa el área en
    contacto (área comprimida) para la adherencia.
    """
    factores_proy = factores_proy or FactoresProyecto()

    H = esf.V_resultante
    delta = math.radians(suelo.delta if suelo.delta is not None else 0.0)
    A_contacto = presiones.area_comprimida
    resistencia = esf.N_total * math.tan(delta) + suelo.adherencia * A_contacto

    if H <= 1e-12:
        fs_obtenido = math.inf
        detalle = "H = 0 (sin corte): no hay demanda de deslizamiento."
        pasos = [
            "Carga horizontal H = √(Vx²+Vy²) = 0 (la combinación no tiene cortes): "
            "no hay demanda de deslizamiento, FS = ∞.",
        ]
    else:
        fs_obtenido = resistencia / H
        detalle = (
            f"H=√(Vx²+Vy²)={H:.2f} kN; "
            f"R = N·tanδ + c_a·A = {esf.N_total:.1f}·tan({suelo.delta or 0:g}°) "
            f"+ {suelo.adherencia:g}·{A_contacto:.3f} = {resistencia:.2f} kN; "
            f"FS={fs_obtenido:.2f} ≥ {factores_proy.fs_deslizamiento:g}"
        )
        pasos = [
            f"Carga horizontal actuante (cortes de la combinación): "
            f"H = √(Vx²+Vy²) = √({esf.Vx:.2f}² + {esf.Vy:.2f}²) = {H:.2f} kN.",
            *(["ATENCIÓN: no se informó el ángulo de fricción base-suelo δ; se adopta δ = 0° "
               "(sin fricción, solo adherencia). Cargar δ (habitual 2/3·φ) para no "
               "subestimar la resistencia al deslizamiento."] if suelo.delta is None else []),
            f"Fricción base-suelo: δ = {suelo.delta if suelo.delta is not None else 0:g}° "
            f"(dato del suelo); adherencia c_a = {suelo.adherencia:g} kPa.",
            f"Área en contacto (área comprimida de la distribución de presiones A.1): "
            f"A = {A_contacto:.3f} m².",
            "Resistencia al deslizamiento: R = N_total·tanδ + c_a·A = "
            f"{esf.N_total:.1f}·tan({suelo.delta or 0:g}°) + "
            f"{suelo.adherencia:g}·{A_contacto:.3f} = {resistencia:.2f} kN "
            "(N_total del paso previo §4; el empuje pasivo del suelo lateral NO se "
            "incluye, del lado de la seguridad).",
            f"FS = R/H = {resistencia:.2f}/{H:.2f} = {fs_obtenido:.2f} "
            f"{'≥' if fs_obtenido >= factores_proy.fs_deslizamiento else '<'} "
            f"FS_requerido = {factores_proy.fs_deslizamiento:g} → "
            f"{'VERIFICA' if fs_obtenido >= factores_proy.fs_deslizamiento else 'NO VERIFICA'}.",
        ]

    return Verificacion(
        nombre="A.4 Deslizamiento",
        demanda=factores_proy.fs_deslizamiento,
        capacidad=fs_obtenido,
        unidad="(FS)",
        referencia=ref("deslizamiento"),
        detalle=detalle,
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# A.6 — Despegue (límite)
# ---------------------------------------------------------------------------
def verif_despegue(
    esf: EsfuerzosFundacion,
    base: Base,
    criterio: str = "sin_despegue",
) -> Verificacion:
    """A.6 — Límite de despegue.

    criterio="sin_despegue" (regla del tercio medio): la resultante debe caer
    dentro del kern -> 6·|e_x|/L + 6·|e_y|/B ≤ 1. Convención demanda≤capacidad:
    demanda = índice de kern, capacidad = 1.0.
    """
    if criterio != "sin_despegue":
        raise ValueError(f"Criterio de despegue no soportado: {criterio!r}")

    indice_kern = 6.0 * abs(esf.e_x) / base.L + 6.0 * abs(esf.e_y) / base.B
    detalle = (
        f"6·|e_x|/L + 6·|e_y|/B = "
        f"6·{abs(esf.e_x):.4f}/{base.L:g} + 6·{abs(esf.e_y):.4f}/{base.B:g} "
        f"= {indice_kern:.3f} ≤ 1.0 (resultante en el tercio medio)"
    )
    pasos = [
        "Criterio: la resultante debe caer dentro del núcleo central (kern) de la "
        "base — el rombo de vértices (±L/6, 0) y (0, ±B/6) — para que toda la base "
        "comprima (regla del tercio medio, sin despegue).",
        "Excentricidades de la resultante (paso previo §4): "
        f"e_x = {esf.e_x:.4f} m, e_y = {esf.e_y:.4f} m.",
        "Índice de kern: 6·|e_x|/L + 6·|e_y|/B = "
        f"6·{abs(esf.e_x):.4f}/{base.L:g} + 6·{abs(esf.e_y):.4f}/{base.B:g} "
        f"= {indice_kern:.3f}.",
        f"Verificación: {indice_kern:.3f} {'≤' if indice_kern <= 1.0 else '>'} 1.0 → "
        + ("la resultante cae dentro del tercio medio, no hay despegue. VERIFICA."
           if indice_kern <= 1.0 else
           "la resultante cae fuera del tercio medio: parte de la base se "
           "despega. NO VERIFICA."),
    ]
    return Verificacion(
        nombre="A.6 Despegue (tercio medio)",
        demanda=indice_kern,
        capacidad=1.0,
        unidad="(índice kern)",
        referencia=ref("despegue_limite"),
        detalle=detalle,
        pasos=pasos,
    )


# ---------------------------------------------------------------------------
# A.5 — Asentamientos
# ---------------------------------------------------------------------------
def _I_esquina(m: float) -> float:
    """Coeficiente de influencia elástico en la ESQUINA de un área rectangular
    flexible uniformemente cargada, m = L/B (B = lado corto), solución de
    Boussinesq/Schleicher: w_esquina = q·B·(1-ν²)/Es · I_esquina(m).

    I_esquina = (1/π)·[asinh(m) + m·asinh(1/m)]

    Para m = 1: I_esquina = 0,561 (la esquina de un cuadrado flexible asienta la
    mitad que su centro, 0,561 vs 1,122; Poulos & Davis, 1974)."""
    return (math.asinh(m) + m * math.asinh(1.0 / m)) / math.pi


def _Ip_centro(m: float) -> float:
    """Coeficiente de influencia elástico en el CENTRO de un área rectangular
    flexible B×L uniformemente cargada: w_centro = q·B·(1-ν²)/Es · Ip(m).

    Se obtiene por superposición de 4 rectángulos (B/2)×(L/2) que comparten el
    centro como esquina común: w_centro = 4·q·(B/2)·(1-ν²)/Es · I_esquina(m),
    es decir Ip(m) = 2·I_esquina(m).

    Para m = 1: Ip = 1,122 (valor de tabla usual para el centro de un cuadrado
    flexible; Poulos & Davis, 1974)."""
    return 2.0 * _I_esquina(m)


def asentamiento_inmediato(esf: EsfuerzosFundacion, base: Base, suelo: Suelo) -> float | None:
    """A.5 — Asentamiento inmediato (elástico) [m], o None si no hay Es.

    Si en el CENTRO de un área rectangular flexible B×L:

        Si = Ip(m) · q · B · (1-ν²) / Es          (m = L/B, B = lado corto)

    con Ip(m) = `_Ip_centro(m)` (1,122 para una base cuadrada).

    Con q = N_total/área (presión bruta promedio; no se resta el peso del
    suelo excavado, simplificación conservadora). No se aplica corrección de
    rigidez (Bowles sugiere ~0.93 para bases rígidas) ni de empotramiento
    (Fox): ambas reducirían el asentamiento, así que omitirlas es del LADO
    CONSERVADOR (sobreestima el asentamiento).

    Referencia: Poulos & Davis (1974); Bowles; Das. Verificado por integración
    numérica de Boussinesq (cuadrado: 1,122·q·B·(1-ν²)/Es; rectángulo 2:1:
    1,532·q·B·(1-ν²)/Es); ver `normativa.ref("asentamiento_inmediato")`.
    """
    Si, _pasos = _inmediato_con_pasos(esf, base, suelo)
    return Si


def _inmediato_con_pasos(
    esf: EsfuerzosFundacion, base: Base, suelo: Suelo,
) -> tuple[float | None, list[str]]:
    """Asentamiento inmediato + desarrollo paso a paso (ver docstring de
    `asentamiento_inmediato`)."""
    if suelo.Es is None:
        return None, []
    L, B, A = base.L, base.B, base.area
    q = esf.N_total / A                      # kPa
    m = max(L, B) / min(L, B)
    Ip = _Ip_centro(m)
    Si_kPa_m_per_MPa = Ip * q * min(L, B) * (1.0 - suelo.nu ** 2)  # kPa·m
    Es_kPa = suelo.Es * 1000.0                # MPa -> kPa
    Si = Si_kPa_m_per_MPa / Es_kPa            # m
    pasos = [
        "— Asentamiento inmediato (elástico, Poulos & Davis / Bowles) —",
        f"Presión media de contacto: q = N_total/A = {esf.N_total:.1f}/{A:.3f} "
        f"= {q:.1f} kPa (N_total del paso previo §4; presión bruta, no se "
        "descuenta el suelo excavado — simplificación conservadora).",
        f"Relación de lados: m = L/B = {max(L, B):g}/{min(L, B):g} = {m:.3f}; "
        f"factor de influencia elástico en el centro de un área flexible "
        f"(Boussinesq/Schleicher, 4 esquinas de (B/2)×(L/2)): Ip(m) = {Ip:.4f}.",
        "Asentamiento en el CENTRO del área cargada: Si = Ip·q·B·(1−ν²)/Es → "
        f"Si = {Ip:.4f}·{q:.1f}·{min(L, B):g}·(1−{suelo.nu:g}²)/{Es_kPa:.0f} "
        f"= {Si*1000:.1f} mm "
        f"(Es = {suelo.Es:g} MPa = {Es_kPa:.0f} kPa, ν = {suelo.nu:g}, datos "
        "del suelo; sin correcciones de rigidez ni de empotramiento — ambas "
        "reducirían el asentamiento, omitirlas es conservador).",
    ]
    return Si, pasos


def asentamiento_consolidacion(esf: EsfuerzosFundacion, base: Base, suelo: Suelo) -> float | None:
    """A.5 — Asentamiento por consolidación primaria [m], o None si faltan
    Cc, e0 o H_compresible.

    Suelo normalmente consolidado (NC); incremento de tensión Δσ al centro
    del estrato compresible por el método simplificado 2:1 (aproximación
    práctica estándar, Das/Bowles); tensión efectiva de tapada σ'0 sin
    considerar nivel freático (simplificación: confirmar si hay agua subterránea
    relevante en el proyecto real).

        z = H_compresible / 2                      (bajo el plano de fundación)
        Δσ = q·B·L / [(B+z)·(L+z)]
        σ'0 = γ · (Df + z)
        Sc = Cc·H_compresible/(1+e0) · log10((σ'0+Δσ)/σ'0)
    """
    Sc, _pasos = _consolidacion_con_pasos(esf, base, suelo)
    return Sc


def _consolidacion_con_pasos(
    esf: EsfuerzosFundacion, base: Base, suelo: Suelo,
) -> tuple[float | None, list[str]]:
    """Asentamiento por consolidación + desarrollo paso a paso (ver docstring
    de `asentamiento_consolidacion`)."""
    if suelo.Cc is None or suelo.e0 is None or suelo.H_compresible is None:
        return None, []
    L, B, Df = base.L, base.B, base.Df
    H = suelo.H_compresible
    q = esf.N_total / base.area              # kPa
    z = H / 2.0
    delta_sigma = q * B * L / ((B + z) * (L + z))
    sigma_0 = suelo.peso_especifico * (Df + z)
    if sigma_0 <= 0:
        raise ValueError("σ'0 debe ser > 0 para calcular el asentamiento por consolidación.")
    Sc = suelo.Cc * H / (1.0 + suelo.e0) * math.log10((sigma_0 + delta_sigma) / sigma_0)
    pasos = [
        "— Asentamiento por consolidación primaria (suelo NC, Das/Bowles) —",
        f"Presión media de contacto: q = N_total/A = {esf.N_total:.1f}/{base.area:.3f} "
        f"= {q:.1f} kPa.",
        f"Punto de cálculo: centro del estrato compresible, z = H/2 = "
        f"{H:g}/2 = {z:.2f} m bajo el plano de fundación "
        f"(H = {H:g} m, espesor del estrato compresible, dato del suelo).",
        "Incremento de tensión por el método 2:1: Δσ = q·B·L/[(B+z)·(L+z)] = "
        f"{q:.1f}·{B:g}·{L:g}/[({B:g}+{z:.2f})·({L:g}+{z:.2f})] "
        f"= {delta_sigma:.1f} kPa.",
        "Tensión efectiva de tapada (sin nivel freático — confirmar si hay agua "
        f"subterránea relevante): σ'0 = γ·(Df+z) = {suelo.peso_especifico:g}·"
        f"({Df:g}+{z:.2f}) = {sigma_0:.1f} kPa.",
        "Sc = [Cc·H/(1+e0)]·log10[(σ'0+Δσ)/σ'0] = "
        f"[{suelo.Cc:g}·{H:g}/(1+{suelo.e0:g})]·"
        f"log10[({sigma_0:.1f}+{delta_sigma:.1f})/{sigma_0:.1f}] = {Sc*1000:.1f} mm "
        f"(Cc = {suelo.Cc:g}, e0 = {suelo.e0:g}, datos del suelo).",
    ]
    return Sc, pasos


def verif_asentamiento_total(
    esf: EsfuerzosFundacion,
    base: Base,
    suelo: Suelo,
    factores: FactoresProyecto | None = None,
) -> Verificacion | None:
    """A.5 — S_total = Si + Sc ≤ asentamiento_admisible (configurable).

    Devuelve None si no hay datos suficientes para ningún componente (no se
    fuerza a completar parámetros de compresibilidad si no se dispone de ellos).
    """
    factores = factores or FactoresProyecto()
    Si, pasos_si = _inmediato_con_pasos(esf, base, suelo)
    Sc, pasos_sc = _consolidacion_con_pasos(esf, base, suelo)
    if Si is None and Sc is None:
        return None

    total = (Si or 0.0) + (Sc or 0.0)
    partes = []
    if Si is not None:
        partes.append(f"Si (inmediato) = {Si*1000:.1f} mm")
    if Sc is not None:
        partes.append(f"Sc (consolidación) = {Sc*1000:.1f} mm")
    detalle = (
        "; ".join(partes)
        + f" -> S_total = {total*1000:.1f} mm ≤ {factores.asentamiento_admisible*1000:.0f} mm "
        "[límite de referencia, ajustar según criterio de proyecto]"
    )
    pasos = pasos_si + pasos_sc
    if Si is None:
        pasos.append("Asentamiento inmediato: no evaluado (no se cargó Es).")
    if Sc is None:
        pasos.append("Consolidación: no evaluada (faltan Cc, e0 o H del estrato).")
    pasos.append(
        "Asentamiento total: S_total = Si + Sc = "
        f"{(Si or 0.0)*1000:.1f} + {(Sc or 0.0)*1000:.1f} = {total*1000:.1f} mm.",
    )
    pasos.append(
        f"Verificación: S_total = {total*1000:.1f} mm "
        f"{'≤' if total <= factores.asentamiento_admisible else '>'} "
        f"S_adm = {factores.asentamiento_admisible*1000:.0f} mm → "
        f"{'VERIFICA' if total <= factores.asentamiento_admisible else 'NO VERIFICA'} "
        "(S_adm es un límite de referencia bibliográfico — Skempton & MacDonald, "
        "Sowers — y debe ajustarse al tipo de estructura del proyecto).",
    )

    return Verificacion(
        nombre="A.5 Asentamiento total",
        demanda=total,
        capacidad=factores.asentamiento_admisible,
        unidad="m",
        referencia=ref("asentamiento_limite"),
        detalle=detalle,
        pasos=pasos,
    )
