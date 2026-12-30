"""Motor único de memorias de cálculo INGROMA (sin Qt).

Una memoria es un `Memoria` (título, datos de la obra, datos de entrada, resultados
principales y una lista de `Bloque`). Se exporta con el mismo formato desde cualquier
herramienta: `exportar_pdf`, `exportar_docx`, `a_html`, `a_texto`.
"""

from ingro_brand.memoria.modelo import Bloque, DatosProyecto, Memoria, MATEMATICOS, PREFORMATEADOS

__all__ = ["Bloque", "DatosProyecto", "Documento", "MATEMATICOS", "Memoria", "PREFORMATEADOS"]


def __getattr__(nombre):
    # `Documento` necesita matplotlib: se carga recién al pedirlo (la web arma el HTML y el texto sin él).
    if nombre == "Documento":
        from ingro_brand.memoria.documento_pdf import Documento
        return Documento
    raise AttributeError(f"module {__name__!r} has no attribute {nombre!r}")


def exportar_pdf(memoria, ruta):
    from ingro_brand.memoria.pdf import exportar_pdf as _f
    return _f(memoria, ruta)


def exportar_docx(memoria, ruta):
    from ingro_brand.memoria.docx_ import exportar_docx as _f
    return _f(memoria, ruta)


def a_html(memoria):
    from ingro_brand.memoria.html import bloques_a_html
    return bloques_a_html(memoria)


def a_texto(memoria):
    from ingro_brand.memoria.texto import a_texto as _f
    return _f(memoria)


def exportar_texto(memoria, ruta):
    from ingro_brand.memoria.texto import exportar_texto as _f
    return _f(memoria, ruta)


def figura_a_array(fig, dpi: int = 220):
    """Figura de matplotlib -> arreglo RGBA (fondo blanco, recortada), lista para un bloque `figura`."""
    from io import BytesIO

    import numpy as np
    from PIL import Image
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white", dpi=dpi)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGBA"))
