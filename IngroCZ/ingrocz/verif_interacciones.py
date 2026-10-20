"""
CIRSOC 303-2009, art. C.3.3 (Flexión y corte combinados) y art. C.3.5
(Flexión y pandeo localizado del alma combinados). Cap.C págs.52 y 57-58.

C.3.3 — Flexión y corte combinados:
Para almas SIN rigidizadores transversales (el único caso de este proyecto,
ver `verif_corte.py`: kv=5,34 fijo, B.4.1 descartado en Bloque 2), rige
SIEMPRE la expresión (C.3.3-1):

    (Mu / (φb·Mnxo))² + (Vu / (φv·Vn))² <= 1                      (C.3.3-1)

La expresión (C.3.3-2), para almas CON rigidizadores transversales, no se
implementa — ninguna sección del catálogo del usuario tiene ese detalle
constructivo (misma decisión que en `verif_corte.py`/Bloque 2).

C.3.5 — Flexión y pandeo localizado del alma combinados:
Solo se implementa el caso (a) del artículo ("perfiles que poseen almas
simples no reforzadas"), el único que aplica a este proyecto (C/Z de alma
simple, ver `verif_aplastamiento.py`):

    1,07·(Pu / (φw·Pn)) + (Mu / (φb·Mnxo)) <= 1,42                (C.3.5-1)

Los casos (b) (perfiles doble T armados con dos C espalda-espalda) y (c)
(dos perfiles Z anidados trabajando en conjunto como par estructural) no se
implementan: el proyecto verifica perfiles C/Z INDIVIDUALES. El catálogo
"Z anidable" (Bi != Bj) del proyecto es compatibilidad geométrica de apilado
para transporte/stock, no un par estructural doble-Z (ver memoria de
decisiones) — no corresponde al caso (c).
La excepción del artículo (apoyos interiores de tramos continuos con almas
adyacentes arriostradas, para tableros/vigas de DOS O MÁS almas simples)
tampoco aplica: este proyecto verifica una correa (una sola alma) por vez.

Ambos artículos definen Mnxo como "la resistencia nominal a la flexión
respecto al eje x baricéntrico, determinada de acuerdo con el artículo
C.3.1.1" — TEXTUALMENTE C.3.1.1 (Procedimiento I, sección efectiva a f=Fy),
no el Mn que gobierne el diseño a flexión simple (que puede ser menor si
gobierna pandeo lateral-torsional, C.3.1.2.1/C.3.1.3/C.3.1.4). Por eso estas
funciones reciben `resultado_efectiva_C311`: la sección efectiva calculada a
f=Fy (`seccion_efectiva.propiedades_efectivas_flexion(perfil, lado,
f_diseno=perfil.acero.Fy)`, el default de esa función), NO el resultado que
se haya usado para la verificación de flexión que gobierne en el proyecto.

C.5.2 — Combinación de compresión axil y flexión biaxial (Cap.C págs.104-106):
la expresión completa (C.5.2.1-1) es

    Pu/(φc·Pn) + Mux/(φb·Mnx) + Muy/(φb·Mny) <= 1,0

Este proyecto NO modela carga axil en la correa (decisión explícita del
usuario: el modelo de cargas — `dominio.SolicitacionCorrea` — solo tiene
q_fuerte/q_debil, sin componente axial; agregar Pu requeriría además un
módulo nuevo de compresión C.4, pandeo flexional/torsional/flexo-torsional,
fuera de este alcance). `verificar_interaccion_biaxial` implementa el caso
DEGENERADO con Pu=0:

    Mux/(φb·Mnx) + Muy/(φb·Mny) <= 1,0                             (C.5.2.1-1, Pu=0)

El artículo exige además que "cada relación individual no sea mayor que
1,0" — con Pu=0 y ambos términos no negativos, si la suma es <=1 cada
término individual lo es automáticamente, no hace falta un chequeo aparte.

A diferencia de Mnxo en C.3.3/C.3.5 (que el reglamento remite TEXTUALMENTE
a C.3.1.1), en C.5.2 Mnx/Mny son las resistencias nominales "determinadas
de acuerdo con la Sección C.3.1" — el artículo COMPLETO, incluido el pandeo
lateral-torsional (C.3.1.2.1/C.3.1.3/C.3.1.4), mismo criterio que AISI S100
C5.2.1. Por eso `verificar_interaccion_biaxial` recibe además la resistencia
de diseño del eje fuerte que ya gobernó la verificación de flexión de ese
lado (`Mdx_ltb`) y usa la MENOR entre esa y φb·Mnx de C.3.1.1. En el eje
débil de un C/Z no hay pandeo lateral-torsional: Mny queda como C.3.1.1.
"""

