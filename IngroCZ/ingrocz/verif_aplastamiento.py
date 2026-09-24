"""
CIRSOC 303-2009, art. C.3.4.1 — Resistencia al pandeo localizado del alma
(aplastamiento / "web crippling") en almas SIN perforaciones. (C.3.4.2,
almas perforadas, no aplica a este proyecto — igual que C.3.2.2 en corte.)

    Pn = C·t²·Fy·senθ·(1 - CR·√(R/t))·(1 + CN·√(N/t))·(1 - Ch·√(h/t))   (C.3.4.1-1)

siendo Pn en kN, t/h/N/R en cm, Fy en MPa, con un factor de conversión de
unidades (10)⁻¹ en el reglamento (t²[cm²]·Fy[MPa] equivale a 100 veces el
resultado en N que da la fórmula "nativa" en mm/MPa; /1000 para pasar a kN
=> factor neto 100/1000 = 1/10). Con el convenio de unidades del proyecto
(`Acero.Fy` en kN/cm², y 1 kN/cm² = 10 MPa — ver nota de unidades en
`verif_flexion.py`/`verif_corte.py`) ese factor (10)⁻¹ se cancela EXACTO
contra la conversión kN/cm²→MPa: sustituyendo Fy[MPa] = Fy[kN/cm²]·10 en la
fórmula reglamentaria, (1/10)·10 = 1, y queda simplemente

    Pn[kN] = C·t²[cm²]·Fy[kN/cm²]·senθ·(1-CR√(R/t))·(1+CN√(N/t))·(1-Ch√(h/t))

sin ningún factor de conversión adicional (mismo patrón que en corte/flexión).

C, CR, CN, Ch, φw salen de las Tablas C.3-3 (perfiles C de alma simple) o
C.3-4 (perfiles Z de alma simple) según cuatro condiciones a elegir por el
usuario (detalle constructivo, no derivable de la geometría — mismo
principio que en `verif_ltb.py` para C.3.1.3/C.3.1.4):
    - `union_apoyo`: 'unida' (ala unida/atornillada al apoyo) o 'sin_unir'.
    - `caso_carga`: 'un_ala' o 'dos_alas' (según la distancia libre entre
      bordes de apoyo de cargas/reacciones adyacentes de sentido contrario
      sea > 1,5h o <= 1,5h respectivamente, art. C.3.4.1 texto).
    - `posicion`: 'extrema' (carga/reacción a <= 1,5h del extremo de la
      barra) o 'interior'.
Solo se implementan las filas "Alas rigidizadas o parcialmente rigidizadas"
de ambas tablas: el catálogo de este proyecto SIEMPRE tiene labio simple
(`PerfilCZ` es "de labio simple" por diseño, ver `dominio.py`), así que la
fila "Alas sin rigidizar" nunca aplica — decisión análoga a la de descartar
B.4.1 en Bloque 2 (ningún perfil del catálogo del usuario cae en ese caso).
Tampoco se implementan las Tablas C.3-2 (secciones armadas doble T), C.3-5
(secciones Galera) ni C.3-6 (tableros de almas múltiples): el proyecto solo
trabaja con perfiles C/Z de alma simple.
"""

from __future__ import annotations
import math
from dataclasses import dataclass

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .geometria_seccion import _anchos_planos

THETA_APOYO_GRADOS = 90.0  # correa apoyada plana sobre la estructura: caso estándar del proyecto


def altura_plana_alma(perfil: PerfilCZ) -> float:
    """h [cm]: altura de la parte plana del alma (B.1.1, excluye esquinas). Idéntico a verif_corte.py."""
    return _anchos_planos(perfil)["alma"]


# ---------------------------------------------------------------------------
#  TABLAS C.3-3 (perfiles C de alma simple) y C.3-4 (perfiles Z de alma
#  simple), filas "Alas rigidizadas o parcialmente rigidizadas" únicamente.
#  Clave: (union_apoyo, caso_carga, posicion) -> C, CR, CN, Ch, phi_w, Rt_max.
#  Notas de ambas tablas: válidas para h/t<=200, N/t<=210, N/h<=2,0, θ=90°.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _FilaTabla:
    C: float
    CR: float
    CN: float
    Ch: float
    phi_w: float
    Rt_max: float


