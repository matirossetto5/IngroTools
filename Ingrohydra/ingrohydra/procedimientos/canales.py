"""
Calculo hidraulico de canales abiertos (canaletas pluviales).

Tres geometrias, cada una con su area hidraulica A y perimetro mojado P;
la capacidad se obtiene con Manning (ver `core.manning`):

  - Rectangular:  A = b*y            P = b + 2*y
  - Trapezoidal:  A = (b + Z*y)*y    P = b + 2*y*sqrt(1 + Z^2)
  - Circular:     A = (theta - sin(theta))*D^2 / 8
                  P = theta*D/2         (con theta = angulo mojado, en rad)

El angulo mojado theta de la seccion circular se deriva del tirante relativo
y/D (grado de llenado):  theta = 2*acos(1 - 2*(y/D)).

Todas devuelven un `ResultadoCanal` con la geometria, la capacidad Q y la
velocidad V. La verificacion contra el caudal a evacuar se hace por separado
(ver `verificar`), para no acoplar el canal al aporte pluvial.
"""

from __future__ import annotations
from dataclasses import dataclass
import math


# Revancha (borde libre) por defecto para el desarrollo de chapa, en metros.
REVANCHA_DEFECTO = 0.03

# Ancho comercial de la chapa (rollo/hoja), en metros. El desarrollo de la
# canaleta conviene que sea un submultiplo de este ancho para no desperdiciar
# material: 1.22, 0.61, 0.406, 0.305, ... (= 1.22 / N piezas por chapa).
ANCHO_CHAPA_COMERCIAL = 1.22


def submultiplos_chapa(cantidad: int = 6) -> list[float]:
    """Anchos de desarrollo que aprovechan la chapa comercial (sin recorte).

    Devuelve 1.22, 0.61, 0.406, 0.305, ... = ANCHO_CHAPA_COMERCIAL / N.
    """
    return [ANCHO_CHAPA_COMERCIAL / k for k in range(1, cantidad + 1)]


def aprovecha_chapa(desarrollo: float, tolerancia: float = 0.003
                    ) -> tuple[bool, float, int]:
    """Analiza si el desarrollo aprovecha el ancho comercial de la chapa.

    Devuelve (ok, ideal, piezas):
      - ok: True si `desarrollo` es (aprox.) un submultiplo de 1.22 m.
      - ideal: submultiplo mas cercano [m] (ancho sugerido).
      - piezas: cuantas piezas de ese ancho salen de una chapa de 1.22 m.
    """
    if desarrollo <= 0:
        return True, desarrollo, 0
    piezas = max(round(ANCHO_CHAPA_COMERCIAL / desarrollo), 1)
    ideal = ANCHO_CHAPA_COMERCIAL / piezas
    return abs(desarrollo - ideal) <= tolerancia, ideal, piezas


@dataclass
class ResultadoCanal:
    """Geometria e hidraulica resuelta de un canal."""
    tipo: str                 # "rectangular" | "trapezoidal" | "circular"
    area: float               # A [m2]
    perimetro: float          # P [m]
    radio_hidraulico: float   # R [m]
    velocidad: float          # V [m/s]
    caudal: float             # Q [m3/s]
    desarrollo: float | None  # D: desarrollo de chapa a plegar [m] (o None)
    detalle: dict             # datos geometricos de entrada, para la memoria


def rectangular(base: float, tirante: float, pendiente: float, n: float,
                factor: float = 1.0, revancha: float = REVANCHA_DEFECTO,
                altura_izq: float | None = None, altura_der: float | None = None,
                pestana_izq: float = 0.0, pestana_der: float = 0.0
                ) -> ResultadoCanal:
    """Canal rectangular de base `base` y tirante `tirante` [m].

    Geometria constructiva de la canaleta (chapa plegada):

    - `altura_izq`, `altura_der`: altura de cada pared [m]. Pueden diferir (un
      lado mas alto que el otro). Por defecto (None) ambas valen
      `tirante + revancha` (canaleta simetrica).
    - `pestana_izq`, `pestana_der`: pestanas de fijacion en el borde superior
      de cada pared [m]. Suman al desarrollo pero no al area hidraulica.

    El desarrollo de chapa a plegar es la suma de todos los tramos plegados:

        D = pestana_izq + altura_izq + base + altura_der + pestana_der

    La revancha (borde libre) resulta de la pared mas baja: min(alturas) - y.
    """
    from ..core import manning
    _pos(base=base, tirante=tirante)
    if altura_izq is None:
        altura_izq = tirante + revancha
    if altura_der is None:
        altura_der = tirante + revancha
    if altura_izq < tirante or altura_der < tirante:
        raise ValueError("La altura de pared no puede ser menor que el tirante.")
    if pestana_izq < 0 or pestana_der < 0:
        raise ValueError("Las pestanas de fijacion no pueden ser negativas.")

    area = base * tirante
    perimetro = base + 2 * tirante
    radio = area / perimetro
    v = manning.velocidad(radio, pendiente, n)
    q = manning.caudal(area, radio, pendiente, n, factor=factor)
    desarrollo = pestana_izq + altura_izq + base + altura_der + pestana_der
    revancha_efectiva = min(altura_izq, altura_der) - tirante
    return ResultadoCanal(
        "rectangular", area, perimetro, radio, v, q, desarrollo,
        {"base": base, "tirante": tirante, "pendiente": pendiente,
         "n": n, "factor": factor, "altura_izq": altura_izq,
         "altura_der": altura_der, "pestana_izq": pestana_izq,
         "pestana_der": pestana_der, "revancha": revancha_efectiva})


def trapezoidal(base: float, tirante: float, talud: float, pendiente: float,
                n: float, factor: float = 1.0) -> ResultadoCanal:
    """Canal trapezoidal de base `base`, tirante `tirante` y talud `talud`.

    El talud Z es la relacion horizontal/vertical del lado inclinado
    (Z horizontal por cada unidad vertical).
    """
    from ..core import manning
    _pos(base=base, tirante=tirante)
    if talud < 0:
        raise ValueError("El talud Z no puede ser negativo.")
    area = (base + talud * tirante) * tirante
    perimetro = base + 2 * tirante * math.sqrt(1 + talud ** 2)
    radio = area / perimetro
    v = manning.velocidad(radio, pendiente, n)
    q = manning.caudal(area, radio, pendiente, n, factor=factor)
    ancho_superior = base + 2 * talud * tirante
    return ResultadoCanal(
        "trapezoidal", area, perimetro, radio, v, q, None,
        {"base": base, "tirante": tirante, "talud": talud,
         "ancho_superior": ancho_superior, "pendiente": pendiente,
         "n": n, "factor": factor})


def trapezoidal_por_ancho(base: float, ancho_superior: float, tirante: float,
                          pendiente: float, n: float, factor: float = 1.0
                          ) -> ResultadoCanal:
    """Trapezoidal definido por ancho superior T en vez de talud.

    Z = ((T - b) / 2) / y
    """
    if tirante <= 0:
        raise ValueError("El tirante debe ser mayor que cero.")
    talud = ((ancho_superior - base) / 2) / tirante
    return trapezoidal(base, tirante, talud, pendiente, n, factor=factor)


def circular(diametro: float, grado_llenado: float, pendiente: float, n: float,
             factor: float = 1.0) -> ResultadoCanal:
    """Canal/conducto circular a seccion parcial.

    `grado_llenado` = y/D, tirante relativo en (0, 1]. Para 1.0 (lleno) se
    usa el area total del circulo.
    """
    from ..core import manning
    if diametro <= 0:
        raise ValueError("El diametro debe ser mayor que cero.")
    if not 0 < grado_llenado <= 1:
        raise ValueError("El grado de llenado y/D debe estar en (0, 1].")

    if grado_llenado == 1:
        theta = 2 * math.pi
    else:
        theta = 2 * math.acos(1 - 2 * grado_llenado)
    area = (theta - math.sin(theta)) * diametro ** 2 / 8
    perimetro = theta * diametro / 2
    radio = area / perimetro
    v = manning.velocidad(radio, pendiente, n)
    q = manning.caudal(area, radio, pendiente, n, factor=factor)
    tirante = diametro * grado_llenado
    return ResultadoCanal(
        "circular", area, perimetro, radio, v, q, None,
        {"diametro": diametro, "grado_llenado": grado_llenado,
         "tirante": tirante, "theta_grados": math.degrees(theta),
         "pendiente": pendiente, "n": n, "factor": factor})


def verificar(caudal_canal: float, caudal_a_evacuar: float) -> bool:
    """True si el canal tiene capacidad para el caudal a evacuar."""
    return caudal_canal >= caudal_a_evacuar


def _pos(**valores: float) -> None:
    for nombre, v in valores.items():
        if v <= 0:
            raise ValueError(f"El parametro '{nombre}' debe ser mayor que cero.")
