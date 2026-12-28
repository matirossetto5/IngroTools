"""
CIRSOC 303-2009 — Solicitaciones combinadas en una correa: flexión y corte (C.3.3),
flexión y pandeo localizado del alma (C.3.5) y flexión en los dos planos (C.5.2).

C.3.3, almas SIN rigidizadores transversales (las de estas correas):

    (Mu / (φb·Mnxo))² + (Vu / (φv·Vn))² <= 1                      (C.3.3-1)

C.3.5, caso (a), "perfiles que poseen almas simples no reforzadas":

    1,07·(Pu / (φw·Pn)) + (Mu / (φb·Mnxo)) <= 1,42                (C.3.5-1)

Los casos (b) (doble T armada con dos C) y (c) (dos Z anidados sobre el apoyo) tienen
expresiones propias que no están implementadas: esas secciones se verifican con (a), que
trata cada alma como simple.

En las dos, Mnxo es "la resistencia nominal a la flexión respecto al eje x baricéntrico,
determinada de acuerdo con el artículo C.3.1.1": la de la sección arriostrada, no la
reducida por pandeo lateral-torsional.

C.5.2, flexión biaxial (caso Pu = 0 de C.5.2.1-1: el modelo de cargas no tiene axil):

    Mux/(φb·Mnx) + Muy/(φb·Mny) <= 1,0

Acá Mnx y Mny son las resistencias "determinadas de acuerdo con la Sección C.3.1", el
artículo COMPLETO, incluido el pandeo lateral-torsional: en el eje fuerte se usa la menor
entre la de C.3.1.1 y la de LTB que corresponda a esa sección de la correa. En el eje
débil de un C o Z no hay pandeo lateral-torsional y queda C.3.1.1.
"""

from __future__ import annotations

import math

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .seccion_calculo import SeccionCalculo
from .verif_corte import KV_ALMA_NO_RIGIDIZADA, PHI_V, resistencia_nominal_corte
from .verif_flexion import PHI_B_ALA_RIGIDIZADA, resistencia_nominal_flexion, resistencia_nominal_flexion_debil

ADVERTENCIA_EJE_DEBIL = (
    "El ancho efectivo del eje débil (Mny) es una extensión de los artículos B.2 y B.3: "
    "CIRSOC 303 no da fórmula ni ejemplo para ese eje en perfiles C y Z."
)


def _termino(demanda: float, capacidad: float) -> float:
    return abs(demanda) / capacidad if capacidad > 0 else math.inf


def verificar_interaccion_flexion_corte(
    seccion: PerfilCZ | SeccionCalculo,
    lado_comprimido: str,
    Mu: float,
    Vu: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    phi_v: float = PHI_V,
    kv: float = KV_ALMA_NO_RIGIDIZADA,
    nombre: str = "Interacción flexión-corte",
) -> ResultadoVerificacion:
    """Verifica C.3.3-1. `Mu` [kN·m] y `Vu` [kN] de la MISMA sección de la correa y la
    misma combinación; `lado_comprimido`: el que comprime ese `Mu`."""
    Mnxo = resistencia_nominal_flexion(seccion, lado_comprimido)
    Vn = resistencia_nominal_corte(seccion, kv)
    term_M, term_V = _termino(Mu, phi_b * Mnxo), _termino(Vu, phi_v * Vn)
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.3-1", plano, term_M ** 2 + term_V ** 2, 1.0,
        notas=(f"Mu/(phi_b*Mnxo)={term_M:.3f}; Vu/(phi_v*Vn)={term_V:.3f}; "
               f"Mnxo={Mnxo:.3f} kN·m; Vn={Vn:.3f} kN"),
        formula="(Mu/(φb·Mnxo))² + (Vu/(φv·Vn))² ≤ 1",
        formula_tex=r"\left(\frac{M_u}{\phi_b M_{nxo}}\right)^2 + \left(\frac{V_u}{\phi_v V_n}\right)^2 \leq 1",
        pasos=[
            PasoCalculo("Mnxo", "Resistencia nominal a flexión (C.3.1.1)", Mnxo, "kN·m", simbolo_tex="M_{nxo}"),
            PasoCalculo("Vn", "Resistencia nominal a corte", Vn, "kN", simbolo_tex="V_n"),
            PasoCalculo("term_M", "Término de flexión, Mu/(φb·Mnxo)", term_M, "-",
                        simbolo_tex=r"\frac{M_u}{\phi_b M_{nxo}}"),
            PasoCalculo("term_V", "Término de corte, Vu/(φv·Vn)", term_V, "-",
                        simbolo_tex=r"\frac{V_u}{\phi_v V_n}"),
        ],
    )