from __future__ import annotations

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .seccion_efectiva import ResultadoSeccionEfectiva
from .seccion_efectiva_debil import ResultadoSeccionEfectivaDebil
from .verif_flexion import (
    PHI_B_ALA_RIGIDIZADA, resistencia_nominal_flexion_arriostrada,
    resistencia_nominal_flexion_debil,
)
from .verif_corte import PHI_V, KV_ALMA_NO_RIGIDIZADA, resistencia_nominal_corte

# Advertencia visible (Fase C del plan de auditoría, decisión 2026-09-25):
# el ancho efectivo del EJE DÉBIL (`seccion_efectiva_debil.py`, usado en
# `Mny` de esta interacción biaxial) es una EXTENSIÓN DE INGENIERÍA PROPIA
# del equipo — CIRSOC 303 no da fórmula ni ejemplo explícito de ancho
# efectivo para el eje débil de perfiles C/Z (ver docstring de
# `seccion_efectiva_debil.py` para el detalle de la generalización). Antes
# solo constaba en el docstring del módulo; ahora que `notas` se exporta al
# PDF/UI (ver Fase B del plan), se agrega acá para que sea visible en el
# informe entregable, no solo en el código.
ADVERTENCIA_EJE_DEBIL = (
    "ADVERTENCIA: el ancho efectivo del eje débil (Mny) es una extensión de "
    "ingeniería propia (CIRSOC 303 no da fórmula/ejemplo explícito para este "
    "caso, ver seccion_efectiva_debil.py) — no es transcripción literal del "
    "reglamento."
)


def verificar_interaccion_flexion_corte(
    perfil: PerfilCZ,
    resultado_efectiva_C311: ResultadoSeccionEfectiva,
    Mu: float,
    Vu: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    phi_v: float = PHI_V,
    kv: float = KV_ALMA_NO_RIGIDIZADA,
    nombre: str = "Interacción flexión-corte",
) -> ResultadoVerificacion:
    """
    Verifica (Mu/(φb·Mnxo))² + (Vu/(φv·Vn))² <= 1 (art. C.3.3-1, alma sin
    rigidizadores). `Mu` [kN·m] y `Vu` [kN] se toman en valor absoluto —
    típicamente el momento y corte en la MISMA sección de la viga (el
    artículo pide evaluar la combinación real Mu-Vu, no los máximos
    absolutos de cada uno por separado si no ocurren en el mismo punto).
    """
    Mnxo = resistencia_nominal_flexion_arriostrada(perfil, resultado_efectiva_C311)
    Vn = resistencia_nominal_corte(perfil, kv)
    Md, Vd = phi_b * Mnxo, phi_v * Vn
    term_M = (abs(Mu) / Md) if Md > 0 else float("inf")
    term_V = (abs(Vu) / Vd) if Vd > 0 else float("inf")
    ratio = term_M ** 2 + term_V ** 2
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.3-1",
        plano=plano,
        metodo="NORMATIVO",
        demanda=ratio,
        capacidad=1.0,
        ratio=ratio,
        verifica=ratio <= 1.0,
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
    perfil: PerfilCZ,
    resultado_efectiva_C311: ResultadoSeccionEfectiva,
    Mu: float,
    Pu: float,
    Pn: float,
    phi_w: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    nombre: str = "Interacción flexión-aplastamiento",
) -> ResultadoVerificacion:
    """
    Verifica 1,07·(Pu/(φw·Pn)) + (Mu/(φb·Mnxo)) <= 1,42 (art. C.3.5-1, alma
    simple sin reforzar). `Mu` [kN·m] y `Pu` [kN] en valor absoluto, en la
    misma sección (el punto de aplicación de la carga/reacción concentrada
    Pu, o inmediatamente adyacente, art. C.3.5 texto). `Pn` [kN] y `phi_w`
    vienen de `verif_aplastamiento.resistencia_nominal_aplastamiento` y de
    la fila de tabla correspondiente (C.3-3/C.3-4) — no se recalculan acá
    porque dependen del detalle constructivo del apoyo (union_apoyo,
    caso_carga, posicion), responsabilidad del usuario (ver
    `verif_aplastamiento.py`).
    """
    Mnxo = resistencia_nominal_flexion_arriostrada(perfil, resultado_efectiva_C311)
    Md, Pd = phi_b * Mnxo, phi_w * Pn
    term_P = 1.07 * (abs(Pu) / Pd) if Pd > 0 else float("inf")
    term_M = (abs(Mu) / Md) if Md > 0 else float("inf")
    ratio = (term_P + term_M) / 1.42
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.5-1",
        plano=plano,
        metodo="NORMATIVO",
        demanda=term_P + term_M,
        capacidad=1.42,
        ratio=ratio,
        verifica=ratio <= 1.0,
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


