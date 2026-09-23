"""
Capacidad hidraulica de bajantes pluviales verticales (flujo anular).

Fisica del problema
-------------------
Una bajante vertical NO trabaja a seccion llena como un canal. El agua que
entra desde la canaleta cae, se acelera y forma rapidamente un *flujo anular*:
una pelicula de agua adherida a la pared con un nucleo de aire en el centro.
La pelicula se acelera hasta que la friccion con la pared equilibra la
gravedad, alcanzando una velocidad y un espesor terminales (flujo uniforme).
Por eso NO se usa Manning a seccion llena (`core.manning`): la capacidad se
limita a un *factor de llenado* f = a/A (fraccion de la seccion ocupada por el
agua) que deja pasar el aire y evita el sifonamiento.

Ecuacion de Wyly-Eaton (EN 12056-3)
-----------------------------------
La capacidad limite de una bajante vertical se obtiene de la ecuacion de
Wyly-Eaton, adoptada por la norma EN 12056-3:

    Q_RWP = 2.5e-4 * k_B^(-1/6) * d^(8/3) * f^(5/3)          [l/s]

con:
    d   = diametro interno de la bajante                     [mm]
    k_B = rugosidad hidraulica de la pared                   [mm]
    f   = factor de llenado admisible (a/A)                  [-]

Los exponentes provienen de la teoria de flujo anular: 8/3 y 5/3 salen de
combinar la geometria de la pelicula con la resistencia tipo Manning, y el
1/6 sobre la rugosidad es la relacion de Strickler (n ~ k^(1/6)). El signo
negativo del exponente de k_B es fisico: a mayor rugosidad, menor capacidad.

Para el rango habitual en pluviales se recomienda f = 0.33 (bajante recta);
con quiebres/offsets importantes se baja a f = 0.20. La rugosidad por defecto
k_B = 0.25 mm es la que asume la Tabla 8 de la norma.

Referencia
----------
HR Wallingford, SR 620, "Manual for the Design of Roof Drainage Systems - a
guide to the use of European Standard EN 12056-3", ec. (10.1) y (10.2),
Tabla 8. Ecuacion original: Wyly & Eaton (NBS). Verificado: con k_B = 0.25 mm
y f = 0.33 se reduce a Q = 5.0e-5 * d^(8/3) (ec. 10.2 de la guia), que para
d = 100 mm da 10.7 l/s (coincide con la Tabla 8 de la norma).
"""

from __future__ import annotations
from dataclasses import dataclass


# Constante de la ecuacion de Wyly-Eaton para Q en l/s, d y k_B en mm.
CONSTANTE_WYLY_EATON = 2.5e-4

# Factor de llenado recomendado para bajante pluvial recta (a/A).
FACTOR_LLENADO_DEFECTO = 0.33

# Valores de factor de llenado recomendados por la norma, para mostrar como
# guia al usuario (el valor se ingresa a mano). El factor lo fija el proyecto
# segun el pais y el trazado; EN 12056-3 recomienda 0.33 para bajante recta.
FACTORES_RECOMENDADOS = (
    (0.33, "bajante recta, vertical sin quiebres (recomendado, UK/EN 12056-3)"),
    (0.20, "bajante con quiebres u offsets (a >= 10 grados de la horizontal)"),
)

# Rugosidad hidraulica por defecto (la que asume la Tabla 8 de EN 12056-3) [mm].
RUGOSIDAD_DEFECTO_MM = 0.25


@dataclass
class CapacidadBajante:
    """Capacidad limite de una bajante vertical por flujo anular."""
    diametro_mm: float        # d: diametro interno [mm]
    factor_llenado: float     # f = a/A [-]
    rugosidad_mm: float       # k_B [mm]
    caudal_ls: float          # Q_RWP [l/s]
    caudal_m3s: float         # Q_RWP [m3/s]


def capacidad(diametro_mm: float,
              factor_llenado: float = FACTOR_LLENADO_DEFECTO,
              rugosidad_mm: float = RUGOSIDAD_DEFECTO_MM) -> CapacidadBajante:
    """Caudal maximo que evacua una bajante vertical (Wyly-Eaton).

        Q_RWP = 2.5e-4 * k_B^(-1/6) * d^(8/3) * f^(5/3)   [l/s]
    """
    _validar_llenado(factor_llenado)
    if diametro_mm <= 0:
        raise ValueError("El diametro de la bajante debe ser mayor que cero.")
    if rugosidad_mm <= 0:
        raise ValueError("La rugosidad k_B debe ser mayor que cero.")

    q_ls = (CONSTANTE_WYLY_EATON
            * rugosidad_mm ** (-1.0 / 6.0)
            * diametro_mm ** (8.0 / 3.0)
            * factor_llenado ** (5.0 / 3.0))
    return CapacidadBajante(diametro_mm, factor_llenado, rugosidad_mm,
                            q_ls, q_ls / 1000.0)


def diametro_requerido(caudal_m3s: float,
                       factor_llenado: float = FACTOR_LLENADO_DEFECTO,
                       rugosidad_mm: float = RUGOSIDAD_DEFECTO_MM) -> float:
    """Diametro interno minimo [mm] para evacuar `caudal_m3s` (Wyly-Eaton).

    Invierte la ecuacion de capacidad:

        d = ( Q / (2.5e-4 * k_B^(-1/6) * f^(5/3)) )^(3/8)     [mm]

    Es el diametro *teorico* continuo; para construir hay que redondear al
    diametro comercial inmediato superior (ver `procedimientos.bajantes`).
    """
    _validar_llenado(factor_llenado)
    if caudal_m3s < 0:
        raise ValueError("El caudal a evacuar no puede ser negativo.")
    if rugosidad_mm <= 0:
        raise ValueError("La rugosidad k_B debe ser mayor que cero.")
    if caudal_m3s == 0:
        return 0.0

    q_ls = caudal_m3s * 1000.0
    base = (CONSTANTE_WYLY_EATON
            * rugosidad_mm ** (-1.0 / 6.0)
            * factor_llenado ** (5.0 / 3.0))
    return (q_ls / base) ** (3.0 / 8.0)


def _validar_llenado(f: float) -> None:
    if not 0 < f <= 1:
        raise ValueError("El factor de llenado f = a/A debe estar en (0, 1].")
