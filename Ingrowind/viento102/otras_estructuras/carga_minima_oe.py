"""Carga de viento de diseño mínima para "otras estructuras" (SPRFV).

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.8 "Cargas de viento de
diseño mínimas" (pág. Cap.4-120 del PDF): "La fuerza de viento de
diseño para otras estructuras no debe ser menor que 0,8 kN/m2
multiplicada por el área Af", aplicada horizontalmente sobre la
proyección vertical completa del edificio u otra estructura, como caso
de carga separado (se agrega a los demás casos del capítulo, no los
reemplaza).

Distinto del mínimo de Edificio (Art. 2.1.5,
``edificio_sprfv.carga_minima``): acá es un único valor (0,8 kN/m2) y
una única área (Af, proyección vertical total), sin la distinción
pared/cubierta ni la distinción edificio abierto/cerrado de aquel
artículo.
"""

from __future__ import annotations

from dataclasses import dataclass

PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2: float = 0.8


@dataclass(frozen=True)
class AdvertenciaCargaMinimaOE:
    mensaje: str
    articulo_ref: str = "Art. 4.8"


def verificar_carga_minima_oe(
    fuerza_horizontal_kn: float, area_proyectada_af_m2: float
) -> list[AdvertenciaCargaMinimaOE]:
    """Compara la fuerza horizontal total de diseño (paredes libres,
    carteles, otras estructuras) contra el mínimo del Art. 4.8 y
    devuelve una advertencia si el caso de carga mínima podría
    gobernar (sin modificar ningún resultado del ensamblado -- mismo
    criterio que ``edificio_sprfv.carga_minima.verificar_carga_minima``).
    """

    if area_proyectada_af_m2 <= 0:
        raise ValueError("area_proyectada_af_m2 debe ser positiva.")

    minimo_kn = PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2 * area_proyectada_af_m2
    if fuerza_horizontal_kn < minimo_kn:
        return [
            AdvertenciaCargaMinimaOE(
                f"La fuerza horizontal calculada ({fuerza_horizontal_kn:.2f} kN) es menor "
                f"que la carga mínima de diseño del Art. 4.8 ({minimo_kn:.2f} kN = "
                f"0,8 kN/m2 * Af). Debe usarse el mayor de los dos, aplicado como caso de "
                f"carga separado."
            )
        ]
    return []
