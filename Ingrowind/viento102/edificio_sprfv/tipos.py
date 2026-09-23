"""Tipos y enums compartidos por el núcleo de cálculo SPRFV - Edificio.

Fuente normativa: CIRSOC 102-25 (Reglamento Argentino de Acción del Viento
sobre las Construcciones, edición julio 2025), Capítulos 1 y 2.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CategoriaRiesgo(Enum):
    """Categoría de riesgo del edificio.

    Fuente: Art. 1.14.1, Tabla 1.14-1. Define únicamente qué mapa de
    velocidad básica de viento usar (Art. 1.5.1) y no debe influir en
    ningún otro cálculo del pipeline (a diferencia del Factor de
    Importancia de CIRSOC 102-2005, que sí afectaba la presión dinámica).
    """

    I = "I"
    II = "II"
    III = "III"
    IV = "IV"


class CategoriaExposicion(Enum):
    """Categoría de exposición del terreno.

    Fuente: Art. 1.7.3. La edición 2025 no define Categoría A (se removió
    respecto de ediciones anteriores; ver comentario C 1.7.3: para centros
    urbanos densos se recomienda el método del Capítulo 6 o, en su
    defecto, adoptar Exposición B).
    """

    B = "B"
    C = "C"
    D = "D"


class DireccionViento(Enum):
    """Dirección del viento respecto de la cumbrera del edificio.

    Fuente: Figura 2.4-1, que distingue explícitamente "Normal a la
    cumbrera" (viento perpendicular a la línea de cumbrera) de
    "Paralela a la cumbrera" (viento corriendo a lo largo de la
    cumbrera) para elegir la tabla de Cp de cubierta aplicable.
    """

    NORMAL_A_CUMBRERA = "normal_a_cumbrera"
    PARALELA_A_CUMBRERA = "paralela_a_cumbrera"


class ClasificacionCerramiento(Enum):
    """Clasificación de cerramiento del edificio.

    Fuente: Art. 1.10 (definición cualitativa) y Tabla 1.11-1
    (Art. 1.11, valores de GCpi), verificada contra imagen de pág. 58
    del PDF: la tabla define CUATRO clasificaciones, no tres.

    CORRECCIÓN al prompt de arranque: la lista de entradas del usuario
    decía "Clasificación de cerramiento: cerrado / parcialmente
    cerrado / abierto" (3 opciones). La Tabla 1.11-1 en realidad define
    4: Edificios abiertos, Edificios parcialmente abiertos, Edificios
    parcialmente cerrados y Edificios cerrados -- con GCpi distinto
    para cada una (0,00 / ±0,18 / ±0,55 / ±0,18 respectivamente; notar
    que "parcialmente abiertos" y "cerrados" comparten el mismo GCpi
    pero son criterios de clasificación distintos, Art. 1.10.1/1.10.2).
    Se agrega PARCIALMENTE_ABIERTO para cubrir el caso real.
    """

    ABIERTO = "abierto"
    PARCIALMENTE_ABIERTO = "parcialmente_abierto"
    PARCIALMENTE_CERRADO = "parcialmente_cerrado"
    CERRADO = "cerrado"


@dataclass(frozen=True)
class PlantaEdificio:
    """Dimensiones físicas fijas de la planta del edificio, más altura
    y ángulo de cubierta.

    Fuente: Art. 1.3, más la geometría de la Figura 2.4-1.

    FLAG de diseño (encontrado al implementar el Bloque 1f, ensamblado
    final): B y L del Art. 1.3 NO son medidas fijas del edificio, sino
    etiquetas que dependen de la dirección del viento que se esté
    analizando ("B = dimensión normal a la dirección del viento, L =
    dimensión paralela"). Como el SPRFV se calcula para las DOS
    direcciones normales (Art. 2.4.6), B y L se intercambian entre
    ambas. Por eso este dataclass usa nombres de campo fijos e
    independientes de la dirección (``dimension_cumbrera`` y
    ``dimension_normal_cumbrera``), y ``geometria_para_direccion``
    (más abajo) construye el ``GeometriaEdificio`` (B, L "de esa
    dirección") que consumen los módulos de los Bloques 1c y 1e.

    Supuesto de este núcleo: la cumbrera corre paralela a
    ``dimension_cumbrera`` (caso típico de cubierta a dos aguas). Para
    geometrías donde esto no aplique (p. ej. formas en L), este
    dataclass no alcanza y queda fuera de alcance.
    """

    dimension_cumbrera: float
    """Dimensión de la planta paralela a la línea de cumbrera, en m."""

    dimension_normal_cumbrera: float
    """Dimensión de la planta normal a la línea de cumbrera, en m
    (la profundidad que recorre el viento cuando sopla normal a la
    cumbrera)."""

    h: float
    """Altura media de cubierta, en m (Art. 1.3; para theta<=10°, es
    la altura del alero, ver Figura 2.4-1, Simbología)."""

    theta: float = 0.0
    """Ángulo de la cubierta respecto de la horizontal, en grados."""

    def __post_init__(self) -> None:
        if self.dimension_cumbrera <= 0 or self.dimension_normal_cumbrera <= 0 or self.h <= 0:
            raise ValueError("Las dimensiones de planta y h deben ser positivas.")
        if not (0 <= self.theta < 90):
            raise ValueError(
                f"theta (ángulo de cubierta respecto de la horizontal) debe estar en [0°, 90°): "
                f"se recibió {self.theta}°. Un valor >= 90° no corresponde a una cubierta a dos "
                f"aguas (posible error de tipeo)."
            )


@dataclass(frozen=True)
class GeometriaEdificio:
    """Geometría "orientada", en la notación B/L del Art. 1.3, para UNA
    dirección de viento dada.

    Fuente: Art. 1.3 "Simbología": B = dimensión horizontal medida
    normal a la dirección del viento; L = dimensión horizontal medida
    paralela a la dirección del viento; h = altura media de cubierta.

    No construir directamente a partir de medidas físicas fijas: usar
    ``geometria_para_direccion(planta, direccion)`` para obtener la
    instancia correcta según la dirección de viento en análisis (ver
    flag de diseño en ``PlantaEdificio``).
    """

    B: float
    L: float
    h: float
    theta: float = 0.0

    def __post_init__(self) -> None:
        if self.B <= 0 or self.L <= 0 or self.h <= 0:
            raise ValueError("B, L y h deben ser positivos.")
        if not (0 <= self.theta < 90):
            raise ValueError(
                f"theta (ángulo de cubierta respecto de la horizontal) debe estar en [0°, 90°): "
                f"se recibió {self.theta}°."
            )


def geometria_para_direccion(planta: PlantaEdificio, direccion: DireccionViento) -> GeometriaEdificio:
    """Deriva la geometría B/L (Art. 1.3) correspondiente a una
    dirección de viento, a partir de las dimensiones físicas fijas de
    la planta.

    - NORMAL_A_CUMBRERA: el viento recorre ``dimension_normal_cumbrera``
      (esa es L) y la cara de barlovento mide ``dimension_cumbrera``
      (esa es B).
    - PARALELA_A_CUMBRERA: se intercambian (B y L se invierten).
    """

    if direccion == DireccionViento.NORMAL_A_CUMBRERA:
        b, l = planta.dimension_cumbrera, planta.dimension_normal_cumbrera
    else:
        b, l = planta.dimension_normal_cumbrera, planta.dimension_cumbrera
    return GeometriaEdificio(B=b, L=l, h=planta.h, theta=planta.theta)
