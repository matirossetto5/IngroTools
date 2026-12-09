"""Factor topográfico, Kzt.

Fuente normativa: CIRSOC 102-25, Art. 1.8 "Efectos topográficos"
(Cap. 1, pág. 36-39): Art. 1.8.1 "Aumento de la velocidad del viento
sobre lomas, escarpas y colinas" (condiciones de aplicación) y
Art. 1.8.2 "Factor topográfico" (Ec. 1.8-1), junto con la Figura 1.8-1
"Factor topográfico, Kzt" y su continuación "Parámetros para aumento de
la velocidad sobre colinas y escarpas".

Verificado contra las páginas 37-38 del PDF (imagen, no solo texto
extraído: el texto plano venía con las columnas de la tabla de
parámetros desordenadas por el layout a dos columnas del documento,
así que se resolvió la ambigüedad renderizando esas páginas como
imagen y leyéndolas directamente).

--------------------------------------------------------------------
NOTA DE INTERPRETACIÓN NORMATIVA (flag explícito, requisito 6 del
prompt de arranque) -- discrepancia real detectada en el propio
reglamento entre sus dos tablas de la Figura 1.8-1:

- La tabla "Multiplicadores topográficos" (primer bloque de la Fig.
  1.8-1) da un valor de K1 tabulado en función de H/Lh y forma de
  colina, con la Nota 4 al pie: "Los multiplicadores deben ser usados
  para cualquier exposición" -- es decir, sin distinguir B/C/D.
- La tabla "Parámetros para aumento de la velocidad sobre colinas y
  escarpas" (segundo bloque, con la fórmula K1 = [K1/(H/Lh)] * H/Lh)
  sí discrimina el cociente K1/(H/Lh) por Exposición B/C/D, y estos
  tres valores son DISTINTOS entre sí (p. ej. lomas: B=1,30, C=1,45,
  D=1,55).
- Se verificó numéricamente que los valores tabulados en el primer
  bloque coinciden exactamente con el cálculo usando la columna de
  Exposición C del segundo bloque (p. ej. H/Lh=0,20, loma: tabla=0,29;
  1,45*0,20=0,29). No coinciden con B ni con D.

Esto es una inconsistencia interna del reglamento (la Nota 4 dice
"cualquier exposición" pero el valor tabulado en realidad es
específico de Exposición C). Ante esta ambigüedad, y siguiendo la
instrucción del prompt de marcar el supuesto explícitamente: este módulo implementa el cálculo
por FÓRMULA usando el cociente K1/(H/Lh) específico de la categoría de
exposición ingresada (columna B, C o D de la segunda tabla), en lugar
de la tabla genérica de "cualquier exposición". Es la opción más
precisa y la que usa toda la información que el reglamento brinda
para B y D (que la tabla genérica ignora). Para Exposición C ambos
caminos coinciden, así que no hay pérdida de precisión en ese caso.

K2 y K3 sí son independientes de la exposición (dependen solo de la
forma de la colina/escarpa y, para K2, del lado -- barlovento o
sotavento -- por el valor de mu). Esto se verificó reproduciendo la
tabla genérica con la fórmula y los mu/gamma de la segunda tabla, con
coincidencia exacta en todos los puntos comprobados.
--------------------------------------------------------------------
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from .tipos import CategoriaExposicion


class FormaTopografica(Enum):
    """Forma de la característica topográfica.

    Fuente: Figura 1.8-1 (tabla "Parámetros para aumento de la
    velocidad sobre colinas y escarpas"), tres formas contempladas.
    """

    LOMA_BIDIMENSIONAL = "loma_bidimensional"
    ESCARPA_BIDIMENSIONAL = "escarpa_bidimensional"
    COLINA_TRIDIMENSIONAL_AXIALSIMETRICA = "colina_tridimensional_axialsimetrica"


class PosicionCresta(Enum):
    """Lado de la cresta donde se ubica el edificio, respecto de la
    dirección del viento de diseño.

    Fuente: Figura 1.8-1, notación de x (distancia a barlovento o a
    sotavento desde la cresta) y de mu (factor de atenuación
    horizontal, distinto a barlovento y a sotavento).
    """

    BARLOVENTO = "barlovento"
    SOTAVENTO = "sotavento"


@dataclass(frozen=True)
class _ParametrosForma:
    """Fila de la tabla "Parámetros para aumento de la velocidad sobre
    colinas y escarpas" (Figura 1.8-1, continuación), verificada contra
    la imagen de la página 38 del PDF."""

    k1_sobre_hlh: dict[CategoriaExposicion, float]
    gamma: float
    mu_barlovento: float
    mu_sotavento: float


_PARAMETROS_POR_FORMA: dict[FormaTopografica, _ParametrosForma] = {
    FormaTopografica.LOMA_BIDIMENSIONAL: _ParametrosForma(
        k1_sobre_hlh={
            CategoriaExposicion.B: 1.30,
            CategoriaExposicion.C: 1.45,
            CategoriaExposicion.D: 1.55,
        },
        gamma=3.0,
        mu_barlovento=1.5,
        mu_sotavento=1.5,
    ),
    FormaTopografica.ESCARPA_BIDIMENSIONAL: _ParametrosForma(
        k1_sobre_hlh={
            CategoriaExposicion.B: 0.75,
            CategoriaExposicion.C: 0.85,
            CategoriaExposicion.D: 0.95,
        },
        gamma=2.5,
        mu_barlovento=1.5,
        mu_sotavento=4.0,
    ),
    FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA: _ParametrosForma(
        k1_sobre_hlh={
            CategoriaExposicion.B: 0.95,
            CategoriaExposicion.C: 1.05,
            CategoriaExposicion.D: 1.15,
        },
        gamma=4.0,
        mu_barlovento=1.5,
        mu_sotavento=1.5,
    ),
}


@dataclass(frozen=True)
class DatosTopograficos:
    """Datos de entrada para evaluar el factor topográfico Kzt.

    Fuente: Art. 1.8.1 y notación de la Figura 1.8-1.
    """

    forma: FormaTopografica
    ubicado_en_zona_valida: bool
    """Condición 1 del Art. 1.8.1: el edificio está en la mitad superior
    de la loma/colina, o cerca de la cresta de la escarpa, tal como
    exige la Figura 1.8-1. Es una verificación geométrica/visual que
    debe confirmar el usuario; este módulo no la deriva."""

    H: float
    """Altura de la colina o escarpa respecto del terreno a
    barlovento, en m (Art. 1.8.1, notación de Fig. 1.8-1)."""

    Lh: float
    """Distancia a barlovento desde la cresta hasta el punto donde la
    diferencia de elevación del terreno es H/2, en m."""

    x: float
    """Distancia horizontal (a barlovento o a sotavento, según
    ``posicion``) desde la cresta hasta el edificio, en m. Debe ser
    >= 0 (el signo lo da ``posicion``, no ``x``)."""

    posicion: PosicionCresta
    """Lado de la cresta en que se ubica el edificio."""

    z: float
    """Altura sobre el nivel del terreno local, en m."""

    def __post_init__(self) -> None:
        if self.H <= 0:
            raise ValueError("H (altura de la colina/escarpa) debe ser positiva.")
        if self.Lh <= 0:
            raise ValueError("Lh debe ser positiva.")
        if self.x < 0:
            raise ValueError(
                "x debe ser >= 0; el lado de la cresta se indica con 'posicion', no con el signo de x."
            )
        if self.z < 0:
            raise ValueError("z (altura sobre el terreno local) debe ser >= 0.")


def cumple_condiciones_efectos_topograficos(
    datos: DatosTopograficos, categoria_exposicion: CategoriaExposicion
) -> bool:
    """Evalúa las 3 condiciones del Art. 1.8.1 para incluir efectos
    topográficos. Si no se cumplen todas, corresponde Kzt = 1,0
    (Art. 1.8.2, último párrafo).

    Fuente: CIRSOC 102-25, Art. 1.8.1, condiciones 1-3.
    """

    condicion_1 = datos.ubicado_en_zona_valida
    condicion_2 = (datos.H / datos.Lh) >= 0.2

    altura_minima = 20.0 if categoria_exposicion == CategoriaExposicion.B else 5.0
    condicion_3 = datos.H >= altura_minima

    return condicion_1 and condicion_2 and condicion_3


def _h_sobre_lh_y_lh_efectivo(datos: DatosTopograficos) -> tuple[float, float]:
    """Aplica la Nota 2 de la Figura 1.8-1: para H/Lh > 0,5 se adopta
    H/Lh = 0,5 para K1, y se sustituye Lh por 2H para K2 y K3."""

    h_sobre_lh = datos.H / datos.Lh
    if h_sobre_lh > 0.5:
        return 0.5, 2.0 * datos.H
    return h_sobre_lh, datos.Lh


def calcular_k1(datos: DatosTopograficos, categoria_exposicion: CategoriaExposicion) -> float:
    """K1: factor de forma topográfica y máximo aumento de velocidad.

    Fuente: CIRSOC 102-25, Figura 1.8-1 (tabla "Parámetros para
    aumento de la velocidad..."), K1 = [K1/(H/Lh)] * (H/Lh), con el
    cociente específico de la categoría de exposición (ver nota de
    interpretación normativa al inicio del módulo) y el tope de
    H/Lh = 0,5 de la Nota 2.
    """

    h_sobre_lh, _ = _h_sobre_lh_y_lh_efectivo(datos)
    ratio = _PARAMETROS_POR_FORMA[datos.forma].k1_sobre_hlh[categoria_exposicion]
    return max(ratio * h_sobre_lh, 0.0)


def calcular_k2(datos: DatosTopograficos) -> float:
    """K2: reducción del aumento de velocidad con la distancia
    horizontal a la cresta.

    Fuente: CIRSOC 102-25, Figura 1.8-1, K2 = 1 - |x|/(mu * Lh), con mu
    dependiente de la forma y del lado (barlovento/sotavento), y Lh
    sustituido por 2H si H/Lh > 0,5 (Nota 2).
    """

    _, lh_efectivo = _h_sobre_lh_y_lh_efectivo(datos)
    parametros = _PARAMETROS_POR_FORMA[datos.forma]
    mu = (
        parametros.mu_barlovento
        if datos.posicion == PosicionCresta.BARLOVENTO
        else parametros.mu_sotavento
    )
    k2 = 1.0 - datos.x / (mu * lh_efectivo)
    return max(k2, 0.0)


def calcular_k3(datos: DatosTopograficos) -> float:
    """K3: reducción del aumento de velocidad con la altura sobre el
    terreno local.

    Fuente: CIRSOC 102-25, Figura 1.8-1, K3 = e^(-gamma * z / Lh), con
    Lh sustituido por 2H si H/Lh > 0,5 (Nota 2).
    """

    _, lh_efectivo = _h_sobre_lh_y_lh_efectivo(datos)
    gamma = _PARAMETROS_POR_FORMA[datos.forma].gamma
    k3 = math.exp(-gamma * datos.z / lh_efectivo)
    return max(k3, 0.0)


def calcular_kzt(
    datos: DatosTopograficos | None, categoria_exposicion: CategoriaExposicion
) -> float:
    """Factor topográfico Kzt.

    Fuente: CIRSOC 102-25, Art. 1.8.2, Ec. 1.8-1: Kzt = (1 + K1 K2 K3)^2.

    Si ``datos`` es None, o si no se cumplen las condiciones del
    Art. 1.8.1, se devuelve Kzt = 1,0 (Art. 1.8.2, último párrafo:
    "Si las condiciones del sitio de emplazamiento... no cumplen...
    entonces Kzt = 1,0").
    """

    if datos is None:
        return 1.0
    if not cumple_condiciones_efectos_topograficos(datos, categoria_exposicion):
        return 1.0

    k1 = calcular_k1(datos, categoria_exposicion)
    k2 = calcular_k2(datos)
    k3 = calcular_k3(datos)
    return (1.0 + k1 * k2 * k3) ** 2


# ----------------------------------------------------------------------------------- evaluación con detalle
@dataclass(frozen=True)
class EvaluacionKzt:
    """Resultado paso a paso de Kzt (para el asistente de la interfaz y la memoria)."""

    aplica: bool
    """False si no se cumplen las condiciones del Art. 1.8.1 (entonces Kzt = 1,0)."""

    motivos: tuple[str, ...]
    """Condiciones del Art. 1.8.1 que NO se cumplen."""

    notas: tuple[str, ...]
    h_sobre_lh: float
    """H/Lh usado para K1 (con el tope de 0,5 de la Nota 2)."""

    lh_efectivo: float
    """Lh usado para K2 y K3 (2H si H/Lh > 0,5, Nota 2)."""

    k1: float
    k2: float
    k3: float
    kzt: float


def evaluar_kzt(datos: DatosTopograficos, categoria_exposicion: CategoriaExposicion) -> EvaluacionKzt:
    """Kzt con el detalle de K1, K2, K3, las condiciones del Art. 1.8.1 que fallan y las notas aplicadas.

    Fuente: CIRSOC 102-25, Art. 1.8 y Fig. 1.8-1 (ver las funciones ``calcular_k*``). Si alguna condición no se
    cumple, ``kzt`` = 1,0 pero K1, K2 y K3 igual se informan (como referencia)."""

    h_sobre_lh, lh_efectivo = _h_sobre_lh_y_lh_efectivo(datos)
    motivos: list[str] = []
    if not datos.ubicado_en_zona_valida:
        motivos.append("Condición 1: el edificio debe estar en la mitad superior de la loma o colina, o cerca de la "
                       "cresta de la escarpa (Fig. 1.8-1).")
    if datos.H / datos.Lh < 0.2:
        motivos.append(f"Condición 2: H/Lh = {datos.H / datos.Lh:.3f} es menor que 0,2.")
    altura_minima = 20.0 if categoria_exposicion == CategoriaExposicion.B else 5.0
    if datos.H < altura_minima:
        motivos.append(f"Condición 3: H = {datos.H:g} m es menor que {altura_minima:g} m "
                       f"(exposición {categoria_exposicion.value}).")
    notas: list[str] = []
    if datos.H / datos.Lh > 0.5:
        notas.append(f"Nota 2 de la Fig. 1.8-1: H/Lh = {datos.H / datos.Lh:.2f} > 0,5; se usa H/Lh = 0,5 para K1 y "
                     f"Lh = 2H = {lh_efectivo:g} m para K2 y K3.")
    parametros = _PARAMETROS_POR_FORMA[datos.forma]
    mu = parametros.mu_barlovento if datos.posicion == PosicionCresta.BARLOVENTO else parametros.mu_sotavento
    if datos.x >= mu * lh_efectivo:
        notas.append(f"x = {datos.x:g} m ≥ μ·Lh = {mu * lh_efectivo:g} m: fuera de la zona de influencia, K2 = 0.")
    k1, k2, k3 = calcular_k1(datos, categoria_exposicion), calcular_k2(datos), calcular_k3(datos)
    kzt = calcular_kzt(datos, categoria_exposicion)
    return EvaluacionKzt(not motivos, tuple(motivos), tuple(notas), h_sobre_lh, lh_efectivo, k1, k2, k3, kzt)
