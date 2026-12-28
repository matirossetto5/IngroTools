"""
CIRSOC 303-2009, art. C.3.4.1 — Resistencia al pandeo localizado del alma
(aplastamiento / "web crippling") en almas SIN perforaciones.

    Pn = C·t²·Fy·senθ·(1 - CR·√(R/t))·(1 + CN·√(N/t))·(1 - Ch·√(h/t))   (C.3.4.1-1)

con Pn en kN, t/h/N/R en cm y Fy en kN/cm² (el factor (10)⁻¹ del reglamento es la
conversión desde MPa y no aparece).

Pn no es lineal con el espesor (t² y raíces de R/t, N/t y h/t), así que con más de un
perfil (sección armada o empalme) se calcula Pn de cada alma con SU espesor y se
multiplica por la cantidad de almas.

C, CR, CN, Ch, φw salen de las Tablas C.3-3 (perfiles C de alma simple) o
C.3-4 (perfiles Z de alma simple) según el detalle constructivo del apoyo:
    - `union_apoyo`: 'unida' (ala unida/atornillada al apoyo) o 'sin_unir'.
    - `caso_carga`: 'un_ala' o 'dos_alas' (según la distancia libre entre
      bordes de apoyo de cargas/reacciones adyacentes de sentido contrario
      sea > 1,5h o <= 1,5h respectivamente, art. C.3.4.1 texto).
    - `posicion`: 'extrema' (carga/reacción a <= 1,5h del extremo de la
      barra) o 'interior'. En una correa la da el apoyo de que se trate (ver
      `main.ConfigApoyo.posicion`).
Solo están las filas "Alas rigidizadas o parcialmente rigidizadas" de ambas tablas:
`PerfilCZ` siempre tiene labio. La Tabla C.3-2 (doble T armada con dos C) no se usa: la
sección espalda con espalda se verifica como dos almas simples independientes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .geometria_seccion import altura_plana_alma
from .seccion_calculo import SeccionCalculo
from .verif_corte import paso_n_perfiles

THETA_APOYO_GRADOS = 90.0  # correa apoyada plana sobre la estructura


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
    seccion: PerfilCZ | SeccionCalculo, N: float, union_apoyo: str, caso_carga: str, posicion: str,
    theta_grados: float = THETA_APOYO_GRADOS,
) -> float:
    """
    Pn [kN], art. C.3.4.1-1, suma de todas las almas de la sección. `N` es la
    longitud real de apoyo [cm] (no menor que 2 cm). `theta_grados`: ángulo entre el
    plano del alma y el de apoyo (45°<=θ<=90°).
    """
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    fila = _fila_tabla(perfil, union_apoyo, caso_carga, posicion)
    h, t = altura_plana_alma(perfil), perfil.t
    return seccion.n_perfiles * (
        fila.C * t ** 2 * perfil.acero.Fy * math.sin(math.radians(theta_grados))
        * (1.0 - fila.CR * math.sqrt(perfil.R / t))
        * (1.0 + fila.CN * math.sqrt(N / t))
        * (1.0 - fila.Ch * math.sqrt(h / t))
    )


def phi_w(perfil: PerfilCZ, union_apoyo: str, caso_carga: str, posicion: str) -> float:
    """φw de la fila de tabla que corresponde."""
    return _fila_tabla(perfil, union_apoyo, caso_carga, posicion).phi_w


# ---------------------------------------------------------------------------
#  LÍMITES DE VALIDEZ (art. C.3.4.1 + notas de Tablas C.3-3/C.3-4)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimitesAplastamiento:
    """
    Condiciones de validez del art. C.3.4.1 y de las notas de las Tablas
    C.3-3/C.3-4, verificables a partir de `PerfilCZ` + `N` + `theta_grados`.
    Qué fila de tabla usar (unida/sin unir, un ala/dos alas, extrema/interior) es
    detalle constructivo y no se puede comprobar desde la geometría.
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
    seccion: PerfilCZ | SeccionCalculo, Pu: float, N: float, union_apoyo: str, caso_carga: str, posicion: str,
    theta_grados: float = THETA_APOYO_GRADOS, plano: str = "MAYORADA",
    nombre: str = "Aplastamiento del alma",
) -> ResultadoVerificacion:
    """
    Verifica Pu <= φw·Pn (art. C.3.4.1). `Pu`: reacción o carga concentrada [kN], en
    valor absoluto. `N`, `union_apoyo`, `caso_carga` y `posicion` describen el apoyo
    (ver encabezado del módulo).
    """
    seccion = SeccionCalculo.de(seccion)
    perfil = seccion.perfil
    fila = _fila_tabla(perfil, union_apoyo, caso_carga, posicion)
    Pn = resistencia_nominal_aplastamiento(seccion, N, union_apoyo, caso_carga, posicion, theta_grados)
    limites = verificar_limites_aplastamiento(perfil, N, union_apoyo, caso_carga, posicion, theta_grados)
    h, t, R = altura_plana_alma(perfil), perfil.t, perfil.R
    tabla = f"Tabla {'C.3-3' if perfil.tipo == 'C' else 'C.3-4'} (perfil {perfil.tipo})"
    origen = f"CIRSOC 303 {tabla}"
    return ResultadoVerificacion.comparar(
        nombre, "CIRSOC 303 C.3.4.1", plano, Pu, fila.phi_w * Pn, unidad="kN",
        notas=(f"{tabla}; {union_apoyo}/{caso_carga}/{posicion}; C={fila.C}, CR={fila.CR}, "
               f"CN={fila.CN}, Ch={fila.Ch}; h/t={h / t:.1f}, N/t={N / t:.1f}, "
               f"N/h={N / h:.2f}, R/t={R / t:.2f} (límite {fila.Rt_max}); "
               f"Pn={Pn:.3f} kN; phi_w={fila.phi_w}. "
               f"Límites de validez: {'cumple' if limites.todas_ok else 'NO CUMPLE'}."),
        formula="Pu ≤ φw·Pn",
        formula_tex=r"P_u \leq \phi_w P_n",
        pasos=[
            PasoCalculo("C", "Coeficiente de la tabla", fila.C, "-", origen, simbolo_tex="C"),
            PasoCalculo("CR", "Coeficiente de la tabla (R/t)", fila.CR, "-", origen, simbolo_tex="C_R"),
            PasoCalculo("CN", "Coeficiente de la tabla (N/t)", fila.CN, "-", origen, simbolo_tex="C_N"),
            PasoCalculo("Ch", "Coeficiente de la tabla (h/t)", fila.Ch, "-", origen, simbolo_tex="C_h"),
            PasoCalculo("h/t", "Esbeltez del alma", h / t, "-", simbolo_tex=r"\frac{h}{t}"),
            PasoCalculo("N/t", "Esbeltez de la longitud de apoyo", N / t, "-", simbolo_tex=r"\frac{N}{t}"),
            PasoCalculo("N/h", "Relación longitud de apoyo / altura del alma", N / h, "-",
                        simbolo_tex=r"\frac{N}{h}"),
            *paso_n_perfiles(seccion, "almas"),
            PasoCalculo("Pn", "Resistencia nominal al aplastamiento", Pn, "kN", "CIRSOC 303 C.3.4.1-1",
                        simbolo_tex="P_n"),
            PasoCalculo("phi_w", "Factor de resistencia", fila.phi_w, "-", simbolo_tex=r"\phi_w"),
        ],
    )
