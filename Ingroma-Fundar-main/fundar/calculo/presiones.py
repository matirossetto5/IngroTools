"""
Distribución de presiones de contacto (§4 / A.1).

Casos:
  1. LINEAL: la resultante cae dentro del núcleo central (kern). Toda la base
     comprime; las presiones en las 4 esquinas se obtienen por superposición
     de flexión biaxial:  σ = N/A · (1 ± 6·e_x/L ± 6·e_y/B).
  2. DESPEGUE UNIAXIAL: una excentricidad fuera del kern y la otra ~nula.
     Fórmula cerrada de la cuña triangular (Bowles / Das):
         longitud comprimida = 3·(dim/2 − e);  σ_max = 2·N / (ancho · 3·(dim/2 − e))
  3. DESPEGUE BIAXIAL: ambas excentricidades relevantes con la resultante fuera
     del kern. No hay fórmula cerrada simple: se resuelve el plano de presiones
     σ(x,y)=a+b·x+c·y truncado en la zona traccionada (σ≥0), imponiendo
     equilibrio ∫σ=N, ∫σ·x=N·e_x, ∫σ·y=N·e_y  (método numérico, Bowles).

Kern de base rectangular: rombo de vértices (±L/6, 0) y (0, ±B/6).
Condición de NO despegue:  6·|e_x|/L + 6·|e_y|/B ≤ 1.

Convención: presión POSITIVA en compresión. El suelo no toma tracción.
Referencias: Bowles, *Foundation Analysis and Design*; Das, *Principles of
Foundation Engineering*.

# TODO: validar el caso biaxial contra un ejemplo resuelto de Bowles con
#       números (además del test de auto-consistencia de equilibrio).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from ..core.convencion import ESQUINAS, coordenadas_esquinas
from ..core.geometria import Base
from ..core.solicitaciones import EsfuerzosFundacion

# Tolerancia para considerar una excentricidad "nula" (caso uniaxial) [m].
_TOL_E = 1e-9


class CasoPresion(str, Enum):
    LINEAL = "lineal"
    DESPEGUE_UNIAXIAL = "despegue_uniaxial"
    DESPEGUE_BIAXIAL = "despegue_biaxial"


@dataclass
class PresionesContacto:
    """Resultado de la distribución de presiones bajo la base.

    sigma_esquinas: presión en las 4 esquinas [kPa] en el orden de ESQUINAS
        (None en las que quedaron despegadas / fuera del área comprimida).
    sigma_max, sigma_min: extremos de presión de contacto [kPa].
    area_comprimida: área efectiva en contacto [m²].
    hay_despegue: True si alguna zona se levanta.
    caso: LINEAL / DESPEGUE_UNIAXIAL / DESPEGUE_BIAXIAL.
    plano: coeficientes (a, b, c) del plano σ=a+b·x+c·y usado (solo biaxial).
    """

    caso: CasoPresion
    sigma_max: float
    sigma_min: float
    area_comprimida: float
    hay_despegue: bool
    sigma_esquinas: list[float | None] = field(default_factory=list)
    plano: tuple[float, float, float] | None = None


def esta_en_kern(e_x: float, e_y: float, base: Base) -> bool:
    """True si la resultante cae dentro del kern (no hay despegue)."""
    return (6.0 * abs(e_x) / base.L + 6.0 * abs(e_y) / base.B) <= 1.0 + 1e-12


def _presiones_lineales(esf: EsfuerzosFundacion, base: Base) -> PresionesContacto:
    N, A, L, B = esf.N_total, base.area, base.L, base.B
    sig = []
    for sx, sy in ESQUINAS:
        sig.append(N / A * (1.0 + 6.0 * esf.e_x * sx / L + 6.0 * esf.e_y * sy / B))
    return PresionesContacto(
        caso=CasoPresion.LINEAL,
        sigma_max=max(sig),
        sigma_min=min(sig),
        area_comprimida=A,
        hay_despegue=False,
        sigma_esquinas=list(sig),
    )


def _despegue_uniaxial(esf: EsfuerzosFundacion, base: Base) -> PresionesContacto:
    """Cuña triangular cuando solo una excentricidad excede el kern."""
    N = esf.N_total
    if abs(esf.e_y) <= _TOL_E:          # excentricidad en x (dirección L)
        dim, ancho, e = base.L, base.B, abs(esf.e_x)
    else:                                # excentricidad en y (dirección B)
        dim, ancho, e = base.B, base.L, abs(esf.e_y)

    largo_comp = 3.0 * (dim / 2.0 - e)   # longitud de la cuña en contacto
    if largo_comp <= 0:
        raise ValueError(
            "La resultante cae fuera de la base: no hay área de contacto posible."
        )
    sigma_max = 2.0 * N / (ancho * largo_comp)
    area_comp = ancho * largo_comp
    return PresionesContacto(
        caso=CasoPresion.DESPEGUE_UNIAXIAL,
        sigma_max=sigma_max,
        sigma_min=0.0,
        area_comprimida=area_comp,
        hay_despegue=True,
        sigma_esquinas=[None, None, None, None],
    )


def _integrar_plano(a, b, c, xc, yc, dA):
    """Integra el plano σ=a+b·x+c·y truncado a σ≥0 sobre la grilla de celdas.

    Devuelve (F, Mx_res, My_res) = (∫σ, ∫σ·x, ∫σ·y) sobre la zona comprimida.
    """
    sig = a + b * xc + c * yc
    sig = np.where(sig > 0.0, sig, 0.0)
    F = sig.sum() * dA
    Mx_res = (sig * xc).sum() * dA   # ∫σ·x  -> asociado a e_x
    My_res = (sig * yc).sum() * dA   # ∫σ·y  -> asociado a e_y
    return F, Mx_res, My_res


def _despegue_biaxial(
    esf: EsfuerzosFundacion, base: Base, n_grilla: int = 220
) -> PresionesContacto:
    """Resuelve el plano de presiones con despegue parcial biaxial (numérico).

    Impone equilibrio:  ∫σ = N,  ∫σ·x = N·e_x,  ∫σ·y = N·e_y  sobre la zona
    comprimida (σ≥0), mediante Newton con Jacobiano numérico. Método general
    de Bowles para bases rectangulares con resultante fuera del kern.

    Levanta ValueError cuando no existe una distribución de presión de
    contacto de equilibrio: la resultante cae fuera de la planta de la base
    (|e_x| ≥ L/2 o |e_y| ≥ B/2, la base vuelca) o el solver no alcanza el
    equilibrio (resultante en el límite de la base). Esto evita devolver un
    plano divergente con presiones no físicas (σ del orden de 10¹⁵ kPa) que
    contaminaría los momentos/cortes aguas abajo. El caso de vuelco se detecta
    y reporta antes en el pipeline (ver `estructural.resultante_dentro_de_base`
    y `verif_estabilidad_vuelco`); este chequeo es la última red de seguridad
    para cualquier llamador.
    """
    N, L, B, A = esf.N_total, base.L, base.B, base.area
    if abs(esf.e_x) >= L / 2.0 or abs(esf.e_y) >= B / 2.0:
        raise ValueError(
            f"Resultante fuera de la planta de la base (e_x={esf.e_x:.3f} m, "
            f"e_y={esf.e_y:.3f} m; L/2={L / 2.0:.3f} m, B/2={B / 2.0:.3f} m): "
            "la base vuelca, no existe distribución de presión de contacto de "
            "equilibrio."
        )
    objetivo = np.array([N, N * esf.e_x, N * esf.e_y])

    # Grilla de celdas (centros) sobre la planta de la base.
    xs = np.linspace(-L / 2, L / 2, n_grilla, endpoint=False) + L / (2 * n_grilla)
    ys = np.linspace(-B / 2, B / 2, n_grilla, endpoint=False) + B / (2 * n_grilla)
    XC, YC = np.meshgrid(xs, ys, indexing="ij")
    xc, yc = XC.ravel(), YC.ravel()
    dA = (L / n_grilla) * (B / n_grilla)

    def residuo(p):
        F, Mx, My = _integrar_plano(p[0], p[1], p[2], xc, yc, dA)
        return np.array([F, Mx, My]) - objetivo

    # Semilla: solución lineal (válida como punto de partida aunque haya despegue).
    p = np.array([
        N / A,
        N / A * 12.0 * esf.e_x / L**2,
        N / A * 12.0 * esf.e_y / B**2,
    ], dtype=float)

    tol_conv = 1e-6 * max(abs(N), 1.0)
    for _ in range(100):
        R = residuo(p)
        if np.linalg.norm(R) <= tol_conv:
            break
        # Jacobiano numérico (3x3).
        J = np.zeros((3, 3))
        for j in range(3):
            dp = np.zeros(3)
            step = 1e-6 * (abs(p[j]) + 1.0)
            dp[j] = step
            J[:, j] = (residuo(p + dp) - R) / step
        try:
            delta = np.linalg.solve(J, -R)
        except np.linalg.LinAlgError:
            break
        # Amortiguamiento simple para robustez.
        p = p + 0.8 * delta

    # Chequeo de convergencia autoritativo: si el equilibrio no se satisface,
    # el plano hallado no representa una presión de contacto física (Newton
    # divergió). Antes esto devolvía silenciosamente un plano con σ ~ 10¹⁵ kPa.
    if np.linalg.norm(residuo(p)) > tol_conv:
        raise ValueError(
            "El solver de despegue biaxial no alcanzó el equilibrio "
            f"(e_x={esf.e_x:.3f} m, e_y={esf.e_y:.3f} m): no existe una "
            "distribución de presión de contacto válida (posible vuelco de la "
            "base bajo esta combinación, o resultante en el límite de la base)."
        )

    a, b, c = p
    sig = a + b * xc + c * yc
    comp = sig > 0.0
    sigma_max = float(sig[comp].max()) if comp.any() else 0.0
    area_comp = float(comp.sum()) * dA

    return PresionesContacto(
        caso=CasoPresion.DESPEGUE_BIAXIAL,
        sigma_max=sigma_max,
        sigma_min=0.0,
        area_comprimida=area_comp,
        hay_despegue=True,
        sigma_esquinas=[None, None, None, None],
        plano=(float(a), float(b), float(c)),
    )


def pasos_presiones(
    esf: EsfuerzosFundacion, base: Base, pres: PresionesContacto,
) -> list[str]:
    """Desarrollo paso a paso de la distribución de presiones A.1 (memoria)."""
    N, A, L, B = esf.N_total, base.area, base.L, base.B
    indice = 6.0 * abs(esf.e_x) / L + 6.0 * abs(esf.e_y) / B
    pasos = [
        "— A.1: distribución de presiones de contacto —",
        f"Posición de la resultante respecto del kern: 6·|e_x|/L + 6·|e_y|/B = "
        f"6·{abs(esf.e_x):.4f}/{L:g} + 6·{abs(esf.e_y):.4f}/{B:g} = {indice:.3f} "
        f"{'≤ 1 → resultante dentro del núcleo central' if indice <= 1.0 + 1e-12 else '> 1 → resultante fuera del núcleo central'}.",
    ]
    if pres.caso is CasoPresion.LINEAL:
        pasos += [
            "Toda la base comprime → distribución LINEAL por flexión compuesta "
            "biaxial: σ = N/A·(1 ± 6·e_x/L ± 6·e_y/B).",
            f"σ_max = {N:.1f}/{A:.3f}·(1 + 6·{abs(esf.e_x):.4f}/{L:g} + "
            f"6·{abs(esf.e_y):.4f}/{B:g}) = {pres.sigma_max:.1f} kPa; "
            f"σ_min = {pres.sigma_min:.1f} kPa.",
        ]
    elif pres.caso is CasoPresion.DESPEGUE_UNIAXIAL:
        if abs(esf.e_y) <= _TOL_E:
            dim, ancho, e, etq = L, B, abs(esf.e_x), "e_x"
        else:
            dim, ancho, e, etq = B, L, abs(esf.e_y), "e_y"
        largo_comp = 3.0 * (dim / 2.0 - e)
        pasos += [
            f"Resultante fuera del kern con una sola excentricidad ({etq} = "
            f"{e:.4f} m) → DESPEGUE UNIAXIAL, cuña triangular de presiones "
            "(Bowles/Das): el suelo no toma tracción.",
            f"Longitud comprimida: 3·(dim/2 − e) = 3·({dim:g}/2 − {e:.4f}) "
            f"= {largo_comp:.3f} m; área comprimida = {pres.area_comprimida:.3f} m².",
            f"σ_max = 2·N/(ancho·long. comprimida) = 2·{N:.1f}/({ancho:g}·"
            f"{largo_comp:.3f}) = {pres.sigma_max:.1f} kPa (σ_min = 0, borde "
            "despegado).",
        ]
    else:
        a, b, c = pres.plano if pres.plano else (0.0, 0.0, 0.0)
        pasos += [
            "Resultante fuera del kern con ambas excentricidades relevantes → "
            "DESPEGUE BIAXIAL. No hay fórmula cerrada: se resuelve numéricamente "
            "el plano de presiones σ(x,y) = a + b·x + c·y truncado a σ ≥ 0 "
            "(el suelo no toma tracción), imponiendo equilibrio "
            "∫σ = N, ∫σ·x = N·e_x, ∫σ·y = N·e_y (método de Bowles).",
            f"Plano resultante: a = {a:.2f}, b = {b:.2f}, c = {c:.2f} → "
            f"σ_max = {pres.sigma_max:.1f} kPa; área comprimida = "
            f"{pres.area_comprimida:.3f} m² (de {A:.3f} m² totales).",
        ]
    return pasos


def distribucion_presiones(esf: EsfuerzosFundacion, base: Base) -> PresionesContacto:
    """Distribución de presiones de contacto bajo la base (§4 / A.1).

    Selecciona automáticamente el caso: lineal (dentro del kern), despegue
    uniaxial (una excentricidad fuera) o despegue biaxial (ambas).
    """
    if esta_en_kern(esf.e_x, esf.e_y, base):
        return _presiones_lineales(esf, base)

    # Fuera del kern: ¿uniaxial o biaxial?
    if abs(esf.e_x) <= _TOL_E or abs(esf.e_y) <= _TOL_E:
        return _despegue_uniaxial(esf, base)

    return _despegue_biaxial(esf, base)