def verificar_interaccion_biaxial(
    perfil: PerfilCZ,
    resultado_efectiva_x: ResultadoSeccionEfectiva,
    resultado_efectiva_y: ResultadoSeccionEfectivaDebil,
    Mux: float,
    Muy: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    nombre: str = "Interacción flexión biaxial",
    Mdx_ltb: float | None = None,
    articulo_ltb: str = "",
) -> ResultadoVerificacion:
    """
    Verifica Mux/(φb·Mnx) + Muy/(φb·Mny) <= 1 — caso degenerado (Pu=0) del
    art. C.5.2.1-1, ver encabezado del módulo. `Mux`/`Muy` [kN·m] en la
    MISMA sección de la correa (misma combinación, mismo punto x — lo
    resuelve el llamador, ver `main.py`).

    `Mdx_ltb` [kN·m]: resistencia de DISEÑO (φ·Mn) del eje fuerte por pandeo
    lateral-torsional para el ala comprimida de esta sección (la
    `capacidad` de la verificación de LTB de ese lado, `articulo_ltb` su
    artículo). Si se pasa y es menor que φb·Mnx de C.3.1.1, gobierna esa
    (ver encabezado del módulo). `None` = solo C.3.1.1.
    """
    Mnx = resistencia_nominal_flexion_arriostrada(perfil, resultado_efectiva_x)
    Mny = resistencia_nominal_flexion_debil(perfil, resultado_efectiva_y)
    Mdx, Mdy = phi_b * Mnx, phi_b * Mny
    gobierna_ltb = Mdx_ltb is not None and Mdx_ltb < Mdx
    if gobierna_ltb:
        Mdx = Mdx_ltb
    origen_x = (f"pandeo lateral-torsional, {articulo_ltb}" if gobierna_ltb
                else "C.3.1.1, sección arriostrada")
    term_x = (abs(Mux) / Mdx) if Mdx > 0 else float("inf")
    term_y = (abs(Muy) / Mdy) if Mdy > 0 else float("inf")
    ratio = term_x + term_y
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.5.2.1-1 (Pu=0)",
        plano=plano,
        metodo="NORMATIVO",
        demanda=ratio,
        capacidad=1.0,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado eje fuerte: {resultado_efectiva_x.lado_comprimido}; "
               f"lado eje débil: {resultado_efectiva_y.lado_comprimido}; "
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
