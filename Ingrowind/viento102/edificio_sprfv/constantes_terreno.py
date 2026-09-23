"""Constantes de exposición del terreno.

Fuente normativa: CIRSOC 102-25, Tabla 1.9-1 "Constantes de exposición del
terreno" (Cap. 1, pág. 30 del reglamento, verificada contra
Reglamento-CIRSOC-102-25.pdf).

Esta tabla es compartida por varios artículos del reglamento (no solo el
1.9 donde está impresa): la usan Art. 1.9.4/1.9.5 (factor de ráfaga G/Gf)
y Art. 1.13.1 (coeficiente de exposición Kz, Tabla 1.13-1, que se define
a partir de alpha y zg de esta misma tabla). Por eso se aísla en su
propio módulo en lugar de duplicarla.

Valores transcriptos y verificados literalmente del PDF:

Exposición | alpha | zg (m) | alpha_hat | b_hat | alpha_bar | b_bar | c | l_bar (m) | epsilon_bar | zmin (m)
B          | 7,5   | 1000   | 1/7,5     | 0,84  | 1/4,5     | 0,47  | 0,30 | 98     | 1/3,0       | 9,2
C          | 9,8   | 750    | 1/9,8     | 1,00  | 1/6,4     | 0,66  | 0,20 | 152    | 1/5,0       | 4,6
D          | 11,5  | 590    | 1/11,5    | 1,09  | 1/8,0     | 0,78  | 0,15 | 198    | 1/8,0       | 2,1
"""

from __future__ import annotations

from dataclasses import dataclass

from .tipos import CategoriaExposicion


@dataclass(frozen=True)
class ConstantesExposicion:
    """Fila de la Tabla 1.9-1 para una categoría de exposición dada.

    Nombres de campos en notación ASCII, mapeados a la notación del
    reglamento en el docstring de cada uno.
    """

    alpha: float
    """alpha: exponente de la ley potencial usado en Kz = 2,41 (z/zg)^(2/alpha)
    (Tabla 1.13-1, Art. 1.13.1)."""

    zg: float
    """zg: altura de gradiente, en m (Tabla 1.13-1, Art. 1.13.1)."""

    alpha_hat: float
    """alpha_hat (^alpha): inversa de alpha_3s, exponente del perfil de
    velocidad de ráfaga de 3 s (Art. 1.9.4, usado en V_hat_z)."""

    b_hat: float
    """b_hat (b^): parámetro del perfil de velocidad de ráfaga de 3 s
    (Art. 1.9.4)."""

    alpha_bar: float
    """alpha_bar (ᾱ): exponente de la ley potencial del perfil de
    velocidad media del viento (Art. 1.9.5, Ec. C 1.9-3)."""

    b_bar: float
    """b_bar (b̄): factor de ráfaga 1/F a 10 m (Art. 1.9.5, Ec. C 1.9-3)."""

    c: float
    """c: factor de intensidad de turbulencia a 10 m (Art. 1.9.4, Ec. 1.9-7)."""

    l_bar: float
    """l_bar (l̄): factor de escala de longitud integral de la turbulencia
    a 10 m, en m (Art. 1.9.4, Ec. 1.9-9)."""

    epsilon_bar: float
    """epsilon_bar (ε̄): exponente de la ley potencial del perfil de la
    escala de longitud integral de la turbulencia (Art. 1.9.4, Ec. 1.9-9)."""

    zmin: float
    """zmin: altura mínima equivalente, en m. Para edificios con h <= zmin,
    la altura equivalente z̄ se debe tomar como zmin (Nota al pie de
    Tabla 1.9-1)."""


_TABLA_1_9_1: dict[CategoriaExposicion, ConstantesExposicion] = {
    CategoriaExposicion.B: ConstantesExposicion(
        alpha=7.5,
        zg=1000.0,
        alpha_hat=1 / 7.5,
        b_hat=0.84,
        alpha_bar=1 / 4.5,
        b_bar=0.47,
        c=0.30,
        l_bar=98.0,
        epsilon_bar=1 / 3.0,
        zmin=9.2,
    ),
    CategoriaExposicion.C: ConstantesExposicion(
        alpha=9.8,
        zg=750.0,
        alpha_hat=1 / 9.8,
        b_hat=1.00,
        alpha_bar=1 / 6.4,
        b_bar=0.66,
        c=0.20,
        l_bar=152.0,
        epsilon_bar=1 / 5.0,
        zmin=4.6,
    ),
    CategoriaExposicion.D: ConstantesExposicion(
        alpha=11.5,
        zg=590.0,
        alpha_hat=1 / 11.5,
        b_hat=1.09,
        alpha_bar=1 / 8.0,
        b_bar=0.78,
        c=0.15,
        l_bar=198.0,
        epsilon_bar=1 / 8.0,
        zmin=2.1,
    ),
}


def obtener_constantes_exposicion(categoria: CategoriaExposicion) -> ConstantesExposicion:
    """Devuelve la fila de la Tabla 1.9-1 correspondiente a la categoría.

    Fuente: CIRSOC 102-25, Tabla 1.9-1.
    """

    return _TABLA_1_9_1[categoria]
