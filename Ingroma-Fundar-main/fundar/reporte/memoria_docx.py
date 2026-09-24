"""
Memoria de cálculo — salida en Word (.docx).

Complementa `memoria.py` (texto y PDF) con una tercera salida, reutilizando
la MISMA estructura del informe (`informe.segmentos`/`segmentos_combinada`)
para que texto, PDF y Word sean siempre consistentes entre sí: si se agrega
o cambia una sección en `informe.py`, las tres salidas la reflejan sin
duplicar lógica.

Las secciones ("Datos", "Combinaciones críticas", "Verificaciones que no
cumplen", "Bloque A/B/C", "Armaduras adoptadas") se vuelcan como encabezados
reales de Word (`Heading 1/2/3`), no como texto en negrita: así se ven en el
panel de navegación / esquema del documento y permiten generar un índice
automático (Referencias → Tabla de contenido) — es la forma de que "se
noten claramente las secciones" también al abrir el archivo, más allá del
formato visual.

Las fórmulas ("Expresión:" y los pasos con una fracción real, ver
`informe.marcar`) se insertan como imagen (mismo motor mathtext de
`reporte/matexpr.py` usado en el PDF), para que la memoria en Word muestre
las mismas ecuaciones tipo Word/Equation Editor que el PDF, en vez de texto
plano con "/".
"""

from __future__ import annotations

import functools
import logging
from io import BytesIO

from ..calculo.pipeline import ResultadoZapata
from ..calculo.combinada import ResultadoBaseCombinada
from .informe import (
    Informe, Run, construir_informe, segmentos, segmentos_combinada,
    texto_de_runs,
)
from .memoria import _ICONO_NEGRO, _LOGO_NEGRO, _resolver_logo

__all__ = ["memoria_docx", "memoria_docx_combinada", "memoria_docx_proyecto"]

logger = logging.getLogger(__name__)

# Misma paleta que memoria.py (reportlab usa "#rrggbb"; python-docx quiere
# "RRGGBB" sin numeral).
ACENTO = "4B5A28"
OK = "15803D"
MAL = "B91C1C"
MUTED = "6B7280"
TEXTO = "1F2937"
NARANJA = "B45309"
COMPRESION = "1D4ED8"

_COLOR_RUN = {
    "ok": OK, "fail": MAL, "muted": MUTED, "ref": MUTED,
    "reco_h": NARANJA, "compresion": COMPRESION, "traccion": NARANJA,
    "badge_ok": OK, "badge_fail": MAL, "paso_num": ACENTO,
}
_NEGRITA_RUN = {"dato", "checkname", "reco_h", "compresion", "traccion",
                "badge_ok", "badge_fail", "paso_num"}
_MONO_RUN = {"form", "paso_num"}
_ITALICA_RUN = {"ref"}

# Tamaño de fuente (pt) y color/negrita por defecto de cada estilo de
# PÁRRAFO (equivalente a `_estilos_parrafo()` en memoria.py), aplicados a
# los runs que no traen su propio estilo (p. ej. texto "normal").
_FONTSIZE_PARRAFO = {
    "titulo": 20, "subtitulo": 10.5, "estado": 12, "seccion": 15,
    "sub": 11.5, "indent": 10, "dato": 10, "check": 13.5, "reco": 10,
    "paso": 10, "normal": 10,
}
_COLOR_PARRAFO = {"titulo": ACENTO, "subtitulo": MUTED, "seccion": ACENTO}
_BOLD_PARRAFO = {"titulo", "estado", "seccion", "sub", "check"}
_HEADING_STYLE = {"seccion": "Heading 1", "sub": "Heading 2", "check": "Heading 3"}
_INDENT_MM = {"indent": 6, "dato": 6, "reco": 6, "paso": 10, "sub": 3}


def _mm_a_emu(mm: float) -> int:
    from docx.shared import Mm
    return int(Mm(mm))


