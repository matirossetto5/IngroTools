"""
CIRSOC 303-2009, art. C.3.2.1 — Resistencia al corte de almas SIN perforaciones.

    Vn = Aw · Fv                                          (C.3.2.1-1)

Fv (tensión nominal de corte) según la esbeltez h/t:
    (a) h/t <= sqrt(kv·E/Fy)                : Fv = 0,60·Fy                   (C.3.2.1-2)
    (b) hasta 1,51·sqrt(kv·E/Fy)            : Fv = 0,60·sqrt(kv·E·Fy)/(h/t)  (C.3.2.1-3)
    (c) h/t > 1,51·sqrt(kv·E/Fy)            : Fv = 0,904·kv·E/(h/t)²         (C.3.2.1-4)

kv = 5,34: almas sin rigidizadores transversales (caso 1), el único de estas correas.

Unidades: con E, Fy y Fv en kN/cm² y Aw en cm², Vn sale directamente en kN (el factor
(10)⁻¹ del reglamento es la conversión desde MPa).

Con más de un perfil (sección armada o empalme) cada alma se calcula con SU espesor y
las resistencias se suman: dos chapas superpuestas abollan por separado, no como una
sola del doble de espesor.
"""

from __future__ import annotations

import math

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .geometria_seccion import altura_plana_alma, anchos_planos
from .seccion_calculo import SeccionCalculo

KV_ALMA_NO_RIGIDIZADA = 5.34
PHI_V = 0.95


def _Fv(esbeltez: float, E: float, Fy: float, kv: float) -> float:
    """Fv [kN/cm²], art. C.3.2.1-2/3/4, de una chapa de esbeltez `esbeltez`."""
    limite1 = math.sqrt(kv * E / Fy)
    if esbeltez <= limite1:
        return 0.60 * Fy
    if esbeltez <= 1.51 * limite1:
        return 0.60 * math.sqrt(kv * E * Fy) / esbeltez
    return 0.904 * kv * E / esbeltez ** 2


def tension_nominal_corte(perfil: PerfilCZ, kv: float = KV_ALMA_NO_RIGIDIZADA) -> float:
    """Fv [kN/cm²] del alma, según h/t."""
    return _Fv(altura_plana_alma(perfil) / perfil.t, perfil.acero.E, perfil.acero.Fy, kv)


def resistencia_nominal_corte(seccion: PerfilCZ | SeccionCalculo, kv: float = KV_ALMA_NO_RIGIDIZADA) -> float:
    """Vn [kN], art. C.3.2.1-1 (Aw = h·t), suma de todas las almas de la sección."""
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    return seccion.n_perfiles * altura_plana_alma(perfil) * perfil.t * tension_nominal_corte(perfil, kv)


def paso_n_perfiles(seccion: SeccionCalculo, que: str) -> list[PasoCalculo]:
    """Paso de memoria con la cantidad de chapas que suman resistencia (nada si es una sola)."""
    if seccion.n_perfiles == 1:
        return []
    return [PasoCalculo("n", f"Cantidad de {que} que resisten ({seccion.detalle_perfiles})",
                        seccion.n_perfiles, "-", simbolo_tex="n")]


def verificar_corte(
    seccion: PerfilCZ | SeccionCalculo,
    Vu: float,
    plano: str = "MAYORADA",
    phi_v: float = PHI_V,
    kv: float = KV_ALMA_NO_RIGIDIZADA,
    nombre: str = "Corte",
) -> ResultadoVerificacion:
    """Verifica Vu <= φv·Vn (art. C.3.2.1). `Vu`: corte requerido [kN]."""
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    Vn = resistencia_nominal_corte(seccion, kv)
    h = altura_plana_alma(perfil)
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.2.1", plano, Vu, phi_v * Vn, unidad="kN",
        notas=f"h/t={h / perfil.t:.1f}; kv={kv}; Vn={Vn:.3f} kN; phi_v={phi_v}",
        formula="Vu ≤ φv·Vn",
        formula_tex=r"V_u \leq \phi_v V_n",
        pasos=[
            PasoCalculo("h", "Altura plana del alma", h, "cm", "CIRSOC 303 B.1.1", simbolo_tex="h"),
            PasoCalculo("h/t", "Esbeltez del alma", h / perfil.t, "-", simbolo_tex=r"\frac{h}{t}"),
            PasoCalculo("Fv", "Tensión nominal de corte", tension_nominal_corte(perfil, kv), "kN/cm²",
                        "CIRSOC 303 C.3.2.1-2/3/4", simbolo_tex="F_v"),
            *paso_n_perfiles(seccion, "almas"),
            PasoCalculo("Vn", "Resistencia nominal a corte", Vn, "kN", "CIRSOC 303 C.3.2.1-1", simbolo_tex="V_n"),
            PasoCalculo("phi_v", "Factor de resistencia", phi_v, "-", simbolo_tex=r"\phi_v"),
        ],
    )