def verificar_interaccion_flexion_aplastamiento(
    seccion: PerfilCZ | SeccionCalculo,
    lado_comprimido: str,
    Mu: float,
    Pu: float,
    Pd: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    nombre: str = "Interacción flexión-aplastamiento",
) -> ResultadoVerificacion:
    """
    Verifica C.3.5-1. `Mu` [kN·m] y `Pu` [kN] en el mismo apoyo y la misma combinación;
    `Pd` = φw·Pn [kN] de ese apoyo (la `capacidad` de `verificar_aplastamiento`).
    """
    Mnxo = resistencia_nominal_flexion(seccion, lado_comprimido)
    term_P, term_M = 1.07 * _termino(Pu, Pd), _termino(Mu, phi_b * Mnxo)
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.5-1", plano, term_P + term_M, 1.42,
        notas=(f"1,07*Pu/(phi_w*Pn)={term_P:.3f}; Mu/(phi_b*Mnxo)={term_M:.3f}; "
               f"suma={term_P + term_M:.3f} (límite 1,42); Mnxo={Mnxo:.3f} kN·m"),
        formula="1,07·Pu/(φw·Pn) + Mu/(φb·Mnxo) ≤ 1,42",
        formula_tex=r"1{,}07\frac{P_u}{\phi_w P_n} + \frac{M_u}{\phi_b M_{nxo}} \leq 1{,}42",
        pasos=[
            PasoCalculo("Mnxo", "Resistencia nominal a flexión (C.3.1.1)", Mnxo, "kN·m", simbolo_tex="M_{nxo}"),
            PasoCalculo("term_P", "Término de aplastamiento, 1,07·Pu/(φw·Pn)", term_P, "-",
                        simbolo_tex=r"1{,}07\frac{P_u}{\phi_w P_n}"),
            PasoCalculo("term_M", "Término de flexión, Mu/(φb·Mnxo)", term_M, "-",
                        simbolo_tex=r"\frac{M_u}{\phi_b M_{nxo}}"),
        ],
    )


def lado_debil_critico(seccion: PerfilCZ | SeccionCalculo) -> str:
    """Lado comprimido del eje débil con MENOR resistencia. El sentido del momento débil
    respecto del perfil depende de hacia dónde quedan montadas las alas (pendiente
    arriba o abajo), que no es un dato: se toma siempre el más desfavorable."""
    return min(("izquierda", "derecha"), key=lambda lado: resistencia_nominal_flexion_debil(seccion, lado))


def verificar_interaccion_biaxial(
    seccion: PerfilCZ | SeccionCalculo,
    lado_comprimido: str,
    Mux: float,
    Muy: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    nombre: str = "Interacción flexión biaxial",
    Mdx_ltb: float | None = None,
    articulo_ltb: str = "",
) -> ResultadoVerificacion:
    """
    Verifica Mux/(φb·Mnx) + Muy/(φb·Mny) <= 1 (C.5.2.1-1 con Pu = 0). `Mux`/`Muy`
    [kN·m] en la MISMA sección de la correa y la misma combinación.

    `Mdx_ltb` [kN·m]: resistencia de DISEÑO (φ·Mn) del eje fuerte por pandeo
    lateral-torsional en esa sección y para ese lado comprimido, y `articulo_ltb` su
    artículo. Gobierna si es menor que φb·Mnx de C.3.1.1. `None` = solo C.3.1.1.
    """
    Mnx = resistencia_nominal_flexion(seccion, lado_comprimido)
    lado_debil = lado_debil_critico(seccion)
    Mny = resistencia_nominal_flexion_debil(seccion, lado_debil)
    Mdx = phi_b * Mnx
    origen_x = "C.3.1.1, sección arriostrada"
    if Mdx_ltb is not None and Mdx_ltb < Mdx:
        Mdx, origen_x = Mdx_ltb, f"pandeo lateral-torsional, {articulo_ltb}"
    term_x, term_y = _termino(Mux, Mdx), _termino(Muy, phi_b * Mny)
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.5.2.1-1 (Pu=0)", plano, term_x + term_y, 1.0,
        notas=(f"lado eje fuerte: {lado_comprimido}; lado eje débil: {lado_debil} (el más desfavorable); "
               f"Mux/(phi_b*Mnx)={term_x:.3f}; Muy/(phi_b*Mny)={term_y:.3f}; "
               f"Mnx={Mnx:.3f} kN·m (C.3.1.1); phi_b*Mnx de diseño={Mdx:.3f} kN·m "
               f"({origen_x}); Mny={Mny:.3f} kN·m. {ADVERTENCIA_EJE_DEBIL}"),
        formula="Mux/(φb·Mnx) + Muy/(φb·Mny) ≤ 1",
        formula_tex=r"\frac{M_{ux}}{\phi_b M_{nx}} + \frac{M_{uy}}{\phi_b M_{ny}} \leq 1",
        pasos=[
            PasoCalculo("Mnx", "Resistencia nominal a flexión, eje fuerte (C.3.1.1)", Mnx, "kN·m",
                        simbolo_tex="M_{nx}"),
            PasoCalculo("φb·Mnx", f"Resistencia de diseño, eje fuerte — gobierna {origen_x}",
                        Mdx, "kN·m", "CIRSOC 303 C.3.1 (C.5.2.1)", simbolo_tex=r"\phi_b M_{nx}"),
            PasoCalculo("Mny", "Resistencia nominal a flexión, eje débil (C.3.1.1/C.5.2)", Mny, "kN·m",
                        simbolo_tex="M_{ny}"),
            PasoCalculo("term_x", "Término eje fuerte, Mux/(φb·Mnx)", term_x, "-",
                        simbolo_tex=r"\frac{M_{ux}}{\phi_b M_{nx}}"),
            PasoCalculo("term_y", "Término eje débil, Muy/(φb·Mny)", term_y, "-",
                        simbolo_tex=r"\frac{M_{uy}}{\phi_b M_{ny}}"),
        ],
    )
