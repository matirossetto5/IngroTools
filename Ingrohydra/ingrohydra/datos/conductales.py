"""
Diametros comerciales de conductal (cano) pluvial y precios de referencia.

A diferencia de las bajantes, el conductal se calcula con el diametro nominal
tomado directamente como diametro hidraulico (asi lo hace la planilla de
origen: D = 160 mm -> A = pi*0.16^2/4). No se distingue nominal/interno.

Los **precios por metro** son valores de referencia tomados de la planilla
`PC - Pluvial.xlsx` (hoja "Conductuales", en pesos y a la fecha de esa
planilla). Son solo un punto de partida para el computo de costos: **cambian
con el mercado y el proveedor**, por lo que se documentan como editables. Para
un presupuesto real, reemplazar por la lista de precios vigente.
"""

from __future__ import annotations


# Diametros comerciales de cano pluvial [mm], de menor a mayor.
DIAMETROS_COMERCIALES_MM: list[float] = [110, 160, 200, 250, 315, 355, 400]

# Precio de referencia por metro lineal [$/m] segun la planilla de origen.
# El 110 no figuraba en la planilla; queda sin precio (se carga a mano).
PRECIO_POR_METRO: dict[float, float] = {
    160: 168.0,
    200: 307.0,
    250: 488.33,
    315: 824.33,
    355: 1229.17,
    400: 1561.33,
}


def diametros_comerciales() -> list[float]:
    """Diametros comerciales [mm] ordenados de menor a mayor."""
    return list(DIAMETROS_COMERCIALES_MM)


def precio_por_metro(diametro_mm: float) -> float | None:
    """Precio de referencia [$/m] de un diametro, o None si no esta cargado."""
    return PRECIO_POR_METRO.get(diametro_mm)
