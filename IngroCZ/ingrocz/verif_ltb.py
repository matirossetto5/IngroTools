"""
CIRSOC 303-2009 — Pandeo lateral-torsional de correas C/Z.

Se evalúan SIEMPRE los dos sentidos de flexión:
  - GRAVEDAD: ala superior comprimida.
  - SUCCIÓN: ala inferior comprimida, que no tiene la cubierta que la sostenga; suele
    gobernar el diseño de la correa.

El reglamento da tres caminos según cómo esté fijada la cubierta, y el usuario elige en
cada sentido el que corresponde a su detalle constructivo:
  - C.3.1.2.1, caso general (`verificar_ltb`): ala comprimida libre entre tillas.
  - C.3.1.4 (`verificar_ltb_ala_comprimida_abulonada`): ala comprimida con tornillos en
    el valle de la chapa; C.3.1.2.1 con L = 2 × separación de tornillos.
  - C.3.1.3 (`verificar_flexion_ala_traccionada_R`): ala TRACCIONADA fija a la cubierta y
    comprimida libre; factor R empírico de la Tabla C.3-1.

--------------------------------------------------------------------------
CASO GENERAL — C.3.1.2.1
--------------------------------------------------------------------------
    Mn = Sc·Fc·(10)⁻³                                    (C.3.1.2.1-1)
    φb = 0,90

    Fe >= 2,78 Fy          -> Fc = Fy                                (C.3.1.2.1-2)
    2,78 Fy > Fe > 0,56 Fy -> Fc = (10/9)·Fy·(1 - 10·Fy/(36·Fe))     (C.3.1.2.1-3)
    Fe <= 0,56 Fy          -> Fc = Fe                                (C.3.1.2.1-4)

    Fe = (Cb·ro·A/Sf)·sqrt(σey·σt)      (x 0,5 si el perfil es Z)    (C.3.1.2.1-5)

    σey = π²E / (ky·Ly/ry)²                                          (C.3.1.2.1-8)
    σt  = (1/(A·ro²))·[G·J + π²·E·Cw/(kt·Lt)²]                       (C.3.1.2.1-9)
    ro² = rx² + ry² + x0²                 (ver `ro_centro_corte`)

Es el caso (a), "para flexión respecto del eje de simetría": en la C el eje x (fuerte) ES
el eje de simetría, y para la Z el reglamento indica la misma fórmula con el eje x
baricéntrico perpendicular al alma y el factor 0,5 por su simetría puntual.

Cb: gradiente de momento; tomar 1,0 es siempre conservador ("En todos los casos se permite
tomar Cb igual a la unidad"). `main.py` puede calcularlo por segmento entre arriostramientos.

Sf es el módulo de la sección BRUTA en la fibra comprimida; Sc, el de la sección EFECTIVA
calculada a f = Fc (no a Fy).

Unidades: E, G, Fy, Fe y Fc en kN/cm²; Sc·Fc sale en kN·cm y se divide por 100.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .dominio import (
    GeometriaPortico,
    PasoCalculo,
    PerfilCZ,
    PropiedadesBrutas,
    ResultadoVerificacion,
    TipoArmado,
)
from .geometria_seccion import anchos_planos
from .seccion_calculo import SeccionCalculo
from .seccion_efectiva import ResultadoSeccionEfectiva
from .torsion_seccion import PropiedadesTorsion
from .verif_corte import paso_n_perfiles
from .verif_flexion import modulo_efectivo_fuerte

PHI_B_LTB = 0.90

# Advertencias OBLIGATORIAS en toda verificación de LTB de una sección ARMADA: CIRSOC 303
# no trata "built-up members" y la sección se calcula como si fuera monolítica.
#
# En el tubo, además: J de Bredt sobre una celda sin los labios anidados
# (`geometria_seccion._celda_bredt_tubo`, subestima J) y anchos efectivos del ala como si
# tuviera un borde libre en vez de estar entre dos almas (`SeccionCalculo.efectiva`); las
# dos simplificaciones quedan del lado seguro. Con la J de una celda cerrada Fe es enorme y
# Fc satura en Fy: el pandeo lateral-torsional deja de gobernar, pero se calcula y se
# informa con la misma fórmula que en los demás casos.
ADVERTENCIAS_ARMADO = {
    TipoArmado.ESPALDA_ESPALDA: (
        "ADVERTENCIA: verificación de LTB para sección armada (espalda con espalda) "
        "usando Vlasov combinado como aproximación monolítica; CIRSOC 303 no cubre "
        "secciones armadas. Validar contra AISI S100 I1.4/I1.5 (esbeltez modificada, "
        "separación máxima de conectores) antes de construir."
    ),
    TipoArmado.TUBO: (
        "ADVERTENCIA: verificación de LTB para sección armada en tubo (celda cerrada) "
        "usando J de Bredt sobre una celda idealizada (sin los labios, lado seguro) y "
        "ancho efectivo del ala como borde libre (lado seguro; no es la placa entre dos "
        "almas de AISI S100 B4). CIRSOC 303 no cubre secciones cerradas armadas. Validar "
        "contra AISI S100 B4 antes de construir."
    ),
}


# ---------------------------------------------------------------------------
#  Propiedades geométricas combinadas (ro) — comunes a los tres artículos
# ---------------------------------------------------------------------------
def ro_centro_corte(bruta: PropiedadesBrutas, torsion: PropiedadesTorsion) -> float:
    """
    ro [cm]: radio de giro polar respecto del CENTRO DE CORTE, art. C.3.1.2.1-12:
    ro² = rx²+ry²+x0².

    rx, ry son "los radios de giro de la sección bruta respecto de los ejes PRINCIPALES
    baricéntricos": se usan I_max/I_min y no Ix/Iy (iguales solo si Ixy=0, la C).

    x0 es "la distancia entre el centro de corte y el baricentro SOBRE EL EJE PRINCIPAL
    x", y `torsion.x0`/`y0` están en los ejes LOCALES del perfil (x perpendicular al alma).
    En la C y la Z simétrica da igual; en una Z ANIDABLE (B≠B2) los principales están
    rotados `bruta.theta_p` (decenas de grados) y hay que proyectar antes de quedarse con
    la componente x:
        x0_principal =  x0·cos θ + y0·sin θ
    """
    rx = math.sqrt(bruta.I_max / bruta.area)
    ry = math.sqrt(bruta.I_min / bruta.area)
    theta = math.radians(bruta.theta_p)
    x0_principal = torsion.x0 * math.cos(theta) + torsion.y0 * math.sin(theta)
    return math.sqrt(rx * rx + ry * ry + x0_principal ** 2)


def _nota_convergencia(resultado_efectiva: ResultadoSeccionEfectiva) -> str:
    """Aviso si la iteración del ancho efectivo del alma (B.2.3) no convergió."""
    if resultado_efectiva.convergio:
        return ""
    return (" — ADVERTENCIA: la iteración de ancho efectivo NO convergió "
            f"(iteraciones={resultado_efectiva.iteraciones}); resultado a revisar")


# ---------------------------------------------------------------------------
#  C.3.1.2.1 — caso general
# ---------------------------------------------------------------------------
def tension_elastica_critica_Fe(
    seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
) -> float:
    """
    Fe [kN/cm²], art. C.3.1.2.1-5. `Ly`, `Lt` en cm: longitudes no arriostradas para
    flexión débil y para torsión (`GeometriaPortico` las da en metros).
    """
    seccion = SeccionCalculo.de(seccion)
    acero, bruta, torsion = seccion.perfil.acero, seccion.bruta, seccion.torsion
    ro = ro_centro_corte(bruta, torsion)
    Sf = bruta.Sx_sup if lado_comprimido == "superior" else bruta.Sx_inf

    sigma_ey = (math.pi ** 2 * acero.E) / (ky * Ly / bruta.ry) ** 2
    sigma_t = (1.0 / (bruta.area * ro ** 2)) * (
        acero.G * bruta.J + (math.pi ** 2 * acero.E * torsion.Cw) / (kt * Lt) ** 2
    )
    Fe = (Cb * ro * bruta.area / Sf) * math.sqrt(sigma_ey * sigma_t)
    return 0.5 * Fe if seccion.simetria_puntual else Fe


def tension_critica_Fc(Fe: float, Fy: float) -> float:
    """Fc [misma unidad que Fy], art. C.3.1.2.1-2/3/4."""
    if Fe >= 2.78 * Fy:
        return Fy
    if Fe > 0.56 * Fy:
        return (10.0 / 9.0) * Fy * (1.0 - (10.0 * Fy) / (36.0 * Fe))
    return Fe


@dataclass(frozen=True)
class ResultadoLTB:
    Mn: float                              # kN·m, de todas las secciones superpuestas
    Fe: float                              # kN/cm²
    Fc: float                              # kN/cm²
    Sc: float                              # cm³ (sección efectiva a f=Fc), de una sección
    seccion_efectiva: ResultadoSeccionEfectiva


def resistencia_nominal_ltb(
    seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
) -> ResultadoLTB:
    """Mn, art. C.3.1.2.1-1 (Mn = Sc·Fc, con Sc de la sección efectiva a f=Fc)."""
    seccion = SeccionCalculo.de(seccion)
    Fe = tension_elastica_critica_Fe(seccion, lado_comprimido, ky, Ly, kt, Lt, Cb)
    Fc = tension_critica_Fc(Fe, seccion.perfil.acero.Fy)
    Sc = modulo_efectivo_fuerte(seccion, lado_comprimido, Fc)
    return ResultadoLTB(Mn=seccion.capas * Sc * Fc / 100.0, Fe=Fe, Fc=Fc, Sc=Sc,
                        seccion_efectiva=seccion.efectiva(lado_comprimido, Fc))


def verificar_ltb(
    seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str, Mu: float,
    ky: float, Ly: float, kt: float, Lt: float, Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — ala comprimida libre",
    articulo: str = "CIRSOC 303 C.3.1.2.1",
) -> ResultadoVerificacion:
    """
    Verifica Mu <= φb·Mn con el ala comprimida libre entre arriostramientos (caso
    general). `articulo`: el que se informa, para las verificaciones que usan esta misma
    fórmula desde otro artículo (C.3.1.4). En una sección armada el artículo lleva la
    aclaración y las notas la advertencia de `ADVERTENCIAS_ARMADO`.
    """
    seccion = SeccionCalculo.de(seccion)
    r = resistencia_nominal_ltb(seccion, lado_comprimido, ky, Ly, kt, Lt, Cb)
    advertencia = ADVERTENCIAS_ARMADO.get(seccion.armado.tipo, "")
    if advertencia:
        articulo += " (sección armada, aprox. — ver advertencia)"
    capas = ([PasoCalculo("n", f"Secciones que resisten juntas ({seccion.detalle_perfiles})", seccion.capas, "-",
                          simbolo_tex="n")] if seccion.capas > 1 else [])
    return ResultadoVerificacion.comparar(
        nombre, articulo, plano, Mu, phi_b * r.Mn, unidad="kN·m",
        notas=(f"lado comprimido: {lado_comprimido}; Fe={r.Fe:.3f} kN/cm²; "
               f"Fc={r.Fc:.3f} kN/cm²; Sc={r.Sc:.3f} cm³; Mn={r.Mn:.3f} kN·m; "
               f"phi_b={phi_b}; Cb={Cb}" + (f". {advertencia}" if advertencia else "")
               + _nota_convergencia(r.seccion_efectiva)),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("Cb", "Coeficiente de gradiente de momento", Cb, "-", simbolo_tex="C_b"),
            PasoCalculo("Fe", "Tensión crítica de pandeo elástico lateral-torsional", r.Fe, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-5", simbolo_tex="F_e"),
            PasoCalculo("Fc", "Tensión crítica de pandeo lateral-torsional", r.Fc, "kN/cm²",
                        "CIRSOC 303 C.3.1.2.1-2/3/4", simbolo_tex="F_c"),
            PasoCalculo("Sc", "Módulo resistente efectivo (calculado a f=Fc)", r.Sc, "cm³", simbolo_tex="S_c"),
            *capas,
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
    seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str, Mu: float, separacion_tornillos: float,
    ky: float = 1.0, kt: float = 1.0, Cb: float = 1.0,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Pandeo lateral-torsional — ala comprimida abulonada a cubierta",
) -> ResultadoVerificacion:
    """
    Art. C.3.1.4: C.3.1.2.1 con longitud no arriostrada L = 2·`separacion_tornillos`
    (cm, distancia entre tornillos medida según el eje del perfil) para Ly y Lt. Solo
    vale si la unión es con tornillos autoperforantes o autorroscantes en el VALLE del
    plegado y el arriostramiento de la cubierta cumple D.3.2.1: condiciones de detalle
    constructivo que este código no puede comprobar.
    """
    L = 2.0 * separacion_tornillos
    return verificar_ltb(seccion, lado_comprimido, Mu, ky=ky, Ly=L, kt=kt, Lt=L, Cb=Cb,
                         plano=plano, phi_b=phi_b, nombre=nombre, articulo="CIRSOC 303 C.3.1.4")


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


@dataclass(frozen=True)
class LimitesR:
    """
    Condiciones GEOMÉTRICAS del art. C.3.1.3: las que se pueden comprobar con el
    perfil y la geometría de la correa. El resto de las 15 condiciones del artículo son
    de detalle constructivo (tornillos, aislación, separación de fijaciones, tipo de
    panel, etc.) y quedan a cargo del usuario.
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
    perfil, `perfil.H`). `None` si no aplica (correa simple)."""
    if geo is None or geo.condicion_apoyo != "continua":
        return None
    apoyos_interiores = range(1, geo.n_luces)   # excluye los extremos 0 y n_luces
    solape_por_apoyo = {s.apoyo_id: s.longitud for s in geo.solapes}
    d_min_m = 1.5 * (perfil.H / 100.0)   # perfil.H en cm -> m (Solape.longitud en m)
    return all(solape_por_apoyo.get(apoyo_id, 0.0) >= d_min_m for apoyo_id in apoyos_interiores)


def verificar_limites_R(
    perfil: PerfilCZ, luz_m: float | None = None, geo: GeometriaPortico | None = None,
) -> LimitesR:
    """Condiciones (1),(3),(4),(5),(6),(7) del art. C.3.1.3 (las geométricas).
    `geo`: si se pasa, habilita la condición (6) (solape en apoyos
    interiores, solo aplica a correa continua)."""
    anchos = anchos_planos(perfil)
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
    seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str, Mu: float,
    continua: bool = False,
    luz_m: float | None = None, geo: GeometriaPortico | None = None,
    plano: str = "MAYORADA", phi_b: float = PHI_B_LTB,
    nombre: str = "Flexión — ala traccionada fija a cubierta (factor R)",
) -> ResultadoVerificacion:
    """
    Mn = R·Se·Fy, art. C.3.1.3-1, con Se de la sección EFECTIVA a f=Fy (igual que
    C.3.1.1): el factor R ya incluye empíricamente el efecto del ala libre.
    `lado_comprimido` es el ala SIN arriostrar; la fija a la cubierta es la opuesta.

    `luz_m`/`geo`: para informar en las notas si se cumplen las condiciones geométricas
    del artículo (`verificar_limites_R`). `ValueError` en una sección armada: R es
    empírico y para un C o Z solo.
    """
    seccion = SeccionCalculo.de(seccion)
    if seccion.armado.es_armada:
        raise ValueError("El factor R (C.3.1.3) es para un perfil C o Z solo: no se aplica a una sección armada.")
    perfil = seccion.perfil
    R, Fy = factor_R(perfil, continua=continua), perfil.acero.Fy
    Se = modulo_efectivo_fuerte(seccion, lado_comprimido)
    Mn = seccion.capas * R * Se * Fy / 100.0
    limites = verificar_limites_R(perfil, luz_m=luz_m, geo=geo)
    condiciones = "; ".join(f"{texto}: {'—' if ok is None else 'cumple' if ok else 'NO CUMPLE'}" for texto, ok in (
        ("H<292 mm", limites.H_menor_292mm), ("60≤H/t≤170", limites.esbeltez_alma_ok),
        ("2,8≤H/B≤4,5", limites.relacion_H_B_ok), ("16≤ala/t≤43", limites.esbeltez_ala_ok),
        ("solape≥1,5·H en apoyos interiores", limites.solape_interior_ok), ("luz≤10 m", limites.luz_ok)))
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.1.3", plano, Mu, phi_b * Mn, unidad="kN·m",
        notas=(f"lado comprimido (libre): {lado_comprimido}; R={R:.3f}; "
               f"Se={Se:.3f} cm³; Mn={Mn:.3f} kN·m; phi_b={phi_b}. "
               f"Condiciones geométricas (1, 3 a 7) — {condiciones}. "
               f"TODAS: {'cumplen' if limites.todas_ok else 'NO CUMPLEN'}. "
               "Las condiciones de detalle constructivo (tornillos, aislación, panel) no se verifican."
               + _nota_convergencia(seccion.efectiva(lado_comprimido))),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("R", "Factor R (reducción empírica por ala libre)", R, "-",
                        "CIRSOC 303 " + ("C.3.1.3 (tramo continuo)" if continua else "Tabla C.3-1"),
                        simbolo_tex="R"),
            PasoCalculo("Se", "Módulo resistente efectivo (calculado a f=Fy)", Se, "cm³", simbolo_tex="S_e"),
            PasoCalculo("Fy", "Tensión de fluencia del acero", Fy, "kN/cm²", simbolo_tex="F_y"),
            *paso_n_perfiles(seccion, "perfiles"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", Mn, "kN·m", "CIRSOC 303 C.3.1.3-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )
