"""
CIRSOC 303-2009 — Pandeo lateral-torsional de correas C/Z, art. C.3.1.2
(caso general, ala comprimida libre) + C.3.1.4 (ala comprimida abulonada
a la cubierta) + C.3.1.3 (factor R, ala TRACCIONADA abulonada — la que
gobierna típicamente en succión de viento).

Regla no negociable del proyecto (ver memoria y ARQUITECTURA_FASE0.md):
evaluar SIEMPRE los DOS sentidos de flexión:
  - GRAVEDAD: ala superior comprimida. Si está atornillada a la cubierta
    (caso normal, tornillos autoperforantes en el valle + arriostramiento
    D.3.2.1), usar C.3.1.4 (este archivo: `verificar_ltb_ala_comprimida_abulonada`,
    que reusa C.3.1.2.1 con longitud no arriostrada = 2×separación de
    tornillos, normalmente muy chica -> Mn cercano al máximo, C.3.1.1).
    Si NO está abulonada (caso menos común), usar el caso general
    (`verificar_ltb`) con la longitud no arriostrada real (tillas).
  - SUCCIÓN: ala inferior comprimida (LIBRE, sin arriostramiento directo:
    la cubierta está del otro lado). El ala SUPERIOR (traccionada bajo
    succión) es la que está abulonada a la cubierta -> aplica C.3.1.3
    (`verificar_flexion_ala_traccionada_R`, el "factor R" de tabla C.3-1),
    que suele gobernar el diseño de la correa (ver roadmap del proyecto:
    "probablemente el modo gobernante en succión de viento"). Si el ala
    traccionada NO está fija a la cubierta, usar igualmente el caso
    general (`verificar_ltb`) con el ala inferior comprimida y libre.

CIRSOC 303 NO da una fórmula única "para succión": da dos ARTÍCULOS
distintos según cómo esté fijada la chapa, y este proyecto expone los tres
caminos (C.3.1.2 general, C.3.1.3 factor R, C.3.1.4 abulonado) para que el
usuario elija el que corresponda a su detalle constructivo real — nunca se
elige uno "por defecto" dentro del código.

--------------------------------------------------------------------------
CASO GENERAL — C.3.1.2.1 (`verificar_ltb`)
--------------------------------------------------------------------------
    Mn = Sc·Fc·(10)⁻³                                    (C.3.1.2.1-1)
    φb = 0,90

Fc por tramos de Fe (C.3.1.2.1-2/3/4, idéntica estructura a C.3.2.1 de
`verif_corte.py`, solo que acá el límite se define sobre Fe/Fy en vez de
h/t):
    Fe >= 2,78 Fy         -> Fc = Fy
    2,78 Fy > Fe > 0,56 Fy -> Fc = (10/9)·Fy·(1 - 10·Fy/(36·Fe))
    Fe <= 0,56 Fy         -> Fc = Fe

Fe, caso (a) de C.3.1.2.1 ("para flexión respecto del eje de simetría" —
el ÚNICO caso que necesita este proyecto: en la C, el eje x [fuerte] ES el
eje de simetría; en la Z, el reglamento indica usar directamente esta
misma fórmula con el eje x baricéntrico perpendicular al alma y un factor
0,5 por simetría puntual — nunca hace falta la fórmula alternativa (b),
que es para flexión alrededor del eje PERPENDICULAR al de simetría, un
caso que este proyecto no tiene):

    Fe = (Cb·ro·A/Sf)·sqrt(σey·σt)      (x 0,5 si el perfil es Z)  (C.3.1.2.1-5)

    σey = π²E / (ky·Ly/ry)²                                        (C.3.1.2.1-8)
    σt  = (1/(A·ro²))·[G·J + π²·E·Cw/(kt·Lt)²]                     (C.3.1.2.1-9)
    ro² = rx² + ry² + x0² + y0²           (ver nota de `ro_centro_corte`)
    Cb = 1,0 por defecto (valor conservador, expresamente permitido por
         el reglamento en todos los casos: "En todos los casos se permite
         tomar Cb igual a la unidad").

Unidades: igual que `verif_flexion.py`/`verif_corte.py` — todo en el
sistema kN/cm² (E, G, Fy de `Acero`) en vez de MPa. Como Fe/Fc se arman
combinando SOLO razones y productos de (E,G) con (ro,A,Sf,Cw,J,L) elevados
a potencias consistentes, la fórmula da EXACTAMENTE el mismo resultado
adimensional trabajando en kN/cm² que en MPa (no hace falta convertir
nada): Fe, Fc quedan directamente en kN/cm². El paso final
Mn=Sc·Fc/100 usa el mismo truco de `verif_flexion.py` (1 kN/cm²=10 MPa,
cancela el (10)⁻³ del reglamento).

Sf: módulo resistente de la sección BRUTA (SIN reducir) en la fibra
extrema comprimida — a diferencia de Sc, que SÍ es de la sección
EFECTIVA, calculada a f=Fc (no f=Fy: por eso `seccion_efectiva.py` ahora
acepta `f_diseno`).
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from functools import partial

from .dominio import (
    PasoCalculo, PerfilCZ, PropiedadesBrutas, ResultadoVerificacion, ConfiguracionArmado,
    GeometriaPortico,
)
from .torsion_seccion import (
    PropiedadesTorsion, propiedades_torsion, propiedades_torsion_espalda_espalda,
    propiedades_torsion_tubo,
)
from .geometria_seccion import (
    propiedades_brutas, _anchos_planos, propiedades_brutas_espalda_espalda, propiedades_brutas_tubo,
)
from .seccion_efectiva import (
    propiedades_efectivas_flexion, ResultadoSeccionEfectiva,
    propiedades_efectivas_flexion_espalda_espalda, propiedades_efectivas_flexion_tubo,
)

PHI_B_LTB = 0.90

# Advertencia normativa OBLIGATORIA para toda verificación de LTB de una
# sección ARMADA (espalda-con-espalda): CIRSOC 303 no cubre explícitamente
# "built-up members" — se trata la sección combinada como si fuera
# monolítica doblemente simétrica (Cw/J del Vlasov combinado, sin el
# factor 0,5 de simetría puntual de Z), una aproximación de ingeniería
# razonable pero NO validada contra la disposición normativa real para
# miembros armados (AISI S100 I1.4/I1.5: esbeltez modificada del conjunto,
# separación máxima entre conectores). No usar en producción sin esa
# validación.
ADVERTENCIA_LTB_ARMADA = (
    "ADVERTENCIA: verificación de LTB para sección armada (espalda-con-espalda) "
    "usando Vlasov combinado como aproximación monolítica; CIRSOC 303 no cubre "
    "built-up members. Validar contra AISI S100 I1.4/I1.5 (esbeltez modificada, "
    "separación máxima de conectores) antes de uso en producción."
)

# Advertencia normativa OBLIGATORIA para toda verificación de la sección
# ARMADA "tubo" (celda cerrada, dos C enfrentados por las alas — ver
# `dominio.TipoArmado.TUBO`): CIRSOC 303 tampoco cubre secciones cerradas
# armadas, y acá se combinan DOS aproximaciones que a su vez no están
# validadas entre sí:
#   1. J de Bredt sobre una celda IDEALIZADA que ignora los labios anidados
#      (ver `geometria_seccion._celda_bredt_tubo` — del lado conservador,
#      subestima J, nunca lo sobrestima).
#   2. Ancho efectivo del ala tratado como elemento de borde libre (como un
#      C aislado) en vez de placa uniformemente comprimida entre DOS almas
#      (ver `seccion_efectiva.propiedades_efectivas_flexion_tubo` — también
#      del lado conservador, un ala entre dos almas admite un ancho
#      efectivo mayor).
# El resultado esperado (y lo que reportan los tests) es que, por el J
# enorme de la celda cerrada, esta verificación de LTB deje de ser la que
# gobierna el diseño frente a las demás verificaciones normativas — pero
# NO se salta ni se reemplaza por "no aplica": se calcula con la MISMA
# fórmula general (C.3.1.2.1) que el resto de los armados, para que la
# física (GJ enorme -> Fe enorme -> Fc satura en Fy) se vea reflejada en el
# reporte igual que cualquier otra verificación. Validar contra AISI S100
# B4 (placa entre dos almas) y contra el criterio de sección cerrada del
# reglamento que corresponda antes de uso en producción.
ADVERTENCIA_TUBO = (
    "ADVERTENCIA: verificación de LTB para sección armada TUBO (celda cerrada) "
    "usando J de Bredt sobre una celda idealizada (labios no incluidos, del lado "
    "conservador) y ancho efectivo de ala tratado como borde libre (aproximación "
    "conservadora, no la fórmula de placa entre dos almas de AISI S100 B4). "
    "CIRSOC 303 no cubre secciones cerradas armadas. Validar contra AISI S100 B4 "
    "antes de uso en producción."
)


# ---------------------------------------------------------------------------
#  Propiedades geométricas combinadas (ro) — comunes a los tres artículos
# ---------------------------------------------------------------------------
def ro_centro_corte(bruta: PropiedadesBrutas, torsion: PropiedadesTorsion) -> float:
    """
    ro [cm]: radio de giro polar de la sección respecto del CENTRO DE
    CORTE, art. C.3.1.2.1-12: ro² = rx²+ry²+x0².

    rx, ry son "los radios de giro de la sección bruta respecto de los
    ejes PRINCIPALES baricéntricos" (texto del reglamento) -> se usan
    I_max/I_min (ya calculados en Bloque 1), no Ix/Iy tal cual (que solo
    coinciden con los principales cuando Ixy=0, el caso de la C).

    x0 es "la distancia entre el centro de corte y el baricentro SOBRE EL
    EJE PRINCIPAL x" — `torsion.x0`/`torsion.y0` están en los ejes LOCALES
    del perfil (x=perpendicular al alma, y=paralelo al alma), NO en los
    ejes principales (`torsion_seccion.py` lo documenta explícitamente).
    Para la C y la Z SIMÉTRICA da igual (x0=y0≈0 en la Z; en la C el eje
    local x YA es el principal, Ixy=0). Para la Z ANIDABLE (B≠B2) los ejes
    principales están rotados un ángulo `bruta.theta_p` respecto de los
    locales (verificado numéricamente: nada despreciable, decenas de
    grados) — hay que rotar (x0,y0) a esos ejes ANTES de quedarse solo con
    la componente x, si no el resultado no es ni el x0 del reglamento ni
    la aproximación conservadora que usaba esta función antes (que sí era
    invariante de rotación, aunque incluyera y0² de más, del lado no
    conservador — ver historial de este archivo).

    Rotación estándar (Mohr, mismo convenio que produce `theta_p` en
    `geometria_seccion.propiedades_desde_segmentos`): con θ=`bruta.theta_p`,
        x0_principal =  x0·cos θ + y0·sin θ
    """
    rx = math.sqrt(bruta.I_max / bruta.area)
    ry = math.sqrt(bruta.I_min / bruta.area)
    theta = math.radians(bruta.theta_p)
    x0_principal = torsion.x0 * math.cos(theta) + torsion.y0 * math.sin(theta)
    return math.sqrt(rx * rx + ry * ry + x0_principal ** 2)


def _nota_convergencia(resultado_efectiva: ResultadoSeccionEfectiva) -> str:
    """Advertencia de no-convergencia de la iteración de ancho efectivo
    (B.2.3, alma), mismo criterio que `verif_flexion.py`."""
    if resultado_efectiva.convergio:
        return ""
    return (" — ADVERTENCIA: la iteración de ancho efectivo NO convergió "
            f"(iteraciones={resultado_efectiva.iteraciones}); resultado a revisar")


def _modulo_resistente_bruto(bruta: PropiedadesBrutas, lado_comprimido: str) -> float:
    """Sf [cm³]: módulo resistente de la sección BRUTA (sin reducir) en la
    fibra extrema del lado comprimido."""
    return bruta.Sx_sup if lado_comprimido == "superior" else bruta.Sx_inf


# ---------------------------------------------------------------------------
#  C.3.1.2.1 — caso general
# ---------------------------------------------------------------------------
def tension_elastica_critica_Fe(
    perfil: PerfilCZ, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
    bruta: PropiedadesBrutas | None = None,
    torsion: PropiedadesTorsion | None = None,
    doblemente_simetrica: bool = False,
) -> float:
    """
    Fe [kN/cm²], art. C.3.1.2.1-5 (caso (a), flexión respecto del eje de
    simetría / eje baricéntrico perpendicular al alma). `Ly`, `Lt`: en cm
    (longitudes no arriostradas para flexión débil y para torsión — ver
    nota de unidades en el encabezado del módulo, `GeometriaPortico`
    devuelve estas longitudes en METROS, hay que convertir x100 al llamar).

    `bruta`/`torsion`: si se pasan, se usan tal cual en vez de recalcularse
    desde `perfil` — permite reusar esta misma fórmula con las propiedades
    YA COMBINADAS de una sección ARMADA (ver `resistencia_nominal_ltb_armada`).

    `doblemente_simetrica`: si True, NO se aplica el factor 0,5 de simetría
    PUNTUAL (ese factor es específico del perfil Z simple; una sección
    armada espalda-con-espalda, doblemente simétrica, no lo tiene, sin
    importar `perfil.tipo` del canal base).
    """
    if perfil.tipo not in ("C", "Z"):
        raise ValueError(f"tipo de perfil no soportado: {perfil.tipo!r}")

    acero = perfil.acero
    if bruta is None:
        bruta = propiedades_brutas(perfil)
    if torsion is None:
        torsion = propiedades_torsion(perfil)

    ro = ro_centro_corte(bruta, torsion)
    Sf = _modulo_resistente_bruto(bruta, lado_comprimido)

    sigma_ey = (math.pi ** 2 * acero.E) / (ky * Ly / bruta.ry) ** 2
    sigma_t = (1.0 / (bruta.area * ro ** 2)) * (
        acero.G * bruta.J + (math.pi ** 2 * acero.E * torsion.Cw) / (kt * Lt) ** 2
    )

    Fe = (Cb * ro * bruta.area / Sf) * math.sqrt(sigma_ey * sigma_t)
    if perfil.tipo == "Z" and not doblemente_simetrica:
        Fe *= 0.5   # simetría puntual, art. C.3.1.2.1(a)
    return Fe


def tension_critica_Fc(Fe: float, Fy: float) -> float:
    """Fc [misma unidad que Fy], art. C.3.1.2.1-2/3/4."""
    if Fe >= 2.78 * Fy:
        return Fy
    if Fe > 0.56 * Fy:
        return (10.0 / 9.0) * Fy * (1.0 - (10.0 * Fy) / (36.0 * Fe))
    return Fe


@dataclass(frozen=True)
class ResultadoLTB:
    Mn: float                              # kN·m
    Fe: float                              # kN/cm²
    Fc: float                              # kN/cm²
    Sc: float                              # cm³ (sección efectiva a f=Fc)
    seccion_efectiva: ResultadoSeccionEfectiva


def resistencia_nominal_ltb(
    perfil: PerfilCZ, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
    bruta: PropiedadesBrutas | None = None,
    torsion: PropiedadesTorsion | None = None,
    doblemente_simetrica: bool = False,
    seccion_efectiva_fn=None,
) -> ResultadoLTB:
    """Mn [kN·m], art. C.3.1.2.1-1 (Mn = Sc·Fc, con Sc de la sección
    efectiva calculada a f=Fc, no a f=Fy).

    `bruta`/`torsion`/`doblemente_simetrica`: ver `tension_elastica_critica_Fe`.
    `seccion_efectiva_fn(perfil, lado_comprimido, f_diseno=Fc)`: función a
    usar para la sección efectiva — default `propiedades_efectivas_flexion`
    (perfil simple); `resistencia_nominal_ltb_armada` pasa la variante
    combinada de la sección ARMADA.
    """
    if seccion_efectiva_fn is None:
        seccion_efectiva_fn = propiedades_efectivas_flexion
    Fy = perfil.acero.Fy
    Fe = tension_elastica_critica_Fe(
        perfil, lado_comprimido, ky, Ly, kt, Lt, Cb,
        bruta=bruta, torsion=torsion, doblemente_simetrica=doblemente_simetrica,
    )
    Fc = tension_critica_Fc(Fe, Fy)

    resultado_efectiva = seccion_efectiva_fn(perfil, lado_comprimido, f_diseno=Fc)
    p = resultado_efectiva.propiedades
    Sc = p.Sx_sup if lado_comprimido == "superior" else p.Sx_inf

    Mn = Sc * Fc / 100.0
    return ResultadoLTB(Mn=Mn, Fe=Fe, Fc=Fc, Sc=Sc, seccion_efectiva=resultado_efectiva)


def resistencia_nominal_ltb_armada(
    perfil: PerfilCZ, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float,
    armado: ConfiguracionArmado, Cb: float = 1.0,
) -> ResultadoLTB:
    """
    Análogo a `resistencia_nominal_ltb` para la sección ARMADA
    espalda-con-espalda (`armado.tipo == TipoArmado.ESPALDA_ESPALDA`): usa
    `bruta`/`torsion` combinados (`torsion_seccion.propiedades_torsion_espalda_espalda`)
    y la sección efectiva combinada
    (`seccion_efectiva.propiedades_efectivas_flexion_espalda_espalda`),
    tratando la sección como monolítica doblemente simétrica (sin el
    factor 0,5 de Z).

    Ver `ADVERTENCIA_LTB_ARMADA`: esta verificación NO está cubierta
    explícitamente por CIRSOC 303 (built-up members) y debe validarse
    contra AISI S100 I1.4/I1.5 antes de uso en producción.
    """
    bruta = propiedades_brutas_espalda_espalda(perfil, armado.separacion_almas)
    torsion = propiedades_torsion_espalda_espalda(perfil, armado.separacion_almas)
    seccion_efectiva_fn = partial(
        propiedades_efectivas_flexion_espalda_espalda,
        separacion_almas=armado.separacion_almas,
    )
    return resistencia_nominal_ltb(
        perfil, lado_comprimido, ky, Ly, kt, Lt, Cb,
        bruta=bruta, torsion=torsion, doblemente_simetrica=True,
        seccion_efectiva_fn=seccion_efectiva_fn,
    )


def verificar_ltb(
    perfil: PerfilCZ, lado_comprimido: str, Mu: float,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — ala comprimida libre",
    articulo: str = "CIRSOC 303 C.3.1.2.1",
    bruta: PropiedadesBrutas | None = None,
    torsion: PropiedadesTorsion | None = None,
) -> ResultadoVerificacion:
    """Verifica Mu <= φb·Mn (art. C.3.1.2.1), ala comprimida SIN arriostrar
    (caso general). `Mu` en valor absoluto.

    `bruta`/`torsion`: ver `tension_elastica_critica_Fe` — el llamador las
    pasa cuando NO deben recalcularse desde `perfil` (p.ej. la zona de
    empalme: perfil a doble espesor, pero con J = 2·J(t) de dos chapas
    independientes, no el J de una chapa de espesor 2t, ver
    `main.calcular_correa_verificacion_empalmes`).

    `articulo`: el `ResultadoVerificacion.articulo` reportado — por defecto
    C.3.1.2.1 (este artículo), pero los wrappers que reusan esta misma
    fórmula bajo OTRO artículo del reglamento (p.ej. C.3.1.4, ala abulonada,
    ver `verificar_ltb_ala_comprimida_abulonada`) deben pasar el artículo
    que realmente están verificando, para no romper la trazabilidad
    normativa del reporte.
    """
    r = resistencia_nominal_ltb(perfil, lado_comprimido, ky, Ly, kt, Lt, Cb,
                                 bruta=bruta, torsion=torsion)
    Md = phi_b * r.Mn
    ratio = abs(Mu) / Md if Md > 0 else float("inf")
    return ResultadoVerificacion(
        nombre=nombre,
        articulo=articulo,
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Mu),
        capacidad=Md,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado comprimido: {lado_comprimido}; Fe={r.Fe:.3f} kN/cm²; "
               f"Fc={r.Fc:.3f} kN/cm²; Sc={r.Sc:.3f} cm³; Mn={r.Mn:.3f} kN·m; "
               f"phi_b={phi_b}; Cb={Cb}" + _nota_convergencia(r.seccion_efectiva)),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("Cb", "Coeficiente de gradiente de momento", Cb, "-", simbolo_tex="C_b"),
            PasoCalculo("Fe", "Tensión crítica de pandeo elástico lateral-torsional", r.Fe, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-5", simbolo_tex="F_e"),
            PasoCalculo("Fc", "Tensión crítica de pandeo lateral-torsional", r.Fc, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-2/3/4", simbolo_tex="F_c"),
            PasoCalculo("Sc", "Módulo resistente efectivo (calculado a f=Fc)", r.Sc, "cm³", simbolo_tex="S_c"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", r.Mn, "kN·m", "CIRSOC 303 C.3.1.2.1-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )


def verificar_ltb_armada(
    perfil: PerfilCZ, lado_comprimido: str, Mu: float,
    ky: float, Ly: float, kt: float, Lt: float,
    armado: ConfiguracionArmado, Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — sección armada espalda-con-espalda",
    articulo: str = "CIRSOC 303 C.3.1.2.1 (aprox. built-up — ver advertencia)",
) -> ResultadoVerificacion:
    """
    Análogo a `verificar_ltb` para la sección ARMADA espalda-con-espalda —
    ver `resistencia_nominal_ltb_armada` y `ADVERTENCIA_LTB_ARMADA` (se
    agrega textualmente a `notas`, para que quede visible en el reporte).
    """
    r = resistencia_nominal_ltb_armada(perfil, lado_comprimido, ky, Ly, kt, Lt, armado, Cb)
    Md = phi_b * r.Mn
    ratio = abs(Mu) / Md if Md > 0 else float("inf")
    return ResultadoVerificacion(
        nombre=nombre,
        articulo=articulo,
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Mu),
        capacidad=Md,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado comprimido: {lado_comprimido}; Fe={r.Fe:.3f} kN/cm²; "
               f"Fc={r.Fc:.3f} kN/cm²; Sc={r.Sc:.3f} cm³; Mn={r.Mn:.3f} kN·m; "
               f"phi_b={phi_b}; Cb={Cb}. {ADVERTENCIA_LTB_ARMADA}"
               + _nota_convergencia(r.seccion_efectiva)),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("Cb", "Coeficiente de gradiente de momento", Cb, "-", simbolo_tex="C_b"),
            PasoCalculo("Fe", "Tensión crítica de pandeo elástico lateral-torsional", r.Fe, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-5 (sección armada, aprox. monolítica)", simbolo_tex="F_e"),
            PasoCalculo("Fc", "Tensión crítica de pandeo lateral-torsional", r.Fc, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-2/3/4", simbolo_tex="F_c"),
            PasoCalculo("Sc", "Módulo resistente efectivo (calculado a f=Fc)", r.Sc, "cm³", simbolo_tex="S_c"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", r.Mn, "kN·m", "CIRSOC 303 C.3.1.2.1-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )


def resistencia_nominal_ltb_tubo(
    perfil: PerfilCZ, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
) -> ResultadoLTB:
    """
    Análogo a `resistencia_nominal_ltb_armada` para la sección ARMADA "tubo"
    (`armado.tipo == TipoArmado.TUBO`, celda CERRADA): usa `bruta`/`torsion`
    de la celda cerrada (`geometria_seccion.propiedades_brutas_tubo`, con J
    de Bredt, y `torsion_seccion.propiedades_torsion_tubo`, x0=y0=0, Cw≈0) y
    la sección efectiva del ala tratada como borde libre
    (`seccion_efectiva.propiedades_efectivas_flexion_tubo`).

    Ver `ADVERTENCIA_TUBO`: el J de Bredt (órdenes de magnitud mayor que en
    sección abierta) hace que Fe resulte muy alto y esta verificación deje
    de gobernar frente a las demás — comportamiento esperado de una sección
    cerrada, no un bypass: se calcula con la misma fórmula general.
    """
    bruta = propiedades_brutas_tubo(perfil)
    torsion = propiedades_torsion_tubo(perfil)
    seccion_efectiva_fn = propiedades_efectivas_flexion_tubo
    return resistencia_nominal_ltb(
        perfil, lado_comprimido, ky, Ly, kt, Lt, Cb,
        bruta=bruta, torsion=torsion, doblemente_simetrica=True,
        seccion_efectiva_fn=seccion_efectiva_fn,
    )


def verificar_ltb_tubo(
    perfil: PerfilCZ, lado_comprimido: str, Mu: float,
    ky: float, Ly: float, kt: float, Lt: float,
    Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — sección armada tubo (celda cerrada)",
    articulo: str = "CIRSOC 303 C.3.1.2.1 (aprox. built-up cerrado — ver advertencia)",
) -> ResultadoVerificacion:
    """
    Análogo a `verificar_ltb_armada` para la sección ARMADA "tubo" — ver
    `resistencia_nominal_ltb_tubo` y `ADVERTENCIA_TUBO` (se agrega
    textualmente a `notas`, para que quede visible en el reporte).
    """
    r = resistencia_nominal_ltb_tubo(perfil, lado_comprimido, ky, Ly, kt, Lt, Cb)
    Md = phi_b * r.Mn
    ratio = abs(Mu) / Md if Md > 0 else float("inf")
    return ResultadoVerificacion(
        nombre=nombre,
        articulo=articulo,
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Mu),
        capacidad=Md,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado comprimido: {lado_comprimido}; Fe={r.Fe:.3f} kN/cm²; "
               f"Fc={r.Fc:.3f} kN/cm²; Sc={r.Sc:.3f} cm³; Mn={r.Mn:.3f} kN·m; "
               f"phi_b={phi_b}; Cb={Cb}. {ADVERTENCIA_TUBO}"
               + _nota_convergencia(r.seccion_efectiva)),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("Cb", "Coeficiente de gradiente de momento", Cb, "-", simbolo_tex="C_b"),
            PasoCalculo("Fe", "Tensión crítica de pandeo elástico lateral-torsional", r.Fe, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-5 (sección armada tubo, J de Bredt)", simbolo_tex="F_e"),
            PasoCalculo("Fc", "Tensión crítica de pandeo lateral-torsional", r.Fc, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-2/3/4", simbolo_tex="F_c"),
            PasoCalculo("Sc", "Módulo resistente efectivo (calculado a f=Fc)", r.Sc, "cm³", simbolo_tex="S_c"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", r.Mn, "kN·m", "CIRSOC 303 C.3.1.2.1-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )


# ---------------------------------------------------------------------------
#  C.3.1.4 — ala comprimida abulonada a la cubierta (tornillos en el valle
#  + arriostramiento D.3.2.1): mismo C.3.1.2.1, Lu = 2×separación de
#  tornillos medida según el eje del perfil.
# ---------------------------------------------------------------------------
def verificar_ltb_ala_comprimida_abulonada(
    perfil: PerfilCZ, lado_comprimido: str, Mu: float, separacion_tornillos: float,
    ky: float = 1.0, kt: float = 1.0, Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — ala comprimida abulonada a cubierta",
    bruta: PropiedadesBrutas | None = None,
    torsion: PropiedadesTorsion | None = None,
) -> ResultadoVerificacion:
    """
    Art. C.3.1.4: aplica C.3.1.2.1 tomando como longitud no arriostrada
    L = 2·`separacion_tornillos` (cm, distancia entre tornillos medida
    según el eje del perfil) para AMBOS términos (Ly y Lt: el reglamento
    no distingue, dice "considerando como longitud no arriostrada" a
    secas, aplicada a toda la fórmula C.3.1.2.1). Solo válido si la unión
    es con tornillos autoperforantes/autorroscantes en el VALLE del
    plegado y el arriostramiento del sistema de cubierta cumple D.3.2.1
    (no verificado por este código — condición de detalle constructivo,
    responsabilidad del usuario).
    """
    L = 2.0 * separacion_tornillos
    return verificar_ltb(
        perfil, lado_comprimido, Mu, ky=ky, Ly=L, kt=kt, Lt=L, Cb=Cb,
        plano=plano, phi_b=phi_b, nombre=nombre,
        articulo="CIRSOC 303 C.3.1.4", bruta=bruta, torsion=torsion,
    )


# ---------------------------------------------------------------------------
#  C.3.1.3 — factor R (ala TRACCIONADA fija a cubierta/revestimiento,
#  ala comprimida SIN arriostramiento lateral). Típicamente el caso de
#  SUCCIÓN de viento con panel abulonado a la cara superior.
# ---------------------------------------------------------------------------
# Tabla C.3-1 — valores de R para C o Z de UN SOLO TRAMO, según altura d [mm].
_TABLA_R_UN_TRAMO = (
    # (d_max_mm, {"C": R, "Z": R})
    (165.0, {"C": 0.70, "Z": 0.70}),
    (216.0, {"C": 0.65, "Z": 0.65}),
    (292.0, {"C": 0.40, "Z": 0.50}),
)
_R_CONTINUA = {"C": 0.60, "Z": 0.70}


def factor_R(perfil: PerfilCZ, continua: bool = False) -> float:
    """
    R, Tabla C.3-1 (un solo tramo) o R=0,60 (C continua) / 0,70 (Z
    continua) según el texto del art. C.3.1.3. `perfil.H` en cm -> se
    convierte a mm para comparar con la tabla (en mm).
    """
    if continua:
        return _R_CONTINUA[perfil.tipo]
    H_mm = perfil.H * 10.0
    if H_mm > 292.0:
        raise ValueError(
            f"H={H_mm:.0f} mm > 292 mm: fuera del rango de la Tabla C.3-1 "
            "para secciones de un solo tramo (art. C.3.1.3, condición (1))."
        )
    for d_max, valores in _TABLA_R_UN_TRAMO:
        if H_mm <= d_max:
            return valores[perfil.tipo]
    raise AssertionError("inalcanzable")  # pragma: no cover


def factor_correccion_aislacion(espesor_aislacion_mm: float) -> float:
    """r, art. C.3.1.3-2: r = 1,00 - 0,0004·ti (ti en mm de aislación de
    fibra de vidrio SIN comprimir). Multiplica a R cuando hay aislación
    entre la cubierta y la correa."""
    return 1.00 - 0.0004 * espesor_aislacion_mm


@dataclass(frozen=True)
class LimitesR:
    """
    Condiciones GEOMÉTRICAS del art. C.3.1.3 verificables a partir de
    `PerfilCZ` (subconjunto de las 15 condiciones del artículo — el resto
    son de detalle constructivo: tipo de tornillo/remache, aislación,
    separación de fijaciones, continuidad de desplazamiento lateral en
    apoyos, tipo de panel, etc. — responsabilidad del usuario, no
    verificables desde la geometría de la sección).
    """
    H_menor_292mm: bool
    esbeltez_alma_ok: bool       # 60 <= H/t <= 170 (H = altura total)
    relacion_H_B_ok: bool        # 2,8 <= H/B <= 4,5
    esbeltez_ala_ok: bool        # 16 <= ancho_plano_ala/t <= 43
    luz_ok: bool | None          # <= 10 m (None si no se indicó luz)
    solape_interior_ok: bool | None   # condición (6): solape >= 1.5·d en apoyos
                                       # interiores (None si no aplica: no es
                                       # correa continua, o no tiene apoyos
                                       # interiores — un solo tramo)

    @property
    def todas_ok(self) -> bool:
        return (self.H_menor_292mm and self.esbeltez_alma_ok and self.relacion_H_B_ok
                and self.esbeltez_ala_ok and (self.luz_ok is not False)
                and (self.solape_interior_ok is not False))


def _condicion_solape_interior_ok(perfil: PerfilCZ, geo: GeometriaPortico | None) -> bool | None:
    """Condición (6) del art. C.3.1.3: en cada apoyo INTERIOR de una correa
    continua, la longitud de solape debe ser >= 1,5·d (d = altura total del
    perfil, `perfil.H`). Devuelve `None` si no aplica (correa simple, o
    continua sin apoyos interiores — un único tramo)."""
    if geo is None or geo.condicion_apoyo != "continua":
        return None
    apoyos_interiores = range(1, geo.n_luces)   # 1..n_luces-1 (excluye extremos 0 y n_luces)
    if not apoyos_interiores:
        return None
    solape_por_apoyo = {s.apoyo_id: s.longitud for s in geo.solapes}
    d_min_m = 1.5 * (perfil.H / 100.0)   # perfil.H en cm -> m (Solape.longitud en m)
    return all(solape_por_apoyo.get(apoyo_id, 0.0) >= d_min_m for apoyo_id in apoyos_interiores)


def verificar_limites_R(
    perfil: PerfilCZ, luz_m: float | None = None, geo: GeometriaPortico | None = None,
) -> LimitesR:
    """Condiciones (1),(3),(4),(5),(6),(7) del art. C.3.1.3 (las geométricas).
    `geo`: si se pasa, habilita la condición (6) (solape en apoyos
    interiores, solo aplica a correa continua)."""
    anchos = _anchos_planos(perfil)
    # Condición (3): relación altura TOTAL / espesor (d/t, d = `perfil.H`,
    # como en AISI S100 D6.1.1) — no la altura plana del alma, que es la
    # esbeltez de C.3.2/B.1 y daría un rango corrido.
    h_t = perfil.H / perfil.t
    ala_t = anchos["ala"] / perfil.t
    return LimitesR(
        H_menor_292mm=perfil.H * 10.0 < 292.0,
        esbeltez_alma_ok=60.0 <= h_t <= 170.0,
        relacion_H_B_ok=2.8 <= (perfil.H / perfil.B) <= 4.5,
        esbeltez_ala_ok=16.0 <= ala_t <= 43.0,
        luz_ok=None if luz_m is None else luz_m <= 10.0,
        solape_interior_ok=_condicion_solape_interior_ok(perfil, geo),
    )


def verificar_flexion_ala_traccionada_R(
    perfil: PerfilCZ, lado_comprimido: str, Mu: float,
    continua: bool = False, factor_r_aislacion: float = 1.0,
    luz_m: float | None = None, geo: GeometriaPortico | None = None,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Flexión — ala traccionada fija a cubierta (factor R)",
) -> ResultadoVerificacion:
    """
    Mn = R·Se·Fy, art. C.3.1.3-1. `Se` es el módulo resistente de la
    sección EFECTIVA calculada a f=Fy (Procedimiento I, C.3.1.1 —
    IDÉNTICO al de `verif_flexion.py`, no depende de Fe/Fc: acá NO hay
    pandeo lateral-torsional propiamente dicho, el factor R ya absorbe
    empíricamente el efecto del ala libre). `lado_comprimido` es el ala
    SIN arriostrar (la que NO está fija a la cubierta) — la fija es
    siempre la opuesta, la traccionada.

    `luz_m`/`geo`: se pasan a `verificar_limites_R` para embeber el
    resultado de las condiciones geométricas (1),(3),(4),(5),(6),(7) del
    art. C.3.1.3 directamente en `notas` (antes solo se calculaban en
    `main.py` y se descartaban / quedaban solo como referencia textual).
    """
    R = factor_R(perfil, continua=continua) * factor_r_aislacion
    resultado_efectiva = propiedades_efectivas_flexion(perfil, lado_comprimido)  # f=Fy por defecto
    p = resultado_efectiva.propiedades
    Se = p.Sx_sup if lado_comprimido == "superior" else p.Sx_inf
    Fy = perfil.acero.Fy

    Mn = R * Se * Fy / 100.0
    Md = phi_b * Mn
    ratio = abs(Mu) / Md if Md > 0 else float("inf")
    limites = verificar_limites_R(perfil, luz_m=luz_m, geo=geo)
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.1.3",
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Mu),
        capacidad=Md,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado comprimido (libre): {lado_comprimido}; R={R:.3f}; "
               f"Se={Se:.3f} cm³; Mn={Mn:.3f} kN·m; phi_b={phi_b}. "
               f"Condiciones geométricas (1,3,4,5,6,7): H<292mm={limites.H_menor_292mm}, "
               f"60<=H/t<=170: {limites.esbeltez_alma_ok}, "
               f"2.8<=H/B<=4.5: {limites.relacion_H_B_ok}, "
               f"16<=ala/t<=43: {limites.esbeltez_ala_ok}, "
               f"solape>=1.5d en apoyos interiores: {limites.solape_interior_ok}, "
               f"luz<=10m: {limites.luz_ok}; TODAS OK: {limites.todas_ok}. "
               "Condiciones de detalle constructivo (tornillos, aislación, "
               "panel) NO verificadas por este código."
               + _nota_convergencia(resultado_efectiva)),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("R", "Factor R (reducción empírica por ala libre)", R, "-",
                        "CIRSOC 303 Tabla C.3-1" + (" (tramo continuo)" if continua else ""),
                        simbolo_tex="R"),
            PasoCalculo("Se", "Módulo resistente efectivo (calculado a f=Fy)", Se, "cm³", simbolo_tex="S_e"),
            PasoCalculo("Fy", "Tensión de fluencia del acero", Fy, "kN/cm²", simbolo_tex="F_y"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", Mn, "kN·m", "CIRSOC 303 C.3.1.3-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )
