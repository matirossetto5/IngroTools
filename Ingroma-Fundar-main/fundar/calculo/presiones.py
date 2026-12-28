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
     equilibrio ∫σ=N, ∫σ·x=N·e_x, ∫σ·y=N·e_y  (`contacto.resolver_plano`).

Kern de base rectangular: rombo de vértices (±L/6, 0) y (0, ±B/6).
Condición de NO despegue:  6·|e_x|/L + 6·|e_y|/B ≤ 1.

Convención: presión POSITIVA en compresión. El suelo no toma tracción.
Referencias: Bowles, *Foundation Analysis and Design*; Das, *Principles of
Foundation Engineering*.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..core.convencion import ESQUINAS
from ..core.geometria import Base
from ..core.solicitaciones import EsfuerzosFundacion
from .contacto import CampoPresion, resolver_plano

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


def _despegue_biaxial(esf: EsfuerzosFundacion, base: Base) -> PresionesContacto:
    """Plano de presiones con despegue parcial en las dos direcciones
    (`contacto.resolver_plano`: equilibrio exacto sobre la zona comprimida).

    Lanza ValueError si la resultante cae fuera de la planta de la base (vuelca).
    """
    plano = resolver_plano(esf.N_total, esf.e_x, esf.e_y, base.L, base.B)
    campo = CampoPresion(*plano, base.L, base.B)
    return PresionesContacto(
        caso=CasoPresion.DESPEGUE_BIAXIAL,
        sigma_max=campo.sigma_max,
        sigma_min=0.0,
        area_comprimida=campo.area_contacto,
        hay_despegue=True,
        sigma_esquinas=[None, None, None, None],
        plano=plano,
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
