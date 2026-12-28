"""
Diametros comerciales de conductal (cano) pluvial.

A diferencia de las bajantes, el conductal se calcula con el diametro nominal
tomado directamente como diametro hidraulico (asi lo hace la planilla de
origen: D = 160 mm -> A = pi*0.16^2/4). No se distingue nominal/interno.

El cano real tiene un poco menos: `interno_mm` da su diametro interno aproximado,
que se usa solo para avisar cuando un tramo verifica por el nominal pero no por
el interno (la capacidad de Manning va con d^(8/3): ~15 % menos).
"""

from __future__ import annotations

from . import bajantes as _bajantes


# Diametros comerciales de cano pluvial [mm], de menor a mayor.
DIAMETROS_COMERCIALES_MM: list[float] = [110, 160, 200, 250, 315, 355, 400]

# Relacion diametro/espesor de los canos de PVC de desague (SDR 41): e = D/41.
_SDR = 41.0


def diametros_comerciales() -> list[float]:
    """Diametros comerciales [mm] ordenados de menor a mayor."""
    return list(DIAMETROS_COMERCIALES_MM)


def interno_mm(diametro_mm: float) -> float:
    """Diametro interno aproximado [mm] del cano de nominal `diametro_mm`: el de la tabla de bajantes si esta, y si no
    D - 2e con el espesor de la serie SDR 41."""
    interno = _bajantes.DIAMETRO_INTERNO_MM.get(f"{diametro_mm:g}")
    return interno if interno is not None else diametro_mm * (1.0 - 2.0 / _SDR)
