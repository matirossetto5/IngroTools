"""Ensamblado del SPRFV de edificios cerrados / parcialmente cerrados, CIRSOC 102-2005 (Art. 5.12.2.1).

p = q G Cp − qi (GCpi)  (Ec. 15), con q = qz en la pared a barlovento y qh en el resto, y qi = qh salvo la presión
interna positiva de un edificio parcialmente cerrado, donde qi = qz a la altura de la abertura más elevada
(se permite qh por conservadurismo). Devuelve los mismos ``ZonaPresion`` que el núcleo 2025, para poder compararlos.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..edificio_sprfv.ensamblado import ZonaPresion, _distancias_borde_por_defecto, calcular_presion_neta
from ..edificio_sprfv.tipos import ClasificacionCerramiento, DireccionViento, PlantaEdificio, geometria_para_direccion
from . import coeficientes_presion as cp05
from .constantes import ExposicionA05, gcpi_2005
from .presion_dinamica import calcular_qz_2005


def _qi(clasificacion: ClasificacionCerramiento, positivo: bool, qh: float, qz_abertura: float | None) -> float:
    parcial = clasificacion in (ClasificacionCerramiento.PARCIALMENTE_CERRADO, ClasificacionCerramiento.PARCIALMENTE_ABIERTO)
    return qz_abertura if (parcial and positivo and qz_abertura is not None) else qh


def _casos(clasificacion: ClasificacionCerramiento):
    pos, neg = gcpi_2005(clasificacion)
    return [("GCpi+", True, pos), ("GCpi-", False, neg)]


def ensamblar_edificio_2005(
    planta: PlantaEdificio,
    v: float,
    kzt: float | Mapping[DireccionViento, float],
    kd: float,
    i: float,
    exposicion: ExposicionA05,
    clasificacion: ClasificacionCerramiento,
    g: float,
    z_abertura: float | None = None,
    kzt_abertura: float | Mapping[DireccionViento, float] | None = None,
) -> dict[DireccionViento, list[ZonaPresion]]:
    """Presiones netas por zona para las dos direcciones de viento (normal y paralela a la cumbrera).

    ``kzt`` y ``kzt_abertura`` aceptan un escalar o un valor por dirección (Art. 5.7: el factor topográfico depende
    de la dirección del viento); ``kzt_abertura`` vacío = el de h. ``z_abertura``: altura de la abertura más
    elevada (qi positivo en edificios parcialmente cerrados); vacío = se toma qh (Art. 5.12.2.1, conservador)."""

    def por_dir(valor, d):
        return valor[d] if isinstance(valor, Mapping) else valor

    resultado: dict[DireccionViento, list[ZonaPresion]] = {}
    for direccion in DireccionViento:
        geo = geometria_para_direccion(planta, direccion)
        kzt_d = por_dir(kzt, direccion)
        kzt_ab = kzt_d if kzt_abertura is None else por_dir(kzt_abertura, direccion)
        qh = calcular_qz_2005(geo.h, v, kzt_d, kd, i, exposicion)
        qz_bl = qh  # sin estratificar la pared a barlovento por altura: qz en z = h (igual que el núcleo 2025)
        qz_ab = None if z_abertura is None else calcular_qz_2005(z_abertura, v, kzt_ab, kd, i, exposicion)

        sup = [
            ("Pared a barlovento", cp05.cp_pared_barlovento(), qz_bl, "Figura 3 (paredes) / Art. 5.12.2.1"),
            ("Pared a sotavento", cp05.cp_pared_sotavento(geo.L, geo.B), qh, "Figura 3 (paredes) / Art. 5.12.2.1"),
            ("Paredes laterales", cp05.cp_pared_lateral(), qh, "Figura 3 (paredes) / Art. 5.12.2.1"),
        ]
        if direccion == DireccionViento.NORMAL_A_CUMBRERA and geo.theta >= 10:
            bl = cp05.cp_cubierta_normal_cumbrera_barlovento(geo.theta, geo.h, geo.L)
            ref = "Figura 3 (cubiertas, normal a cumbrera θ≥10°) / Art. 5.12.2.1"
            sup.append(("Cubierta a barlovento - caso succión", bl.succion, qh, ref))
            if bl.presion > 0:  # los 0,0* son valores de interpolación, no un segundo caso de carga (Figura 3, nota)
                sup.append(("Cubierta a barlovento - caso presión", bl.presion, qh, ref))
            sup.append(("Cubierta a sotavento", cp05.cp_cubierta_normal_cumbrera_sotavento(geo.theta, geo.h, geo.L), qh, ref))
        else:
            ref = "Figura 3 (cubiertas, θ<10° o paralela a cumbrera) / Art. 5.12.2.1"
            for etiqueta, dist in _distancias_borde_por_defecto(geo.h, geo.L):
                c = cp05.cp_cubierta_zona_baja_pendiente(geo.h, geo.L, dist)
                sup.append((f"Cubierta, zona {etiqueta} - caso succión", c.succion, qh, ref))

        zonas: list[ZonaPresion] = []
        for nombre, cp, q, ref in sup:
            for etiqueta, positivo, gcpi in _casos(clasificacion):
                qi = _qi(clasificacion, positivo, qh, qz_ab)
                zonas.append(ZonaPresion(f"{nombre} ({etiqueta})", cp, q, qi, gcpi, calcular_presion_neta(q, g, cp, qi, gcpi), ref))
        resultado[direccion] = zonas
    return resultado