def _borde_superior_parrafo(paragraph) -> None:
    """Filete horizontal fino arriba del párrafo (equivalente al `HRFlowable`
    del PDF que separa cada tarjeta de verificación)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    top.set(qn("w:val"), "single")
    top.set(qn("w:sz"), "6")
    top.set(qn("w:space"), "6")
    top.set(qn("w:color"), MUTED)
    p_bdr.append(top)
    p_pr.append(p_bdr)


def _aplicar_estilo_run(run, r: Run, estilo_p: str) -> None:
    from docx.shared import Pt, RGBColor

    fontsize = _FONTSIZE_PARRAFO.get(estilo_p, 10)
    if r.estilo == "paso_num":
        fontsize += 2
    run.font.size = Pt(fontsize)
    if r.estilo == "sub":
        run.font.subscript = True
    elif r.estilo == "sup":
        run.font.superscript = True
    if r.estilo in _MONO_RUN:
        run.font.name = "Consolas"
    color = _COLOR_RUN.get(r.estilo) or _COLOR_PARRAFO.get(estilo_p)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    if r.estilo in _NEGRITA_RUN or estilo_p in _BOLD_PARRAFO:
        run.bold = True
    if r.estilo in _ITALICA_RUN:
        run.italic = True


def _agregar_parrafo(doc, estilo_p: str, runs: list[Run]):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt

    style = _HEADING_STYLE.get(estilo_p)
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    if estilo_p == "titulo":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
    if estilo_p == "check":
        _borde_superior_parrafo(p)
        p.paragraph_format.space_before = Pt(10)
    if estilo_p in _INDENT_MM:
        p.paragraph_format.left_indent = Mm(_INDENT_MM[estilo_p])
    if estilo_p in ("indent", "dato", "reco", "paso"):
        p.paragraph_format.space_after = Pt(2)
    if not runs:
        p.add_run("")
    for r in runs:
        run = p.add_run(r.texto)
        _aplicar_estilo_run(run, r, estilo_p)
    return p


def _agregar_segmento_con_formulas(doc, estilo_p: str, runs: list[Run]) -> None:
    """Como `_agregar_parrafo`, pero cuando el segmento trae una fracción
    real (`Run.bloque`/`Run.tex`) inserta esa fracción como imagen aparte
    (numerador/denominador apilados), igual que `_flowables_formula` en el
    PDF — el texto narrativo alrededor queda en párrafos normales."""
    from . import matexpr
    from docx.shared import Emu, Mm, Pt

    ancho_max = _mm_a_emu(140)
    buffer: list[Run] = []

    def _vaciar_texto():
        if buffer:
            _agregar_parrafo(doc, estilo_p, list(buffer))
            buffer.clear()

    for r in runs:
        if r.bloque and r.tex:
            _vaciar_texto()
            fontsize = _FONTSIZE_PARRAFO.get(estilo_p, 10)
            for linea in r.tex:
                png, (ancho_pt, alto_pt) = matexpr.formula_png(
                    linea, fontsize=fontsize * 0.78)
                ancho = int(Pt(ancho_pt))
                alto = int(Pt(alto_pt))
                if ancho > ancho_max:
                    alto = int(alto * ancho_max / ancho)
                    ancho = ancho_max
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Mm(_INDENT_MM.get(estilo_p, 6) + 10)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(3)
                run_img = p.add_run()
                run_img.add_picture(BytesIO(png), width=Emu(ancho), height=Emu(alto))
        else:
            buffer.append(r)
    _vaciar_texto()


# ===========================================================================
# Esquemas embebidos (planta, cortes, 3D, tronco) — mismas figuras que el PDF
# ===========================================================================
def _agregar_figura(doc, fig, ancho_mm: float) -> None:
    from docx.shared import Mm

    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    doc.add_picture(buf, width=Mm(ancho_mm))


def _agregar_figuras_lado_a_lado(doc, figs, ancho_mm: float) -> None:
    """Dos imágenes en una tabla de 1x2 (sin bordes visibles, estilo "Table
    Grid" no aplicado), lado a lado — igual que la `Table` del PDF para los
    cortes X-X/Y-Y."""
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.shared import Mm

    tabla = doc.add_table(rows=1, cols=len(figs))
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    tabla.autofit = False
    for celda, fig in zip(tabla.rows[0].cells, figs):
        celda.width = Mm(ancho_mm)
        p = celda.paragraphs[0]
        buf = BytesIO()
        fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", facecolor="white")
        buf.seek(0)
        p.add_run().add_picture(buf, width=Mm(ancho_mm - 4))


def _bloque_esquemas_docx(doc, resultado, *, fig_planta, fig_corte, fig_3d,
                           fig_tronco=None, fig_tronco_elevacion=None) -> None:
    doc.add_paragraph("Esquemas", style="Heading 1")
    _agregar_figura(doc, fig_planta(resultado), 165)
    _agregar_figuras_lado_a_lado(
        doc, [fig_corte(resultado, "x"), fig_corte(resultado, "y")], 80)
    _agregar_figura(doc, fig_3d(resultado), 165)
    if fig_tronco is not None:
        fig = fig_tronco(resultado)
        if fig is not None:
            _agregar_figura(doc, fig, 165)
    if fig_tronco_elevacion is not None:
        fig_x = fig_tronco_elevacion(resultado, "x")
        fig_y = fig_tronco_elevacion(resultado, "y")
        if fig_x is not None and fig_y is not None:
            _agregar_figuras_lado_a_lado(doc, [fig_x, fig_y], 80)


def _bloque_esquema_cargas_docx(doc, resultado, *, titulo, fig_cargas) -> None:
    doc.add_paragraph(titulo, style="Heading 1")
    _agregar_figura(doc, fig_cargas(resultado), 165)


# ===========================================================================
# Cuerpo (traduce segmentos() de informe.py a párrafos de Word)
# ===========================================================================
def _cuerpo_desde_informe(doc, inf: Informe, resultado, *, fn_segmentos, fn_esquemas,
                          fn_esquema_cargas) -> None:
    dentro_datos = False
    dentro_criticas = False
    for estilo_p, runs in fn_segmentos(inf):
        if estilo_p == "espacio":
            continue
        if estilo_p == "seccion":
            texto = texto_de_runs(runs)
            if dentro_datos and texto != "Datos":
                fn_esquemas(doc, resultado)
                dentro_datos = False
            if dentro_criticas and texto != "Combinaciones críticas":
                fn_esquema_cargas(doc, resultado)
                dentro_criticas = False
            if texto == "Datos":
                dentro_datos = True
            if texto == "Combinaciones críticas":
                dentro_criticas = True
        if any(r.bloque for r in runs):
            _agregar_segmento_con_formulas(doc, estilo_p, runs)
            continue
        _agregar_parrafo(doc, estilo_p, runs)
    if dentro_datos:
        fn_esquemas(doc, resultado)
    if dentro_criticas:
        fn_esquema_cargas(doc, resultado)


def _cuerpo_zapata(doc, inf: Informe, rz) -> None:
    from . import esquemas as esq

    _cuerpo_desde_informe(
        doc, inf, rz, fn_segmentos=segmentos,
        fn_esquemas=functools.partial(
            _bloque_esquemas_docx, fig_planta=esq.fig_planta,
            fig_corte=esq.fig_corte, fig_3d=esq.fig_3d,
            fig_tronco=esq.fig_tronco_seccion,
            fig_tronco_elevacion=esq.fig_tronco_elevacion),
        fn_esquema_cargas=functools.partial(
            _bloque_esquema_cargas_docx, titulo="Esquema de cargas aplicadas",
            fig_cargas=esq.fig_cargas),
    )


def _cuerpo_combinada(doc, inf: Informe, rc) -> None:
    from . import esquemas as esq

    _cuerpo_desde_informe(
        doc, inf, rc, fn_segmentos=segmentos_combinada,
        fn_esquemas=functools.partial(
            _bloque_esquemas_docx, fig_planta=esq.fig_planta_combinada,
            fig_corte=esq.fig_corte_combinada, fig_3d=esq.fig_3d_combinada,
            fig_tronco=esq.fig_tronco_seccion_combinada,
            fig_tronco_elevacion=esq.fig_tronco_elevacion_combinada),
        fn_esquema_cargas=functools.partial(
            _bloque_esquema_cargas_docx, titulo="Diagramas de la viga longitudinal",
            fig_cargas=esq.fig_diagramas_combinada),
    )


# ===========================================================================
# Portada
# ===========================================================================
def _fila_portada(doc, etiqueta: str, valor: str) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    if not valor:
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    r1 = p.add_run(f"{etiqueta}: ")
    r1.bold = True
    r1.font.size = Pt(10.5)
    r2 = p.add_run(valor)
    r2.font.size = Pt(10.5)


def _portada(doc, rz, meta: dict) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt

    meta = meta or {}
    logo = _resolver_logo(meta, (_LOGO_NEGRO,))
    doc.add_paragraph().paragraph_format.space_after = Pt(40)
    if logo:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            p.add_run().add_picture(logo, width=Mm(40))
        except Exception:
            pass

    p = doc.add_paragraph(style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("MEMORIA DE CÁLCULO")
    run.font.size = Pt(22)
    from docx.shared import RGBColor
    run.font.color.rgb = RGBColor.from_string(ACENTO)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(20)
    run = p.add_run(rz.titulo)
    run.font.size = Pt(12)

    for etiqueta, valor in (
        ("Proyecto", meta.get("proyecto", "")),
        ("Cliente", meta.get("cliente", "")),
        ("Obra", meta.get("obra", "")),
        ("Fundación", meta.get("fundacion", "")),
        ("Profesional", meta.get("ingeniero", "")),
        ("Matrícula", meta.get("matricula", "")),
        ("Fecha", meta.get("fecha", "")),
        ("Reglamento", "CIRSOC 201-2025"),
    ):
        _fila_portada(doc, etiqueta, valor)
    doc.add_page_break()


def _agregar_indice(doc) -> None:
    """Página de índice: un campo TOC nativo de Word (`{ TOC \\o "1-1" \\h \\z
    \\u }`), armado a partir de los títulos "Heading 1" (`_HEADING_STYLE`)
    de cada sección. Word lo completa solo al abrir el documento gracias a
    `updateFields` (ver `_configurar_documento`); si el usuario tiene esa
    actualización automática desactivada, un clic derecho → "Actualizar
    campo" (o F9) lo rellena igual — es el mecanismo estándar de python-docx
    para un índice real (no hay forma de calcular la paginación nosotros
    mismos sin el motor de layout de Word)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc.add_paragraph("Índice", style="Heading 1")
    p = doc.add_paragraph()
    run = p.add_run()

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    fld_begin.set(qn("w:dirty"), "true")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-1" \\h \\z \\u '
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    texto_previo = OxmlElement("w:t")
    texto_previo.text = "Actualizar campo (F9) para generar el índice."
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(texto_previo)
    run._r.append(fld_end)
    doc.add_page_break()


def _actualizar_campos_al_abrir(doc) -> None:
    """Marca el documento para que Word recalcule todos los campos (el TOC
    del índice, PAGE/NUMPAGES del pie) automáticamente al abrirlo, sin
    depender de que el usuario haga clic derecho → "Actualizar campo"."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    settings = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)


# ===========================================================================
# Documento — configuración de página, estilos base, pie de página paginado
# ===========================================================================
def _configurar_documento(doc, pie_izquierdo: str, logo_path: str = ""):
    from docx.shared import Mm, Pt

    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.left_margin = Mm(18)
    section.right_margin = Mm(18)
    section.top_margin = Mm(18)
    section.bottom_margin = Mm(16)
    # Portada sin encabezado/pie (equivalente a la portada del PDF, que se
    # dibuja sin `_dibujar_encabezado_pie`): la primera página usa
    # `first_page_footer` (vacío por defecto); el resto usa `footer`.
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)

    footer = section.footer
    p = footer.paragraphs[0]
    if logo_path:
        try:
            p.add_run().add_picture(logo_path, width=Mm(5))
            p.add_run("  ")
        except Exception:
            pass
    run = p.add_run(pie_izquierdo + "  —  Ingroma Fundar — CIRSOC 201-2025")
    run.font.size = Pt(8)
    run.font.color.rgb = _rgb(MUTED)
    _campo_pagina(p)


def _rgb(hexcolor: str):
    from docx.shared import RGBColor
    return RGBColor.from_string(hexcolor)


def _campo_pagina(paragraph) -> None:
    """Agrega " — Página X de Y" con field codes de Word (PAGE/NUMPAGES),
    alineado a la derecha con un tab, en el mismo párrafo del pie."""
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    paragraph.paragraph_format.tab_stops.add_tab_stop(
        Pt(535), WD_TAB_ALIGNMENT.RIGHT)
    paragraph.add_run("\t")

    def _campo(nombre):
        r = paragraph.add_run()
        r.font.size = Pt(8)
        r.font.color.rgb = _rgb(MUTED)
        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = f" {nombre} "
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")
        r._r.append(fld_begin)
        r._r.append(instr)
        r._r.append(fld_end)

    r = paragraph.add_run("Página ")
    r.font.size = Pt(8)
    r.font.color.rgb = _rgb(MUTED)
    _campo("PAGE")
    r = paragraph.add_run(" de ")
    r.font.size = Pt(8)
    r.font.color.rgb = _rgb(MUTED)
    _campo("NUMPAGES")


# ===========================================================================
# API pública
# ===========================================================================
# ===========================================================================
# Cómputo de materiales (planilla por rubro) — Word
# ===========================================================================
def _computo_de_zapata(rz):
    """Cómputo de materiales de una zapata, tolerante a fallos (devuelve []
    si el resultado no tiene la geometría esperada). El error se loguea
    siempre — un [] silencioso no debe confundirse, sin rastro, con "no hay
    materiales que computar"."""
    from ..calculo.computos import computar_materiales
    try:
        return computar_materiales(rz)
    except Exception:
        logger.exception("No se pudo computar materiales de la zapata")
        return []


def _sombrear_celda(celda, hexcolor: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tc_pr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tc_pr.append(shd)


def _bloque_computo_materiales_docx(doc, items, *, titulo="Cómputo de materiales",
                                    subtitulo=None, salto_pagina=True) -> None:
    """Sección "Cómputo de materiales" en Word: planilla por rubro con
    subtotales y cuantía resaltados. No hace nada si no hay ítems."""
    from docx.shared import Pt, RGBColor

    if not items:
        return
    if salto_pagina:
        doc.add_page_break()
    doc.add_paragraph(titulo, style="Heading 1")
    if subtitulo:
        p = doc.add_paragraph()
        run = p.add_run(subtitulo)
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor.from_string(MUTED)

    tabla = doc.add_table(rows=1, cols=4)
    tabla.style = "Table Grid"
    for celda, texto in zip(tabla.rows[0].cells,
                            ("Ítem", "Detalle", "Cantidad", "Unidad")):
        run = celda.paragraphs[0].add_run(texto)
        run.bold = True
        run.font.color.rgb = RGBColor.from_string("FFFFFF")
        _sombrear_celda(celda, ACENTO)

    rubro_actual = None
    for it in items:
        if it.rubro and it.rubro != rubro_actual:
            rubro_actual = it.rubro
            fila = tabla.add_row().cells
            run = fila[0].paragraphs[0].add_run(it.rubro)
            run.bold = True
            for c in fila:
                _sombrear_celda(c, "EEF2C9")
        fila = tabla.add_row().cells
        valores = (it.nombre, it.detalle, f"{it.cantidad:g}", it.unidad)
        for celda, texto in zip(fila, valores):
            run = celda.paragraphs[0].add_run(str(texto))
            run.bold = it.destacado
            if it.destacado:
                _sombrear_celda(celda, "F3F5E6")


def _bloque_computo_total_obra_docx(doc, proyecto, resultados) -> None:
    """Sección "Cómputo total de la obra" en Word: materiales de todas las
    fundaciones sumados por su cantidad en el plano. Si el cómputo falló
    (excepción interna), el informe deja una nota explícita en vez de
    omitir la sección en silencio."""
    from ..calculo.computos import computar_materiales_proyecto

    grilla = getattr(proyecto, "grilla", None)
    nombres = list(resultados.keys())
    conteo = {}
    if grilla is not None and not grilla.vacia:
        conteo = grilla.conteo(set(nombres))
    if not conteo:
        conteo = {n: 1 for n in nombres}
    try:
        items = computar_materiales_proyecto(resultados, conteo)
    except Exception as exc:
        logger.exception("No se pudo computar el cómputo total de la obra")
        doc.add_paragraph(f"Cómputo total de la obra: no se pudo calcular ({exc}).")
        return
    if not items:
        return
    partes = ", ".join(f"{n} ×{c}" for n, c in conteo.items())
    _bloque_computo_materiales_docx(
        doc, items, titulo="Cómputo total de la obra",
        subtitulo=f"Suma de todas las fundaciones según el plano ({partes})")


def memoria_docx(rz: ResultadoZapata, ruta: str, meta: dict | None = None) -> str:
    """Genera la memoria de cálculo en Word (.docx; requiere python-docx).

    `meta` (todos los campos opcionales): proyecto, cliente, obra, fundacion,
    ingeniero, matricula, fecha, logo_path. Devuelve `ruta`.
    """
    from docx import Document

    meta = meta or {}
    inf = construir_informe(rz)
    doc = Document()
    pie = meta.get("fundacion") or meta.get("proyecto") or "Memoria de cálculo"
    logo = _resolver_logo(meta, (_ICONO_NEGRO, _LOGO_NEGRO))
    _configurar_documento(doc, pie, logo)
    _portada(doc, rz, meta)
    _agregar_indice(doc)
    _cuerpo_zapata(doc, inf, rz)
    _bloque_computo_materiales_docx(doc, _computo_de_zapata(rz))
    _actualizar_campos_al_abrir(doc)
    doc.save(ruta)
    return ruta


def memoria_docx_combinada(rc: ResultadoBaseCombinada, ruta: str,
                            meta: dict | None = None) -> str:
    """Como `memoria_docx`, para una base combinada de N columnas."""
    from docx import Document

    meta = meta or {}
    inf = construir_informe(rc)
    doc = Document()
    pie = meta.get("fundacion") or meta.get("proyecto") or "Memoria de cálculo"
    logo = _resolver_logo(meta, (_ICONO_NEGRO, _LOGO_NEGRO))
    _configurar_documento(doc, pie, logo)
    _portada(doc, rc, meta)
    _agregar_indice(doc)
    _cuerpo_combinada(doc, inf, rc)
    _actualizar_campos_al_abrir(doc)
    doc.save(ruta)
    return ruta


def _bloque_plano_grilla_docx(doc, proyecto) -> None:
    """Sección "Plano de fundaciones" en Word: dibujo del plano de replanteo
    y tabla de cómputo. No hace nada si el proyecto no tiene grilla asignada."""
    from .grilla import fig_grilla

    grilla = getattr(proyecto, "grilla", None)
    if grilla is None or grilla.vacia:
        return
    nombres = [f.nombre for f in proyecto.fundaciones]
    conteo = grilla.conteo(set(nombres))
    if not conteo:
        return

    doc.add_page_break()
    doc.add_paragraph("Plano de fundaciones", style="Heading 1")
    _agregar_figura(doc, fig_grilla(grilla, nombres), 165)
    doc.add_paragraph("Cómputo de fundaciones", style="Heading 2")

    filas = list(conteo.items()) + [("Total", sum(conteo.values()))]
    tabla = doc.add_table(rows=1 + len(filas), cols=2)
    tabla.style = "Table Grid"
    encab = tabla.rows[0].cells
    for celda, texto in zip(encab, ("Fundación", "Cantidad")):
        run = celda.paragraphs[0].add_run(texto)
        run.bold = True
    for fila, (nombre, cant) in zip(tabla.rows[1:], filas):
        fila.cells[0].paragraphs[0].add_run(
            str(nombre)).bold = (nombre == "Total")
        run = fila.cells[1].paragraphs[0].add_run(str(cant))
        run.bold = (nombre == "Total")


def memoria_docx_proyecto(proyecto, resultados: dict[str, ResultadoZapata], ruta: str) -> str:
    """Genera un único .docx con la memoria de TODAS las fundaciones de
    `proyecto` (una portada + una sección completa por fundación).

    `resultados`: dict {nombre_fundacion: ResultadoZapata}, ya calculados.
    """
    from docx import Document

    meta_base = {
        "proyecto": proyecto.nombre, "cliente": proyecto.cliente,
        "obra": proyecto.obra, "ingeniero": proyecto.ingeniero,
        "matricula": proyecto.matricula, "logo_path": proyecto.logo_path,
    }
    doc = Document()
    logo = _resolver_logo(meta_base, (_ICONO_NEGRO, _LOGO_NEGRO))
    _configurar_documento(doc, proyecto.nombre or "Memoria de cálculo", logo)
    nombres = list(resultados.keys())
    for i, nombre in enumerate(nombres):
        rz = resultados[nombre]
        meta = {**meta_base, "fundacion": nombre}
        inf = construir_informe(rz)
        _portada(doc, rz, meta)
        _cuerpo_zapata(doc, inf, rz)
        _bloque_computo_materiales_docx(
            doc, _computo_de_zapata(rz), titulo="Cómputo de materiales",
            subtitulo=f"{nombre} — por unidad de fundación")
        if i < len(nombres) - 1:
            doc.add_page_break()
    _bloque_plano_grilla_docx(doc, proyecto)
    _bloque_computo_total_obra_docx(doc, proyecto, resultados)
    doc.save(ruta)
    return ruta
