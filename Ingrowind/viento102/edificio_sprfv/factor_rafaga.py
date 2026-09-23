"""Factor de efecto de ráfaga, G (rígido) y Gf (flexible).

Fuente normativa: CIRSOC 102-25, Art. 1.9 "Efectos de ráfaga" (Cap. 1,
pág. 39-51):

- Art. 1.9.1: introduce el valor por defecto G = 0,85 para edificios
  rígidos y anticipa Gf para flexibles.
- Art. 1.9.2 / 1.9.2.1 / 1.9.3: clasificación rígido/flexible mediante
  la frecuencia natural fundamental n1, y fórmulas de límite inferior
  aproximado na cuando no se dispone de un análisis (Ecs. 1.9-2 a 1.9-5).
- Art. 1.9.4: "Edificios y otras estructuras rígidos" -- cálculo
  alternativo completo de G (Ecs. 1.9-6 a 1.9-9).
- Art. 1.9.5: "Edificios u otras estructuras flexibles o dinámicamente
  sensibles" -- cálculo completo de Gf (Ecs. 1.9-10 a 1.9-16).

Todas las fórmulas de este módulo se verificaron numéricamente contra el
ejemplo de cálculo resuelto que trae el propio reglamento, Tabla C 1.9-1
"Ejemplo de cálculo: factores de efecto de ráfaga" (h=183 m, B=L=30 m,
Exposición B, V=51 m/s, n1=0,2 Hz, beta=0,01): reproduciendo ese ejemplo
paso a paso se obtuvo G=0,818 y Gf=1,162, coincidiendo con los valores
publicados (ver tests/test_bloque_1c.py). Esta verificación cruzada es
la exigida por el requisito no negociable 4 del prompt de arranque
("... o verificado contra un ejemplo del propio reglamento").

--------------------------------------------------------------------
FLAG explícito (requisito 6 del prompt): Gf depende fuertemente de datos
dinámicos (frecuencia natural n1, relación de amortiguamiento beta) que
el usuario puede no tener disponibles en una etapa preliminar. Este
módulo NO inventa un Gf por defecto (sería engañoso: Gf no tiene un
valor "típico" independiente de la estructura). En su lugar:

1. Si el usuario puede dar n1 y beta reales (de un análisis estructural),
   se usan tal cual.
2. Si no, se ofrece ``datos_dinamicos_conservadores()``, que:
   - Estima n1 mediante la fórmula de LÍMITE INFERIOR na del Art. 1.9.3
     (Ecs. 1.9-2 a 1.9-4 según el sistema estructural). El propio
     comentario C 1.9.2.1 explica por qué el límite inferior es la
     opción conservadora para viento: una frecuencia sobreestimada
     produce un Gf subestimado (no conservador).
   - Adopta beta = 0,01 (1 %), el valor más bajo de amortiguamiento
     estructural habitual (también el usado en el ejemplo resuelto del
     propio reglamento, Tabla C 1.9-1) -- menor amortiguamiento implica
     mayor respuesta resonante R y por lo tanto mayor Gf, del lado
     seguro.
   - Marca el resultado con ``es_supuesto=True`` para que quede
     trazado en el futuro reporte que estos NO son datos de un análisis
     estructural real, sino una simplificación conservadora.

La fórmula Cw para na de edificios con paredes de corte (parte final
del Art. 1.9.3, Ec. bajo 1.9-5) requiere geometría detallada de cada
pared de corte (Ai, Di, hi por muro) que el modelo de geometría de
edificio de este núcleo (B, L, h, theta) no captura. Queda
explícitamente PENDIENTE / fuera de alcance de este bloque.
--------------------------------------------------------------------
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from .constantes_terreno import obtener_constantes_exposicion
from .tipos import CategoriaExposicion, GeometriaEdificio

# Art. 1.9.4, Ec. 1.9-6/1.9-7: factores de pico, constantes para todos los
# edificios (rígidos y flexibles).
G_Q = 3.4
G_V = 3.4

G_RIGIDO_POR_DEFECTO: float = 0.85
"""Art. 1.9.1 / 1.9.4: valor único y conservador para edificios rígidos,
sin necesidad de cálculo."""


# --- Cantidades intermedias compartidas por G y Gf (Art. 1.9.4/1.9.5) ------


def altura_equivalente(geometria: GeometriaEdificio, categoria_exposicion: CategoriaExposicion) -> float:
    """z̄: altura equivalente de la estructura, en m.

    Fuente: Art. 1.9.4: "z̄ = 0,6h, pero no menor que zmin para todas
    las alturas h de edificios" (zmin de Tabla 1.9-1).
    """

    constantes = obtener_constantes_exposicion(categoria_exposicion)
    return max(0.6 * geometria.h, constantes.zmin)


def intensidad_turbulencia(z_barra: float, categoria_exposicion: CategoriaExposicion) -> float:
    """Iz̄: intensidad de la turbulencia a la altura equivalente z̄.

    Fuente: Art. 1.9.4, Ec. 1.9-7: Iz̄ = c*(10/z̄)^(1/6), con c de la
    Tabla 1.9-1.
    """

    c = obtener_constantes_exposicion(categoria_exposicion).c
    return c * (10.0 / z_barra) ** (1.0 / 6.0)


def longitud_escala_turbulencia(z_barra: float, categoria_exposicion: CategoriaExposicion) -> float:
    """Lz̄: escala de longitud integral de la turbulencia a la altura z̄.

    Fuente: Art. 1.9.4, Ec. 1.9-9: Lz̄ = l̄*(z̄/10)^ε̄, con l̄ y ε̄ de la
    Tabla 1.9-1.
    """

    constantes = obtener_constantes_exposicion(categoria_exposicion)
    return constantes.l_bar * (z_barra / 10.0) ** constantes.epsilon_bar


def respuesta_base(geometria: GeometriaEdificio, l_z_barra: float) -> float:
    """Q: respuesta de fondo (background response).

    Fuente: Art. 1.9.4, Ec. 1.9-8: Q = sqrt(1 / (1 + 0,63*((B+h)/Lz̄)^0,63)).
    Nota: usa (B+h) normal al viento, la corrección mencionada en el
    changelog de migración de Zonda respecto de la edición 2005.
    """

    razon = (geometria.B + geometria.h) / l_z_barra
    return math.sqrt(1.0 / (1.0 + 0.63 * razon**0.63))


def velocidad_media_horaria(
    z_barra: float, v: float, categoria_exposicion: CategoriaExposicion
) -> float:
    """V̄z̄: velocidad media horaria del viento, en m/s, a la altura z̄.

    Fuente: Art. 1.9.5, Ec. 1.9-16: V̄z̄ = b̄*(z̄/10)^ᾱ * V, con b̄ y ᾱ de
    la Tabla 1.9-1.
    """

    constantes = obtener_constantes_exposicion(categoria_exposicion)
    return constantes.b_bar * (z_barra / 10.0) ** constantes.alpha_bar * v


# --- Art. 1.9.4: factor de efecto de ráfaga G para edificios rígidos -------


def calcular_g_rigido() -> float:
    """G por defecto para edificios rígidos.

    Fuente: CIRSOC 102-25, Art. 1.9.1 / 1.9.4: G = 0,85.
    """

    return G_RIGIDO_POR_DEFECTO


def calcular_g_rigido_completo(
    geometria: GeometriaEdificio, v: float, categoria_exposicion: CategoriaExposicion
) -> float:
    """Cálculo alternativo (opcional, no obligatorio) de G para
    edificios rígidos.

    Fuente: CIRSOC 102-25, Art. 1.9.4, Ec. 1.9-6:
    G = 0,925 * (1 + 1,7*gQ*Iz̄*Q) / (1 + 1,7*gv*Iz̄).

    Verificado contra Tabla C 1.9-1 del reglamento (h=183, B=L=30,
    Exposición B, V=51 m/s): da G=0,818, coincide con el valor publicado.
    """

    z_barra = altura_equivalente(geometria, categoria_exposicion)
    i_z_barra = intensidad_turbulencia(z_barra, categoria_exposicion)
    l_z_barra = longitud_escala_turbulencia(z_barra, categoria_exposicion)
    q = respuesta_base(geometria, l_z_barra)

    numerador = 1.0 + 1.7 * G_Q * i_z_barra * q
    denominador = 1.0 + 1.7 * G_V * i_z_barra
    return 0.925 * numerador / denominador


# --- Art. 1.9.5: factor de efecto de ráfaga Gf para edificios flexibles ---


@dataclass(frozen=True)
class DatosDinamicos:
    """Datos dinámicos necesarios para calcular Gf.

    Fuente: CIRSOC 102-25, Art. 1.9.5.
    """

    frecuencia_natural: float
    """n1: frecuencia natural fundamental de la estructura, en Hz."""

    relacion_amortiguamiento: float
    """beta: relación de amortiguamiento crítico (p. ej. 0,01 para 1 %)."""

    es_supuesto_conservador: bool = False
    """True si estos valores provienen de ``datos_dinamicos_conservadores``
    (estimación de límite inferior + amortiguamiento mínimo habitual) y
    no de un análisis estructural real. Debe propagarse como advertencia
    en el futuro reporte de cálculo."""

    def __post_init__(self) -> None:
        if self.frecuencia_natural <= 0:
            raise ValueError("La frecuencia natural n1 debe ser positiva.")
        if not (0 < self.relacion_amortiguamiento < 1):
            raise ValueError("La relación de amortiguamiento beta debe estar en (0, 1).")


class SistemaEstructuralAproximado(Enum):
    """Sistemas estructurales contemplados por las fórmulas de
    frecuencia natural aproximada del Art. 1.9.3.

    No incluye "paredes de corte de hormigón o mampostería" (Ec. bajo
    1.9-5, que depende del factor Cw): esa fórmula requiere geometría
    detallada por muro (Ai, Di, hi) que el modelo de geometría de este
    núcleo (B, L, h, theta) no captura. Pendiente / fuera de alcance.
    """

    PORTICO_ACERO_MOMENTO = "portico_acero_momento"
    PORTICO_HORMIGON_MOMENTO = "portico_hormigon_momento"
    OTROS_SISTEMAS_RESISTENTES = "otros_sistemas_resistentes"


BETA_CONSERVADOR_POR_DEFECTO: float = 0.01
"""Art. C 1.9.5 / Tabla C 1.9-1: 1 %, el amortiguamiento estructural
habitual más bajo; usado en el propio ejemplo resuelto del reglamento.
Menor beta -> mayor respuesta resonante R -> mayor Gf (conservador)."""


def es_aplicable_frecuencia_aproximada(geometria: GeometriaEdificio) -> bool:
    """Condiciones del Art. 1.9.2.1 para poder usar la frecuencia
    natural aproximada na en lugar de un análisis: h < 90 m y
    h < 4*Lef. Con la geometría uniforme de este núcleo (un solo nivel
    de sección constante), Lef = L (Ec. 1.9-1 se reduce trivialmente).
    """

    return geometria.h < 90.0 and geometria.h < 4.0 * geometria.L


def estimar_frecuencia_natural_aproximada(
    sistema: SistemaEstructuralAproximado, geometria: GeometriaEdificio
) -> float:
    """na: límite inferior aproximado de la frecuencia natural, en Hz.

    Fuente: CIRSOC 102-25, Art. 1.9.3, Ecs. 1.9-2 a 1.9-4 (se excluye la
    Ec. bajo 1.9-5, de paredes de corte, ver docstring de
    ``SistemaEstructuralAproximado``).

    Requiere que se cumplan las condiciones del Art. 1.9.2.1
    (``es_aplicable_frecuencia_aproximada``); si no, levanta ValueError
    en lugar de devolver un valor no válido para la geometría dada.
    """

    if not es_aplicable_frecuencia_aproximada(geometria):
        raise ValueError(
            "La geometría no cumple las condiciones del Art. 1.9.2.1 "
            "(h < 90 m y h < 4*Lef) para usar la frecuencia natural "
            "aproximada na; se requiere un análisis estructural para n1."
        )

    h = geometria.h
    if sistema == SistemaEstructuralAproximado.PORTICO_ACERO_MOMENTO:
        return 8.58 / h**0.8  # Ec. 1.9-2
    if sistema == SistemaEstructuralAproximado.PORTICO_HORMIGON_MOMENTO:
        return 14.93 / h**0.9  # Ec. 1.9-3
    if sistema == SistemaEstructuralAproximado.OTROS_SISTEMAS_RESISTENTES:
        return 22.86 / h  # Ec. 1.9-4
    raise AssertionError(f"Sistema estructural no contemplado: {sistema}")


def datos_dinamicos_conservadores(
    sistema: SistemaEstructuralAproximado, geometria: GeometriaEdificio
) -> DatosDinamicos:
    """Estimación conservadora de (n1, beta) cuando no se dispone de un
    análisis dinámico real (ver flag explícito al inicio del módulo).

    Fuente: n1 vía Art. 1.9.3 (límite inferior), beta = 0,01 (ver
    ``BETA_CONSERVADOR_POR_DEFECTO``). Resultado marcado con
    ``es_supuesto_conservador=True``.
    """

    n1 = estimar_frecuencia_natural_aproximada(sistema, geometria)
    return DatosDinamicos(
        frecuencia_natural=n1,
        relacion_amortiguamiento=BETA_CONSERVADOR_POR_DEFECTO,
        es_supuesto_conservador=True,
    )


def _factor_reduccion(eta: float) -> float:
    """R_ (forma común de Rh, RB y RL), Ec. 1.9-15a:
    R_ = 1/eta - (1/(2*eta^2))*(1 - e^(-2*eta)).

    Límite eta -> 0: R_ -> 1 (se evalúa numéricamente solo para casos
    normales; eta=0 no ocurre con geometrías físicas h,B,L > 0).
    """

    return 1.0 / eta - (1.0 / (2.0 * eta**2)) * (1.0 - math.exp(-2.0 * eta))


def calcular_gf_flexible(
    geometria: GeometriaEdificio,
    v: float,
    categoria_exposicion: CategoriaExposicion,
    datos_dinamicos: DatosDinamicos,
) -> float:
    """Factor de efecto de ráfaga Gf para edificios flexibles o
    dinámicamente sensibles.

    Fuente: CIRSOC 102-25, Art. 1.9.5, Ec. 1.9-10:
    Gf = 0,925 * (1 + 1,7*Iz̄*sqrt(gQ²Q² + gR²R²)) / (1 + 1,7*gv*Iz̄).

    Verificado contra Tabla C 1.9-1 del reglamento (h=183, B=L=30,
    Exposición B, V=51 m/s, n1=0,2 Hz, beta=0,01): da Gf=1,162,
    coincide con el valor publicado (ver tests/test_bloque_1c.py).
    """

    n1 = datos_dinamicos.frecuencia_natural
    beta = datos_dinamicos.relacion_amortiguamiento

    z_barra = altura_equivalente(geometria, categoria_exposicion)
    i_z_barra = intensidad_turbulencia(z_barra, categoria_exposicion)
    l_z_barra = longitud_escala_turbulencia(z_barra, categoria_exposicion)
    q = respuesta_base(geometria, l_z_barra)
    v_z_barra = velocidad_media_horaria(z_barra, v, categoria_exposicion)

    # Ec. 1.9-11
    ln_term = math.log(3600.0 * n1)
    g_r = math.sqrt(2.0 * ln_term) + 0.577 / math.sqrt(2.0 * ln_term)

    # Ec. 1.9-14
    n_1_reducida = n1 * l_z_barra / v_z_barra

    # Ec. 1.9-13
    r_n = 7.47 * n_1_reducida / (1.0 + 10.3 * n_1_reducida) ** (5.0 / 3.0)

    # Ec. 1.9-15b
    eta_h = 4.6 * n1 * geometria.h / v_z_barra
    eta_b = 4.6 * n1 * geometria.B / v_z_barra
    eta_l = 15.4 * n1 * geometria.L / v_z_barra

    # Ec. 1.9-15a
    r_h = _factor_reduccion(eta_h)
    r_b = _factor_reduccion(eta_b)
    r_l = _factor_reduccion(eta_l)

    # Ec. 1.9-12
    r = math.sqrt((1.0 / beta) * r_n * r_h * r_b * (0.53 + 0.47 * r_l))

    # Ec. 1.9-10
    numerador = 1.0 + 1.7 * i_z_barra * math.sqrt((G_Q * q) ** 2 + (g_r * r) ** 2)
    denominador = 1.0 + 1.7 * G_V * i_z_barra
    return 0.925 * numerador / denominador