TABLA_C33_PERFIL_C: dict[tuple[str, str, str], _FilaTabla] = {
    ("unida", "un_ala", "extrema"):    _FilaTabla(4.0, 0.14, 0.35, 0.02, 0.85, 9.0),
    ("unida", "un_ala", "interior"):   _FilaTabla(13.0, 0.23, 0.14, 0.01, 0.90, 5.0),
    ("unida", "dos_alas", "extrema"):  _FilaTabla(7.5, 0.08, 0.12, 0.048, 0.85, 12.0),
    ("unida", "dos_alas", "interior"): _FilaTabla(20.0, 0.10, 0.08, 0.031, 0.85, 12.0),
    ("sin_unir", "un_ala", "extrema"):    _FilaTabla(4.0, 0.14, 0.35, 0.02, 0.80, 5.0),
    ("sin_unir", "un_ala", "interior"):   _FilaTabla(13.0, 0.23, 0.14, 0.01, 0.90, 5.0),
    ("sin_unir", "dos_alas", "extrema"):  _FilaTabla(13.0, 0.32, 0.05, 0.04, 0.90, 3.0),
    ("sin_unir", "dos_alas", "interior"): _FilaTabla(24.0, 0.52, 0.15, 0.001, 0.80, 3.0),
}

TABLA_C34_PERFIL_Z: dict[tuple[str, str, str], _FilaTabla] = {
    ("unida", "un_ala", "extrema"):    _FilaTabla(4.0, 0.14, 0.35, 0.02, 0.85, 9.0),
    ("unida", "un_ala", "interior"):   _FilaTabla(13.0, 0.23, 0.14, 0.01, 0.90, 5.0),
    ("unida", "dos_alas", "extrema"):  _FilaTabla(9.0, 0.05, 0.16, 0.052, 0.85, 12.0),
    ("unida", "dos_alas", "interior"): _FilaTabla(24.0, 0.07, 0.07, 0.04, 0.80, 12.0),
    ("sin_unir", "un_ala", "extrema"):    _FilaTabla(5.0, 0.09, 0.02, 0.001, 0.85, 5.0),
    ("sin_unir", "un_ala", "interior"):   _FilaTabla(13.0, 0.23, 0.14, 0.01, 0.90, 5.0),
    ("sin_unir", "dos_alas", "extrema"):  _FilaTabla(13.0, 0.32, 0.05, 0.04, 0.90, 3.0),
    ("sin_unir", "dos_alas", "interior"): _FilaTabla(24.0, 0.52, 0.15, 0.001, 0.80, 3.0),
}


def _fila_tabla(perfil: PerfilCZ, union_apoyo: str, caso_carga: str, posicion: str) -> _FilaTabla:
    tabla = TABLA_C33_PERFIL_C if perfil.tipo == "C" else TABLA_C34_PERFIL_Z
    clave = (union_apoyo, caso_carga, posicion)
    if clave not in tabla:
        raise ValueError(
            f"combinación inválida union_apoyo={union_apoyo!r}, caso_carga={caso_carga!r}, "
            f"posicion={posicion!r}. Valores válidos: union_apoyo en "
            "('unida','sin_unir'), caso_carga en ('un_ala','dos_alas'), "
            "posicion en ('extrema','interior')."
        )
    return tabla[clave]


