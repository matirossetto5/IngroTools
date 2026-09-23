"""
CIRSOC 303-2009, art. C.3.2.1 — Resistencia al corte de barras con almas
SIN perforaciones (C.3.2.2, almas perforadas, no aplica a este proyecto).

    Vn = Aw · Fv                                          (C.3.2.1-1)

Fv (tensión nominal de corte) según esbeltez del alma h/t:
    (a) h/t <= sqrt(kv·E/Fy)                : Fv = 0,60·Fy         (C.3.2.1-2)
    (b) sqrt(kv·E/Fy) < h/t <= 1,51·sqrt(kv·E/Fy)
                                             : Fv = 0,60·sqrt(kv·E·Fy)/(h/t)  (C.3.2.1-3)
    (c) h/t > 1,51·sqrt(kv·E/Fy)            : Fv = 0,904·kv·E/(h/t)²  (C.3.2.1-4)

kv (coeficiente de abolladura por corte) = 5,34 para almas SIN rigidizadores
transversales (art. C.3.2.1, caso 1) — el único caso de este proyecto: B.4.1
(rigidizador intermedio) fue descartado a propósito en Bloque 2, ver memoria
de decisiones (ninguna sección del catálogo del usuario lo tiene).

Unidades: en el reglamento E y Fy van en MPa, Fv en MPa, Aw en cm², dando Vn
en kN. Acá se usa el convenio de unidades del proyecto (E, Fy, Fv en
kN/cm², `dominio.py::Acero`): las fórmulas (a)/(b)/(c) son válidas TAL CUAL
en cualquier sistema de unidades consistente para E y Fy (los factores
0,60/0,904 son adimensionales; el término bajo la raíz en (b) tiene E y Fy
al mismo grado, y en (c) E aparece lineal — el factor de conversión
kN/cm²↔MPa se cancela exactamente), y con E, Fy, Fv en kN/cm² se obtiene
Vn = Aw[cm²]·Fv[kN/cm²] en kN directamente, sin el factor (10)⁻¹ que
aparece en el reglamento (ese factor es la conversión MPa→kN/cm²·10, ya
absorbida por trabajar todo en kN/cm² desde el principio).
"""

from __future__ import annotations
import math

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .geometria_seccion import _anchos_planos

KV_ALMA_NO_RIGIDIZADA = 5.34
PHI_V = 0.95


def altura_plana_alma(perfil: PerfilCZ) -> float:
    """h [cm]: altura de la parte plana del alma (B.1.1, excluye esquinas)."""
    return _anchos_planos(perfil)["alma"]


def tension_nominal_corte(perfil: PerfilCZ, kv: float = KV_ALMA_NO_RIGIDIZADA) -> float:
    """Fv [kN/cm²], art. C.3.2.1-2/3/4 según esbeltez h/t del alma."""
    E, Fy, t = perfil.acero.E, perfil.acero.Fy, perfil.t
    esbeltez = altura_plana_alma(perfil) / t
    limite1 = math.sqrt(kv * E / Fy)
    limite2 = 1.51 * limite1
    if esbeltez <= limite1:
        return 0.60 * Fy
    if esbeltez <= limite2:
        return 0.60 * math.sqrt(kv * E * Fy) / esbeltez
    return 0.904 * kv * E / esbeltez ** 2


def resistencia_nominal_corte(perfil: PerfilCZ, kv: float = KV_ALMA_NO_RIGIDIZADA) -> float:
    """Vn [kN], art. C.3.2.1-1 (Vn = Aw·Fv, Aw = h·t)."""
    h, t = altura_plana_alma(perfil), perfil.t
    Aw = h * t
    return Aw * tension_nominal_corte(perfil, kv)


def verificar_corte(
    perfil: PerfilCZ,
    Vu: float,
    plano: str = "MAYORADA",
    phi_v: float = PHI_V,
    kv: float = KV_ALMA_NO_RIGIDIZADA,
    nombre: str = "Corte",
) -> ResultadoVerificacion:
    """
    Verifica Vu <= φv·Vn (art. C.3.2.1). `Vu` es el corte requerido [kN]
    (típicamente `EnvolventeCorrea.gobernante_corte.V_max_abs`, ver
    `analisis_correa.py`), en valor absoluto.
    """
    Vn = resistencia_nominal_corte(perfil, kv)
    Vd = phi_v * Vn
    ratio = abs(Vu) / Vd if Vd > 0 else float("inf")
    h = altura_plana_alma(perfil)
    Fv = tension_nominal_corte(perfil, kv)
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.2.1",
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Vu),
        capacidad=Vd,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=f"h/t={h / perfil.t:.1f}; kv={kv}; Vn={Vn:.3f} kN; phi_v={phi_v}",
        formula="Vu ≤ φv·Vn",
        formula_tex=r"V_u \leq \phi_v V_n",
        pasos=[
            PasoCalculo("h", "Altura plana del alma", h, "cm", "CIRSOC 303 B.1.1", simbolo_tex="h"),
            PasoCalculo("h/t", "Esbeltez del alma", h / perfil.t, "-", simbolo_tex=r"\frac{h}{t}"),
            PasoCalculo("Fv", "Tensión nominal de corte", Fv, "kN/cm²", "CIRSOC 303 C.3.2.1-2/3/4",
                        simbolo_tex="F_v"),
            PasoCalculo("Vn", "Resistencia nominal a corte", Vn, "kN", "CIRSOC 303 C.3.2.1-1", simbolo_tex="V_n"),
            PasoCalculo("phi_v", "Factor de resistencia", phi_v, "-", simbolo_tex=r"\phi_v"),
        ],
    )
