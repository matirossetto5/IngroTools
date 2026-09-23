"""
Exportacion de las memorias de calculo a Word (.docx).

Toma la memoria como lista de segmentos etiquetados (los mismos que produce
`reporte.memoria`, `reporte.memoria_bajantes` y `reporte.memoria_conductales`)
y arma un documento Word con estilos: titulos, secciones resaltadas, ecuaciones
con super/subindices reales y las lineas de datos en fuente monoespaciada para
conservar la alineacion de las tablas de texto.

`python-docx` es una dependencia **opcional**: se importa aca dentro (no en el
nucleo) y, si falta, se lanza un error claro con la instruccion de instalacion.
Instalar con:  pip install python-docx

Uso:
    from ingrohydra.reporte import word
    word.exportar([("Canales", segmentos_canal),
                   ("Bajantes", segmentos_baj)], "memoria.docx")
"""

from __future__ import annotations

from . import mathmarkup as mk


DISPONIBLE = True
try:                                   # python-docx es opcional
    import docx
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
except ImportError:                    # se resuelve al exportar, con mensaje claro
    DISPONIBLE = False


# Etiquetas cuyo contenido es marcado matematico (ver mathmarkup).
_MATH_TAGS = {"formula", "calculo", "resultado"}
# Etiquetas cuyo texto es preformateado (alineado con espacios): fuente mono.
_MONO_TAGS = {"dato", "nota", "bar", "secbar"}

_MONO = "Consolas"
_SERIF = "Cambria"

# color RGB por etiqueta (hex de la GUI).
_COLORES = {
    "titulo": "0D3B66", "seccion": "FFFFFF", "sub": "12507E",
    "formula": "7A869A", "calculo": "3A4A58", "resultado": "0B6E4F",
    "dato": "33424F", "nota": "9A7B2E", "ok": "1B7A3D", "nok": "B03030",
    "bar": "C3D0DD", "secbar": "8FB0CF",
}


def _requerir_docx() -> None:
    if not DISPONIBLE:
        raise RuntimeError(
            "La exportacion a Word requiere 'python-docx'. "
            "Instalar con: pip install python-docx")


def exportar(memorias: list[tuple[str, list[tuple[str, str]]]], ruta: str,
             titulo: str = "Ingrohydra - Memoria de calculo") -> str:
    """Escribe una o varias memorias (por secciones) en un .docx.

    `memorias` es una lista de pares (nombre, segmentos); cada bloque de
    segmentos se vuelca en orden, separado por un salto de pagina. `ruta` es el
    archivo destino. Devuelve la ruta escrita.
    """
    _requerir_docx()
    doc = docx.Document()
    _configurar_estilo_base(doc)

    for i, (_, segmentos) in enumerate(memorias):
        if i > 0:
            doc.add_page_break()
        for tag, texto in segmentos:
            _volcar_segmento(doc, tag, texto)

    doc.save(ruta)
    return ruta


# ------------------------------------------------------------------- interno
def _configurar_estilo_base(doc) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = _SERIF
    normal.font.size = Pt(10)


def _volcar_segmento(doc, tag: str, texto: str) -> None:
    if tag == "sep":
        doc.add_paragraph()
        return
    if not texto.strip():
        return

    if tag == "titulo":
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(texto.strip())
        run.bold = True
        run.font.size = Pt(14)
        _color(run, "titulo")
        return

    if tag == "seccion":
        p = doc.add_paragraph()
        run = p.add_run(texto.strip())
        run.bold = True
        run.font.size = Pt(11)
        _color(run, "seccion")
        _sombrear(p, "1A4D7A")
        return

    if tag == "sub":
        p = doc.add_paragraph()
        run = p.add_run(texto.strip())
        run.bold = True
        _color(run, "sub")
        return

    if tag in _MATH_TAGS:
        _volcar_math(doc, tag, texto)
        return

    # dato / nota / bar / secbar / ok / nok: texto plano preformateado.
    p = doc.add_paragraph()
    run = p.add_run(texto)
    run.font.name = _MONO
    run.font.size = Pt(9)
    if tag in ("ok", "nok"):
        run.bold = True
    _color(run, tag)


def _volcar_math(doc, tag: str, texto: str) -> None:
    """Vuelca una ecuacion con super/subindices reales (fuente serif)."""
    p = doc.add_paragraph()
    sangria = len(texto) - len(texto.lstrip(" "))
    if sangria:
        p.add_run(" " * sangria).font.name = _MONO
    for fragmento, estilo in mk.to_runs(texto.strip()):
        run = p.add_run(fragmento)
        run.font.name = _SERIF
        run.italic = True
        if estilo == "sup":
            run.font.superscript = True
        elif estilo == "sub":
            run.font.subscript = True
        if tag == "resultado":
            run.bold = True
        _color(run, tag)


def _color(run, tag: str) -> None:
    hex_ = _COLORES.get(tag)
    if hex_:
        run.font.color.rgb = RGBColor.from_string(hex_)


def _sombrear(parrafo, hex_fondo: str) -> None:
    """Pinta el fondo de un parrafo (sombreado) para las barras de seccion."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    pPr = parrafo._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fondo)
    pPr.append(shd)