# ---------------------------------------------------------------------------
#  RESISTENCIA NOMINAL — art. C.3.4.1-1
# ---------------------------------------------------------------------------
def resistencia_nominal_aplastamiento(
    perfil: PerfilCZ, N: float, union_apoyo: str, caso_carga: str, posicion: str,
    theta_grados: float = THETA_APOYO_GRADOS, factor_capas: float = 1.0,
) -> float:
    """
    Pn [kN], art. C.3.4.1-1. `N` es la longitud real de apoyo [cm] (no menor
    que 2 cm, art. C.3.4.1). `theta_grados` es el ángulo entre el plano del
    alma y el plano de apoyo (45°<=θ<=90°; 90° = caso estándar de correa
    apoyada plana, ver `THETA_APOYO_GRADOS`).

    `factor_capas` (default 1.0): cantidad de chapas independientes que
    resisten en paralelo en la sección verificada (p.ej. 2.0 en una zona de
    solape, donde hay DOS perfiles superpuestos, cada uno con su propio
    espesor nominal `t`). Pn NO es lineal en `t` (hay términos en `t²` y
    raíces de `R/t`, `N/t`, `h/t`), así que la resistencia combinada de
    varias chapas se obtiene escalando linealmente Pn(t_nominal) por la
    cantidad de capas — NUNCA calculando Pn con un espesor `t` multiplicado
    (eso subestima/sobrestima el resultado; ver `perfil_con_espesor_doble`
    en `dominio.py`, que sigue siendo válido para propiedades de rigidez
    A/Ix/Iy/J pero NO para esta resistencia).
    """
    fila = _fila_tabla(perfil, union_apoyo, caso_carga, posicion)
    h, t, R = altura_plana_alma(perfil), perfil.t, perfil.R
    Fy = perfil.acero.Fy  # kN/cm² — ver nota de unidades en el encabezado del módulo
    theta = math.radians(theta_grados)
    return factor_capas * (
        fila.C * t ** 2 * Fy * math.sin(theta)
        * (1.0 - fila.CR * math.sqrt(R / t))
        * (1.0 + fila.CN * math.sqrt(N / t))
        * (1.0 - fila.Ch * math.sqrt(h / t))
    )


# ---------------------------------------------------------------------------
#  LÍMITES DE VALIDEZ (art. C.3.4.1 + notas de Tablas C.3-3/C.3-4)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimitesAplastamiento:
    """
    Condiciones de validez del art. C.3.4.1 y de las notas de las Tablas
    C.3-3/C.3-4, verificables a partir de `PerfilCZ` + `N` + `theta_grados`.
    No verifica las condiciones de detalle constructivo que definen QUÉ fila
    de tabla usar (unida/sin unir, un ala/dos alas, extrema/interior) — esas
    las elige el usuario según el caso real de apoyo, igual que en
    `verif_ltb.py::verificar_limites_R`.
    """
    esbeltez_alma_ok: bool     # h/t <= 200 (art. C.3.4.1, párrafo de "medios adecuados")
    N_minimo_ok: bool          # N >= 2 cm (art. C.3.4.1)
    esbeltez_N_ok: bool        # N/t <= 210 (nota Tablas C.3-3/C.3-4)
    relacion_N_h_ok: bool      # N/h <= 2,0 (nota Tablas C.3-3/C.3-4)
    esbeltez_R_ok: bool        # R/t <= límite de la fila de tabla usada
    theta_ok: bool             # 45° <= θ <= 90°

    @property
    def todas_ok(self) -> bool:
        return (self.esbeltez_alma_ok and self.N_minimo_ok and self.esbeltez_N_ok
                and self.relacion_N_h_ok and self.esbeltez_R_ok and self.theta_ok)


def verificar_limites_aplastamiento(
    perfil: PerfilCZ, N: float, union_apoyo: str, caso_carga: str, posicion: str,
    theta_grados: float = THETA_APOYO_GRADOS,
) -> LimitesAplastamiento:
    fila = _fila_tabla(perfil, union_apoyo, caso_carga, posicion)
    h, t, R = altura_plana_alma(perfil), perfil.t, perfil.R
    return LimitesAplastamiento(
        esbeltez_alma_ok=(h / t) <= 200.0,
        N_minimo_ok=N >= 2.0,
        esbeltez_N_ok=(N / t) <= 210.0,
        relacion_N_h_ok=(N / h) <= 2.0,
        esbeltez_R_ok=(R / t) <= fila.Rt_max,
        theta_ok=45.0 <= theta_grados <= 90.0,
    )


