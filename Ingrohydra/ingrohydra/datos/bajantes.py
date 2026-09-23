"""
Diametros comerciales de bajante pluvial (cano PVC).

La ecuacion de Wyly-Eaton (`core.bajante`) trabaja con el diametro *interno*
del cano, que es la seccion realmente disponible para el flujo anular. Por eso
la tabla asocia cada diametro *nominal* (como se pide el cano) con su diametro
interno de calculo.

Fuente: diametros nominales de cano PVC comerciales en Argentina para desague
pluvial (63, 75, 90, 110, 125, 160 y 200 mm). Los internos son valores tipicos
de serie liviana (IRAM 13351); varian con la marca y la serie, asi que se
documentan como aproximados y editables. Para un proyecto con un fabricante
definido, reemplazar los internos por los de su ficha tecnica.
"""

# diametro nominal (etiqueta comercial) -> diametro interno de calculo [mm]
DIAMETRO_INTERNO_MM = {
    "63": 59.2,
    "75": 70.6,
    "90": 84.6,
    "110": 103.6,
    "125": 117.6,
    "160": 150.6,
    "200": 190.2,
}


def diametros_comerciales() -> list[tuple[str, float]]:
    """Pares (nominal, interno_mm) ordenados de menor a mayor interno."""
    return sorted(DIAMETRO_INTERNO_MM.items(), key=lambda kv: kv[1])


def interno(nominal: str) -> float:
    """Diametro interno de calculo [mm] para un nominal comercial."""
    return DIAMETRO_INTERNO_MM[nominal]
