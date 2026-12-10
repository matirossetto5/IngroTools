"""Comparación zona por zona del SPRFV de edificio entre CIRSOC 102-2005 y 102-25.

Núcleo puro: recibe las presiones ya ensambladas por cada edición (``ZonaPresion``) y las empareja por nombre de zona.
Las zonas que existen en una sola edición (p. ej. los casos de presión con Cp = −0,18 de la 2025, que la 2005 no tiene)
quedan con el otro lado vacío. La variación se mide sobre la magnitud de la carga (ver ``FilaComparacion.variacion_pct``).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..edificio_sprfv.ensamblado import ZonaPresion
from ..edificio_sprfv.tipos import DireccionViento


@dataclass(frozen=True)
class FilaComparacion:
    direccion: DireccionViento
    zona: str
    cp_2005: float | None
    cp_2025: float | None
    p_2005: float | None  # N/m²
    p_2025: float | None  # N/m²

    @property
    def variacion_pct(self) -> float | None:
        """Variación de la carga 2025 respecto de la 2005, en %: «+» = más carga en la 2025. Si ambas presiones tienen el
        mismo signo se compara la magnitud (una succión mayor da «+»); si cambian de signo, la diferencia algebraica
        (p2025 − p2005)/|p2005|. None si falta una edición o p2005 ≈ 0."""
        a, b = self.p_2005, self.p_2025
        if a is None or b is None or abs(a) < 1e-9:
            return None
        if a * b > 0:
            return (abs(b) - abs(a)) / abs(a) * 100.0
        return (b - a) / abs(a) * 100.0


def comparar(
    zonas_2005: dict[DireccionViento, list[ZonaPresion]], zonas_2025: dict[DireccionViento, list[ZonaPresion]]
) -> list[FilaComparacion]:
    """Empareja las zonas por dirección y nombre (en el orden de la 2025, con las exclusivas de la 2005 al final)."""

    filas: list[FilaComparacion] = []
    for d in DireccionViento:
        z05 = {z.nombre: z for z in zonas_2005.get(d, [])}
        z25 = {z.nombre: z for z in zonas_2025.get(d, [])}
        for nombre in list(z25) + [n for n in z05 if n not in z25]:
            a, b = z05.get(nombre), z25.get(nombre)
            filas.append(FilaComparacion(d, nombre, a and a.cp, b and b.cp, a and a.p_neta, b and b.p_neta))
    return filas


@dataclass(frozen=True)
class Envolvente:
    """Extremos de cada edición para una dirección: mayor presión (empuje) y mayor succión, en N/m²."""

    direccion: DireccionViento
    presion_2005: float
    presion_2025: float
    succion_2005: float
    succion_2025: float


def envolventes(filas: list[FilaComparacion]) -> list[Envolvente]:
    out = []
    for d in DireccionViento:
        f = [x for x in filas if x.direccion == d]
        p05 = [x.p_2005 for x in f if x.p_2005 is not None]
        p25 = [x.p_2025 for x in f if x.p_2025 is not None]
        out.append(Envolvente(d, max(p05, default=0.0), max(p25, default=0.0), min(p05, default=0.0), min(p25, default=0.0)))
    return out
