"""Carga de viento de diseño mínima (advertencia, no reduce el cálculo).

Fuente normativa: CIRSOC 102-25, Art. 2.1.5 "Cargas de viento de diseño
mínimas" (Cap. 2, pág. 72): la carga de viento del SPRFV para un
edificio cerrado o parcialmente cerrado no debe ser menor que
0,75 kN/m2 por el área de pared, y 0,4 kN/m2 por el área de cubierta
(proyectadas sobre un plano vertical normal a la dirección del viento,
aplicadas simultáneamente). Para edificios abiertos, no menor que
0,75 kN/m2 por el área frontal Af.

Este artículo define un caso de carga MÍNIMO adicional y separado, no
un piso que deba aplicarse zona por zona: no corresponde recortar
(clip) los valores de presión de diseño calculados en ``ensamblado.py``
a este mínimo. Este módulo solo informa si el caso de carga mínima
podría gobernar, como advertencia, tal como indica el requisito 3 del
pipeline del prompt de arranque ("solo advertencia, no reduce el
cálculo").
"""

from __future__ import annotations

from dataclasses import dataclass

from .tipos import ClasificacionCerramiento

PRESION_MINIMA_PARED_KN_M2: float = 0.75
PRESION_MINIMA_CUBIERTA_KN_M2: float = 0.4
PRESION_MINIMA_EDIFICIO_ABIERTO_KN_M2: float = 0.75


@dataclass(frozen=True)
class AdvertenciaCargaMinima:
    mensaje: str
    articulo_ref: str = "Art. 2.1.5"


def verificar_carga_minima(
    clasificacion: ClasificacionCerramiento,
    fuerza_horizontal_paredes_kn: float,
    area_pared_proyectada_m2: float,
    fuerza_horizontal_cubierta_kn: float,
    area_cubierta_proyectada_m2: float,
    area_frontal_abierto_m2: float | None = None,
    fuerza_horizontal_abierto_kn: float | None = None,
) -> list[AdvertenciaCargaMinima]:
    """Compara la fuerza horizontal total obtenida del cálculo de
    diseño contra el mínimo del Art. 2.1.5 y devuelve advertencias si
    el caso de carga mínima podría gobernar (sin modificar ningún
    resultado del ensamblado).

    Para edificios cerrados/parcialmente cerrados, se evalúan
    ``fuerza_horizontal_paredes_kn`` y ``fuerza_horizontal_cubierta_kn``
    (proyectadas sobre un plano vertical normal al viento) contra sus
    mínimos respectivos, aplicados simultáneamente (Art. 2.1.5). Para
    edificios abiertos, se evalúa ``fuerza_horizontal_abierto_kn``
    contra 0,75 kN/m2 * ``area_frontal_abierto_m2``.
    """

    advertencias: list[AdvertenciaCargaMinima] = []

    if clasificacion == ClasificacionCerramiento.ABIERTO:
        if area_frontal_abierto_m2 is None or fuerza_horizontal_abierto_kn is None:
            raise ValueError(
                "Para edificios abiertos se requieren area_frontal_abierto_m2 "
                "y fuerza_horizontal_abierto_kn (Art. 2.1.5)."
            )
        minimo = PRESION_MINIMA_EDIFICIO_ABIERTO_KN_M2 * area_frontal_abierto_m2
        if fuerza_horizontal_abierto_kn < minimo:
            advertencias.append(
                AdvertenciaCargaMinima(
                    f"La fuerza de viento calculada ({fuerza_horizontal_abierto_kn:.2f} kN) "
                    f"es menor que la carga mínima de diseño del Art. 2.1.5 para edificios "
                    f"abiertos ({minimo:.2f} kN = 0,75 kN/m2 * Af). Debe usarse el mayor de "
                    f"los dos, aplicado como caso de carga separado."
                )
            )
        return advertencias

    minimo_pared = PRESION_MINIMA_PARED_KN_M2 * area_pared_proyectada_m2
    minimo_cubierta = PRESION_MINIMA_CUBIERTA_KN_M2 * area_cubierta_proyectada_m2

    if fuerza_horizontal_paredes_kn < minimo_pared:
        advertencias.append(
            AdvertenciaCargaMinima(
                f"La fuerza horizontal de paredes calculada ({fuerza_horizontal_paredes_kn:.2f} kN) "
                f"es menor que el mínimo del Art. 2.1.5 ({minimo_pared:.2f} kN = "
                f"0,75 kN/m2 * área de pared proyectada). Debe usarse el mayor de los dos, "
                f"aplicado simultáneamente con la carga mínima de cubierta, como caso de "
                f"carga separado."
            )
        )
    if fuerza_horizontal_cubierta_kn < minimo_cubierta:
        advertencias.append(
            AdvertenciaCargaMinima(
                f"La fuerza horizontal de cubierta calculada ({fuerza_horizontal_cubierta_kn:.2f} kN) "
                f"es menor que el mínimo del Art. 2.1.5 ({minimo_cubierta:.2f} kN = "
                f"0,4 kN/m2 * área de cubierta proyectada). Debe usarse el mayor de los dos, "
                f"aplicado simultáneamente con la carga mínima de pared, como caso de carga "
                f"separado."
            )
        )
    return advertencias