# ---------------------------------------------------------------------------
#  Eje DÉBIL — el corte paralelo a las alas lo toman las ALAS, no el alma
# ---------------------------------------------------------------------------
NOTA_CORTE_DEBIL = (
    "Corte del eje débil: CIRSOC 303 C.3.2.1 está escrito para el alma; acá se "
    "aplica la misma fórmula a cada ALA (la chapa que trabaja a corte en ese "
    "plano), con su ancho plano b y kv=5,34 — extensión de ingeniería, no "
    "transcripción literal del reglamento."
)


def resistencia_nominal_corte_debil(seccion: PerfilCZ | SeccionCalculo, kv: float = KV_ALMA_NO_RIGIDIZADA) -> float:
    """Vn [kN] para corte paralelo a las alas (eje débil): suma sobre las alas de
    b·t·Fv(b/t), b = ancho plano del ala (ver `NOTA_CORTE_DEBIL`)."""
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    anchos = anchos_planos(perfil)
    E, Fy, t = perfil.acero.E, perfil.acero.Fy, perfil.t
    return seccion.n_perfiles * sum(b * t * _Fv(b / t, E, Fy, kv) for b in (anchos["ala"], anchos["ala2"]))


def verificar_corte_debil(
    seccion: PerfilCZ | SeccionCalculo,
    Vu: float,
    plano: str = "MAYORADA",
    phi_v: float = PHI_V,
    kv: float = KV_ALMA_NO_RIGIDIZADA,
    nombre: str = "Corte — eje débil",
) -> ResultadoVerificacion:
    """Vu <= φv·Vn con Vn de `resistencia_nominal_corte_debil` (todas las alas)."""
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    Vn = resistencia_nominal_corte_debil(seccion, kv)
    anchos = anchos_planos(perfil)
    b1, b2 = anchos["ala"], anchos["ala2"]
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.2.1 (aplicado a las alas)", plano, Vu, phi_v * Vn, unidad="kN",
        notas=(f"b1/t={b1 / perfil.t:.1f}; b2/t={b2 / perfil.t:.1f}; kv={kv}; Vn={Vn:.3f} kN; "
               f"phi_v={phi_v}. {NOTA_CORTE_DEBIL}"),
        formula="Vu ≤ φv·Vn,  Vn = Σ b·t·Fv(b/t) (dos alas por perfil)",
        formula_tex=r"V_u \leq \phi_v V_n",
        pasos=[
            PasoCalculo("b1", "Ancho plano del ala 1", b1, "cm", "CIRSOC 303 B.1.1", simbolo_tex="b_1"),
            PasoCalculo("b2", "Ancho plano del ala 2", b2, "cm", "CIRSOC 303 B.1.1", simbolo_tex="b_2"),
            *paso_n_perfiles(seccion, "perfiles (dos alas cada uno)"),
            PasoCalculo("Vn", "Resistencia nominal a corte (suma de todas las alas)", Vn, "kN",
                        "CIRSOC 303 C.3.2.1-1/2/3/4", simbolo_tex="V_n"),
            PasoCalculo("phi_v", "Factor de resistencia", phi_v, "-", simbolo_tex=r"\phi_v"),
        ],
    )