# ---------------------------------------------------------------------------
#  VERIFICACIÓN — Rn = φw·Pn
# ---------------------------------------------------------------------------
def verificar_aplastamiento(
    perfil: PerfilCZ, Pu: float, N: float, union_apoyo: str, caso_carga: str, posicion: str,
    theta_grados: float = THETA_APOYO_GRADOS, plano: str = "MAYORADA",
    nombre: str = "Aplastamiento del alma", factor_capas: float = 1.0,
) -> ResultadoVerificacion:
    """
    Verifica Pu <= φw·Pn (art. C.3.4.1). `Pu` es la carga concentrada o
    reacción requerida [kN] (típicamente una reacción de apoyo de
    `EnvolventeCorrea`/`ResultadoVigaContinua.reacciones`, ver
    `analisis_correa.py`), en valor absoluto. `N`, `union_apoyo`,
    `caso_carga`, `posicion` describen el apoyo real (detalle constructivo,
    responsabilidad del usuario — ver encabezado del módulo). `factor_capas`
    ver `resistencia_nominal_aplastamiento` — para una zona de solape, pasar
    `perfil` con espesor NOMINAL (no doblado) y `factor_capas=2.0`.
    """
    fila = _fila_tabla(perfil, union_apoyo, caso_carga, posicion)
    Pn = resistencia_nominal_aplastamiento(
        perfil, N, union_apoyo, caso_carga, posicion, theta_grados, factor_capas=factor_capas)
    Pd = fila.phi_w * Pn
    ratio = abs(Pu) / Pd if Pd > 0 else float("inf")
    limites = verificar_limites_aplastamiento(perfil, N, union_apoyo, caso_carga, posicion, theta_grados)
    h, t, R = altura_plana_alma(perfil), perfil.t, perfil.R
    tabla = "CIRSOC 303 Tabla C.3-3 (perfil C)" if perfil.tipo == "C" else "CIRSOC 303 Tabla C.3-4 (perfil Z)"
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.4.1",
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Pu),
        capacidad=Pd,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"tabla={'C.3-3 (perfil C)' if perfil.tipo == 'C' else 'C.3-4 (perfil Z)'}; "
               f"{union_apoyo}/{caso_carga}/{posicion}; C={fila.C}, CR={fila.CR}, "
               f"CN={fila.CN}, Ch={fila.Ch}; h/t={h / t:.1f}, N/t={N / t:.1f}, "
               f"N/h={N / h:.2f}, R/t={R / t:.2f} (límite {fila.Rt_max}); "
               f"Pn={Pn:.3f} kN; phi_w={fila.phi_w}. "
               f"Límites de validez OK: {limites.todas_ok}."),
        formula="Pu ≤ φw·Pn",
        formula_tex=r"P_u \leq \phi_w P_n",
        pasos=[
            PasoCalculo("C", "Coeficiente de la tabla", fila.C, "-", tabla, simbolo_tex="C"),
            PasoCalculo("CR", "Coeficiente de la tabla (R/t)", fila.CR, "-", tabla, simbolo_tex="C_R"),
            PasoCalculo("CN", "Coeficiente de la tabla (N/t)", fila.CN, "-", tabla, simbolo_tex="C_N"),
            PasoCalculo("Ch", "Coeficiente de la tabla (h/t)", fila.Ch, "-", tabla, simbolo_tex="C_h"),
            PasoCalculo("h/t", "Esbeltez del alma", h / t, "-", simbolo_tex=r"\frac{h}{t}"),
            PasoCalculo("N/t", "Esbeltez de la longitud de apoyo", N / t, "-", simbolo_tex=r"\frac{N}{t}"),
            PasoCalculo("N/h", "Relación longitud de apoyo / altura del alma", N / h, "-",
                        simbolo_tex=r"\frac{N}{h}"),
            PasoCalculo("Pn", "Resistencia nominal al aplastamiento", Pn, "kN", "CIRSOC 303 C.3.4.1-1",
                        simbolo_tex="P_n"),
            PasoCalculo("phi_w", "Factor de resistencia", fila.phi_w, "-", simbolo_tex=r"\phi_w"),
        ],
    )
