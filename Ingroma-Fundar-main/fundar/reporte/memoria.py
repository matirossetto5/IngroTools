"""
Memoria de cálculo — salida en texto y PDF.

Delega la estructura del informe en `informe.py` (agrupado por verificación,
con combinaciones críticas, fallas y recomendaciones). Este módulo produce:

  - `memoria_texto`: texto plano (sin cambios respecto de versiones previas).
  - `memoria_pdf`: PDF con formato de memoria de cálculo para entrega a
    cliente — portada (proyecto/cliente/obra/profesional/logo), encabezado y
    pie de página con paginación, tipografía y tablas, y los esquemas
    (planta, cortes X-X/Y-Y y vista 3D) de `reporte/esquemas.py`.
  - `memoria_pdf_proyecto`: la misma memoria para VARIAS fundaciones de un
    proyecto, concatenadas en un solo PDF (una portada + una sección
    completa por fundación).
"""

from __future__ import annotations

import functools
import logging
import os
from io import BytesIO
from xml.sax.saxutils import escape

from ..calculo.pipeline import ResultadoZapata
from ..calculo.combinada import ResultadoBaseCombinada
from .informe import (
    Informe, Run, construir_informe, segmentos, segmentos_combinada,
    texto_de_runs, texto_plano,
)

__all__ = [
    "memoria_texto", "memoria_pdf", "memoria_pdf_proyecto",
    "memoria_texto_combinada", "memoria_pdf_combinada",
    "memoria_docx", "memoria_docx_combinada", "memoria_docx_proyecto",
]

logger = logging.getLogger(__name__)

# Logo de marca por defecto, usado cuando el proyecto no tiene uno propio
# configurado (`meta["logo_path"]`). Opcional: si el archivo no está
# presente, el informe se genera igual, sin logo.
_LOGO_NEGRO = os.path.join(os.path.dirname(__file__), "..", "assets", "logo_negro.png")
# Ícono cuadrado (sin texto), para el encabezado de las páginas interiores,
# donde el ancho disponible es chico.
_ICONO_NEGRO = os.path.join(os.path.dirname(__file__), "..", "assets", "icono_negro.png")


def _resolver_logo(meta: dict, alternativas: tuple[str, ...]) -> str:
    """Devuelve la primera ruta de logo válida: la del proyecto
    (`meta["logo_path"]`) o, si no hay o no existe, la primera alternativa
    de marca por defecto que exista en disco."""
    logo = meta.get("logo_path") or ""
    if logo and os.path.isfile(logo):
        return logo
    for ruta in alternativas:
        if os.path.isfile(ruta):
            return ruta
    return ""


def memoria_texto(rz: ResultadoZapata) -> str:
    """Informe completo en texto plano."""
    return texto_plano(construir_informe(rz))


def memoria_texto_combinada(rc: ResultadoBaseCombinada) -> str:
    """Como `memoria_texto`, para una base combinada de N columnas."""
    return texto_plano(construir_informe(rc), fn_segmentos=segmentos_combinada)


# ===========================================================================
# PDF — estilos y helpers de marcado
# ===========================================================================
ACENTO = "#4b5a28"      # verde oliva oscuro (marca), ver fundar/ui/app.py
OK = "#15803d"
MAL = "#b91c1c"
MUTED = "#6b7280"
TEXTO = "#1f2937"
NARANJA = "#b45309"
EQ_COLOR = "#1b3a5b"    # azul pizarra para las ecuaciones (texto compuesto)

# Color/negrita/mono por estilo de "run" (ver fundar/reporte/informe.py).
_COLOR_RUN = {
    "ok": OK, "fail": MAL, "muted": MUTED, "ref": MUTED,
    "reco_h": NARANJA, "compresion": "#1d4ed8", "traccion": NARANJA,
    "badge_ok": OK, "badge_fail": MAL, "paso_num": ACENTO,
}
_NEGRITA_RUN = {"dato", "checkname", "reco_h", "compresion", "traccion",
                "badge_ok", "badge_fail", "paso_num"}
_MONO_RUN = {"form", "paso_num"}
_ITALICA_RUN = {"ref"}


def _run_a_markup(r: Run, fontsize: float) -> str:
    txt = escape(r.texto)
    if r.estilo == "sub":
        return f"<sub>{txt}</sub>"
    if r.estilo == "sup":
        return f"<super>{txt}</super>"
    if r.estilo in _MONO_RUN:
        txt = f'<font face="Courier">{txt}</font>'
    color = _COLOR_RUN.get(r.estilo)
    if color:
        txt = f'<font color="{color}">{txt}</font>'
    if r.estilo in _NEGRITA_RUN:
        txt = f"<b>{txt}</b>"
    if r.estilo in _ITALICA_RUN:
        txt = f"<i>{txt}</i>"
    if r.estilo == "paso_num":
        # Numeración de paso más grande, para que se distinga de un vistazo
        # a qué paso pertenece cada ecuación.
        txt = f'<font size="{fontsize + 2:.1f}">{txt}</font>'
    return txt


def runs_a_markup(runs: list[Run], fontsize: float = 9.5) -> str:
    return "".join(_run_a_markup(r, fontsize) for r in runs) or "&nbsp;"


def _estilos_parrafo():
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER

    base = dict(fontName="Helvetica", fontSize=9.5, leading=13, textColor=TEXTO)
    return {
        "titulo": ParagraphStyle("m_titulo", **{**base, "fontName": "Helvetica-Bold",
                                  "fontSize": 17, "textColor": ACENTO, "spaceAfter": 6,
                                  "alignment": TA_CENTER}),
        "subtitulo": ParagraphStyle("m_subtitulo", **{**base, "fontSize": 9.5,
                                     "textColor": MUTED, "spaceAfter": 10}),
        "estado": ParagraphStyle("m_estado", **{**base, "fontName": "Helvetica-Bold",
                                  "fontSize": 11, "spaceAfter": 12}),
        "seccion": ParagraphStyle("m_seccion", **{**base, "fontName": "Helvetica-Bold",
                                   "fontSize": 14, "textColor": ACENTO,
                                   "spaceBefore": 14, "spaceAfter": 6}),
        "sub": ParagraphStyle("m_sub", **{**base, "fontName": "Helvetica-Bold",
                               "leftIndent": 10, "spaceBefore": 6, "spaceAfter": 2}),
        "indent": ParagraphStyle("m_indent", **{**base, "leftIndent": 20, "spaceAfter": 2}),
        "dato": ParagraphStyle("m_dato", **{**base, "leftIndent": 20, "spaceAfter": 2}),
        "check": ParagraphStyle("m_check", **{**base, "fontName": "Helvetica-Bold",
                                 "fontSize": 13, "leftIndent": 4, "spaceBefore": 4,
                                 "spaceAfter": 4}),
        "reco": ParagraphStyle("m_reco", **{**base, "leftIndent": 20, "spaceAfter": 4}),
        "paso": ParagraphStyle("m_paso", **{**base, "fontSize": 9.5, "leading": 14,
                                "leftIndent": 34, "spaceBefore": 7, "spaceAfter": 3,
                                "textColor": TEXTO}),
        "cover_dato": ParagraphStyle("m_cover_dato", **{**base, "fontSize": 10,
                                      "alignment": TA_CENTER}),
    }


# ===========================================================================
# PDF — esquemas embebidos (planta, cortes, 3D)
# ===========================================================================
def _imagen_figura(fig, ancho):
    from reportlab.platypus import Image as RLImage

    buf = BytesIO()
    # dpi alto al exportar: los esquemas se ven nítidos aunque se escalen al
    # ancho de página (las figuras se crean a 150 dpi, ver esquemas.py).
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white", dpi=240)
    buf.seek(0)
    w_in, h_in = fig.get_size_inches()
    alto = ancho * (h_in / w_in) if w_in else ancho
    return RLImage(buf, width=ancho, height=alto)


def _bloque_esquemas(resultado, estilos, *, fig_planta, fig_corte, fig_3d,
                      fig_tronco=None, fig_tronco_elevacion=None):
    """Bloque "Esquemas" (planta, cortes X-X/Y-Y, 3D, sección de armadura del
    tronco y su corte longitudinal con la patilla de anclaje) del informe,
    genérico en las funciones de figura: se usa tanto para la zapata aislada
    (`esquemas.fig_planta`/`fig_corte`/`fig_3d`/`fig_tronco_seccion`/
    `fig_tronco_elevacion`) como para la base combinada
    (`fig_planta_combinada`/`fig_corte_combinada`/`fig_3d_combinada`/
    `fig_tronco_seccion_combinada`/`fig_tronco_elevacion_combinada`) — ver
    los `functools.partial` en `memoria_pdf`/`memoria_pdf_combinada`.

    fig_tronco: función opcional que devuelve la sección de armadura del
        tronco, o None si no hay tronco armado que dibujar.
    fig_tronco_elevacion: función opcional `f(resultado, eje)` que devuelve
        el corte longitudinal (X-X/Y-Y) del tronco con su armadura y la
        patilla de anclaje, o None si no hay tronco armado que dibujar."""
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    ancho_col = 78 * mm
    story = [Paragraph("Esquemas", estilos["seccion"])]
    story.append(_imagen_figura(fig_planta(resultado), 165 * mm))
    story.append(Spacer(1, 5))
    tabla = Table(
        [[_imagen_figura(fig_corte(resultado, "x"), ancho_col),
          _imagen_figura(fig_corte(resultado, "y"), ancho_col)]],
        colWidths=[ancho_col, ancho_col],
    )
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(tabla)
    story.append(Spacer(1, 5))
    story.append(_imagen_figura(fig_3d(resultado), 165 * mm))
    if fig_tronco is not None:
        fig = fig_tronco(resultado)
        if fig is not None:
            story.append(Spacer(1, 5))
            story.append(_imagen_figura(fig, 165 * mm))
    if fig_tronco_elevacion is not None:
        fig_x = fig_tronco_elevacion(resultado, "x")
        fig_y = fig_tronco_elevacion(resultado, "y")
        if fig_x is not None and fig_y is not None:
            story.append(Spacer(1, 5))
            tabla_tronco = Table(
                [[_imagen_figura(fig_x, ancho_col), _imagen_figura(fig_y, ancho_col)]],
                colWidths=[ancho_col, ancho_col],
            )
            tabla_tronco.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(tabla_tronco)
    story.append(Spacer(1, 6))
    return story


def _bloque_esquema_cargas(resultado, estilos, *, titulo, fig_cargas):
    """Bloque de esquema de cargas del informe, genérico en el título y la
    función de figura (`esquemas.fig_cargas` para la zapata aislada,
    `fig_diagramas_combinada` para la base combinada)."""
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer

    return [
        Paragraph(titulo, estilos["seccion"]),
        _imagen_figura(fig_cargas(resultado), 165 * mm),
        Spacer(1, 6),
    ]


# ===========================================================================
# PDF — portada
# ===========================================================================
def _fila_portada(etiqueta, valor):
    return f"<b>{escape(etiqueta)}:</b> {escape(valor)}" if valor else None


def _portada(rz, meta, estilos):
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage, Paragraph, Spacer

    story = [Spacer(1, 10 * mm)]
    logo = _resolver_logo(meta, (_LOGO_NEGRO,))
    if logo:
        try:
            img = RLImage(logo, width=45 * mm, height=45 * mm, kind="proportional")
            img.hAlign = "CENTER"
            story.append(img)
            story.append(Spacer(1, 8 * mm))
        except Exception:
            pass
    story.append(Paragraph("MEMORIA DE CÁLCULO", estilos["titulo"]))
    story.append(Paragraph(rz.titulo, estilos["cover_dato"]))
    story.append(Spacer(1, 14 * mm))

    filas = [
        _fila_portada("Proyecto", meta.get("proyecto", "")),
        _fila_portada("Cliente", meta.get("cliente", "")),
        _fila_portada("Obra", meta.get("obra", "")),
        _fila_portada("Fundación", meta.get("fundacion", "")),
        _fila_portada("Profesional", meta.get("ingeniero", "")),
        _fila_portada("Matrícula", meta.get("matricula", "")),
        _fila_portada("Fecha", meta.get("fecha", "")),
        _fila_portada("Reglamento", "CIRSOC 201-2025"),
    ]
    for f in filas:
        if f:
            story.append(Paragraph(f, estilos["cover_dato"]))
            story.append(Spacer(1, 2 * mm))
    return story


# ===========================================================================
# PDF — cuerpo (traduce segmentos() de informe.py a flowables)
# ===========================================================================
def _flowable_ecuacion(linea, fontsize, ancho_max):
    """Una línea de ecuación como flowable. Preferentemente TEXTO NATIVO
    (`mathtext_flow`, caracteres reales, nítidos y seleccionables); si las
    fuentes no están disponibles o el parseo falla, cae al render por imagen
    (`matexpr`) como respaldo, para no perder la ecuación."""
    from reportlab.platypus import Image as RLImage

    from . import mathtext_flow as mflow

    if mflow.render_disponible():
        try:
            return mflow.crear_formula(
                linea, fontsize=fontsize + 0.5, color=EQ_COLOR, max_width=ancho_max)
        except Exception:
            pass
    from . import matexpr
    png, (ancho, alto) = matexpr.formula_png(linea, fontsize=fontsize * 0.78)
    if ancho > ancho_max:
        alto *= ancho_max / ancho
        ancho = ancho_max
    img = RLImage(BytesIO(png), width=ancho, height=alto)
    img.hAlign = "LEFT"
    return img


def _flowables_formula(estilo_p, runs, estilos):
    """Traduce una línea con uno o más Run de ecuación (`Run.bloque`) a
    flowables: el texto narrativo entre medio como párrafos normales, y cada
    tramo matemático como una ecuación aparte, indentada — con numerador y
    denominador en renglones distintos, sub/superíndices y radicales."""
    from reportlab.lib.units import mm
    from reportlab.platypus import Indenter, Paragraph, Spacer

    estilo_ps = estilos.get(estilo_p, estilos["indent"])
    ancho_max = 148 * mm
    flow = []
    buffer: list[Run] = []

    def _vaciar_texto():
        if buffer:
            flow.append(Paragraph(runs_a_markup(buffer, estilo_ps.fontSize), estilo_ps))
            buffer.clear()

    for r in runs:
        if r.bloque and r.tex:
            _vaciar_texto()
            flow.append(Indenter(16, 0))
            flow.append(Spacer(1, 2))
            for linea in r.tex:
                flow.append(Spacer(1, 2))
                flow.append(_flowable_ecuacion(linea, estilo_ps.fontSize, ancho_max - 16))
            flow.append(Indenter(-16, 0))
            flow.append(Spacer(1, 3))
        else:
            buffer.append(r)
    _vaciar_texto()
    return flow


def _cuerpo_desde_informe(inf: Informe, resultado, estilos, *, fn_segmentos, fn_esquemas,
                          fn_esquema_cargas):
    """Traduce `fn_segmentos(inf)` (`segmentos` o `segmentos_combinada`) a
    flowables, insertando los esquemas gráficos (`fn_esquemas`/
    `fn_esquema_cargas`, ya ligados a las figuras de zapata aislada o base
    combinada mediante `functools.partial` en `memoria_pdf`/
    `memoria_pdf_combinada`) después de las secciones "Datos" y
    "Combinaciones críticas" respectivamente."""
    from reportlab.platypus import HRFlowable, Paragraph, Spacer

    story = []
    dentro_datos = False
    dentro_criticas = False
    for estilo_p, runs in fn_segmentos(inf):
        if estilo_p == "espacio":
            story.append(Spacer(1, 4))
            continue
        if estilo_p == "seccion":
            texto = texto_de_runs(runs)
            if dentro_datos and texto != "Datos":
                story += fn_esquemas(resultado, estilos)
                dentro_datos = False
            if dentro_criticas and texto != "Combinaciones críticas":
                story += fn_esquema_cargas(resultado, estilos)
                dentro_criticas = False
            if texto == "Datos":
                dentro_datos = True
            if texto == "Combinaciones críticas":
                dentro_criticas = True
        if estilo_p == "check":
            # Separador visual antes de cada verificación, para que se note
            # de un vistazo dónde empieza cada una en medio de tantas
            # ecuaciones.
            story.append(Spacer(1, 4))
            story.append(HRFlowable(width="100%", thickness=0.6, color=MUTED,
                                     spaceAfter=4))
        if any(r.bloque for r in runs):
            story += _flowables_formula(estilo_p, runs, estilos)
            continue
        estilo_ps = estilos.get(estilo_p, estilos["indent"])
        story.append(Paragraph(runs_a_markup(runs, estilo_ps.fontSize), estilo_ps))
    if dentro_datos:
        story += fn_esquemas(resultado, estilos)
    if dentro_criticas:
        story += fn_esquema_cargas(resultado, estilos)
    return story


# ===========================================================================
# PDF — documento (portada sin encabezado/pie + cuerpo con encabezado/pie)
# ===========================================================================
def _fabrica_canvas(pie_izquierdo: str, logo_path: str = ""):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as _canvas_mod

    class _CanvasPaginado(_canvas_mod.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._paginas_guardadas = []

        def showPage(self):
            self._paginas_guardadas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas_guardadas)
            for i, estado in enumerate(self._paginas_guardadas):
                self.__dict__.update(estado)
                if i > 0:   # sin encabezado/pie en la portada
                    self._dibujar_encabezado_pie(i + 1, total)
                _canvas_mod.Canvas.showPage(self)
            _canvas_mod.Canvas.save(self)

        def _dibujar_encabezado_pie(self, pagina, total):
            ancho, _alto = A4
            self.saveState()
            texto_x = 18 * mm
            if logo_path and os.path.isfile(logo_path):
                lado = 5 * mm
                self.drawImage(logo_path, 18 * mm, 283.3 * mm, width=lado, height=lado,
                                preserveAspectRatio=True, mask="auto")
                texto_x = 18 * mm + lado + 2.5 * mm
            self.setFont("Helvetica", 8)
            self.setFillColor(_canvas_mod.Color(0.42, 0.45, 0.5))
            self.drawString(texto_x, 285 * mm, pie_izquierdo)
            self.line(18 * mm, 283 * mm, ancho - 18 * mm, 283 * mm)
            self.drawString(18 * mm, 10 * mm, "Ingroma Fundar — CIRSOC 201-2025")
            self.drawRightString(ancho - 18 * mm, 10 * mm,
                                  f"Página {pagina} de {total}")
            self.restoreState()

    return _CanvasPaginado


# Nombre del ParagraphStyle de los títulos de sección ("Datos", "Hipótesis
# de carga", etc. — ver `estilos["seccion"]` en `_estilos_parrafo`), usado
# tanto para detectar qué párrafos van al índice (`_doc_con_indice`) como
# para armar cada entrada de `TableOfContents`.
_ESTILO_SECCION = "m_seccion"


def _doc_con_indice(ruta, **kwargs):
    """`BaseDocTemplate` que registra cada párrafo de título de sección
    (estilo `_ESTILO_SECCION`) como entrada del índice (`TableOfContents`),
    para poder armar el índice con número de página real. Requiere
    `doc.multiBuild(...)` (en vez de `doc.build(...)`) para que reportlab
    haga las pasadas necesarias hasta que la paginación del índice
    estabilice."""
    from reportlab.platypus import BaseDocTemplate, Paragraph

    class _DocConIndice(BaseDocTemplate):
        def afterFlowable(self, flowable):
            if isinstance(flowable, Paragraph) and flowable.style.name == _ESTILO_SECCION:
                self.notify("TOCEntry", (0, flowable.getPlainText(), self.page))

    return _DocConIndice(ruta, **kwargs)


def _construir_doc(ruta):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import Frame, PageTemplate

    doc = _doc_con_indice(
        ruta, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=16 * mm,
    )
    frame_portada = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height,
                           id="portada")
    frame_cuerpo = Frame(doc.leftMargin, doc.bottomMargin,
                          doc.width, doc.height - 8 * mm, id="cuerpo")
    doc.addPageTemplates([
        PageTemplate(id="Portada", frames=[frame_portada]),
        PageTemplate(id="Cuerpo", frames=[frame_cuerpo]),
    ])
    return doc


def _bloque_indice(estilos):
    """Página de índice: un `TableOfContents` que se llena con las entradas
    notificadas por `_DocConIndice.afterFlowable` (una por cada título de
    sección) durante el `multiBuild`."""
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import NextPageTemplate, PageBreak, Paragraph
    from reportlab.platypus.tableofcontents import TableOfContents

    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("m_toc0", fontName="Helvetica", fontSize=11, leading=16,
                       leftIndent=0, firstLineIndent=0, textColor=TEXTO),
    ]
    return [
        Paragraph("Índice", estilos["seccion"]),
        toc,
        NextPageTemplate("Cuerpo"),
        PageBreak(),
    ]


def _cuerpo_zapata(inf: Informe, rz, estilos):
    """`_cuerpo_desde_informe` ligado a `segmentos`/los esquemas de la zapata
    aislada (planta/corte/3D/cargas de una sola columna)."""
    from . import esquemas as esq

    return _cuerpo_desde_informe(
        inf, rz, estilos, fn_segmentos=segmentos,
        fn_esquemas=functools.partial(
            _bloque_esquemas, fig_planta=esq.fig_planta,
            fig_corte=esq.fig_corte, fig_3d=esq.fig_3d,
            fig_tronco=esq.fig_tronco_seccion,
            fig_tronco_elevacion=esq.fig_tronco_elevacion),
        fn_esquema_cargas=functools.partial(
            _bloque_esquema_cargas, titulo="Esquema de cargas aplicadas",
            fig_cargas=esq.fig_cargas),
    )


def _cuerpo_combinada(inf: Informe, rc, estilos):
    """`_cuerpo_desde_informe` ligado a `segmentos_combinada`/los esquemas de
    la base combinada (planta/corte/3D de N columnas + diagramas de viga
    longitudinal)."""
    from . import esquemas as esq

    return _cuerpo_desde_informe(
        inf, rc, estilos, fn_segmentos=segmentos_combinada,
        fn_esquemas=functools.partial(
            _bloque_esquemas, fig_planta=esq.fig_planta_combinada,
            fig_corte=esq.fig_corte_combinada, fig_3d=esq.fig_3d_combinada,
            fig_tronco=esq.fig_tronco_seccion_combinada,
            fig_tronco_elevacion=esq.fig_tronco_elevacion_combinada),
        fn_esquema_cargas=functools.partial(
            _bloque_esquema_cargas, titulo="Diagramas de la viga longitudinal",
            fig_cargas=esq.fig_diagramas_combinada),
    )


def memoria_pdf(rz: ResultadoZapata, ruta: str, meta: dict | None = None) -> str:
    """Genera la memoria de cálculo en PDF (requiere reportlab).

    `meta` (todos los campos opcionales): proyecto, cliente, obra, fundacion,
    ingeniero, matricula, fecha, logo_path. Devuelve `ruta`.
    """
    from reportlab.platypus import NextPageTemplate, PageBreak

    meta = meta or {}
    estilos = _estilos_parrafo()
    inf = construir_informe(rz)
    doc = _construir_doc(ruta)
    story = _portada(rz, meta, estilos)
    story.append(NextPageTemplate("Cuerpo"))
    story.append(PageBreak())
    story += _bloque_indice(estilos)
    story += _cuerpo_zapata(inf, rz, estilos)
    story += _bloque_computo_materiales(_computo_de_zapata(rz), estilos)
    pie = meta.get("fundacion") or meta.get("proyecto") or "Memoria de cálculo"
    logo = _resolver_logo(meta, (_ICONO_NEGRO, _LOGO_NEGRO))
    doc.multiBuild(story, canvasmaker=_fabrica_canvas(pie, logo))
    return ruta


def memoria_pdf_combinada(rc: ResultadoBaseCombinada, ruta: str, meta: dict | None = None) -> str:
    """Como `memoria_pdf`, para una base combinada de N columnas (requiere
    reportlab). Devuelve `ruta`."""
    from reportlab.platypus import NextPageTemplate, PageBreak

    meta = meta or {}
    estilos = _estilos_parrafo()
    inf = construir_informe(rc)
    doc = _construir_doc(ruta)
    story = _portada(rc, meta, estilos)
    story.append(NextPageTemplate("Cuerpo"))
    story.append(PageBreak())
    story += _bloque_indice(estilos)
    story += _cuerpo_combinada(inf, rc, estilos)
    pie = meta.get("fundacion") or meta.get("proyecto") or "Memoria de cálculo"
    logo = _resolver_logo(meta, (_ICONO_NEGRO, _LOGO_NEGRO))
    doc.multiBuild(story, canvasmaker=_fabrica_canvas(pie, logo))
    return ruta


def _bloque_plano_grilla(proyecto, estilos):
    """Sección "Plano de fundaciones": el dibujo del plano de replanteo (ejes
    X/Y con las fundaciones asignadas) y una tabla de cómputo (cantidad de
    cada fundación). Devuelve [] si el proyecto no tiene grilla con
    asignaciones."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        NextPageTemplate, PageBreak, Paragraph, Spacer, Table, TableStyle,
    )

    from .grilla import fig_grilla

    grilla = getattr(proyecto, "grilla", None)
    if grilla is None or grilla.vacia:
        return []
    nombres = [f.nombre for f in proyecto.fundaciones]
    conteo = grilla.conteo(set(nombres))
    if not conteo:
        return []

    story = [
        NextPageTemplate("Cuerpo"),
        PageBreak(),
        Paragraph("Plano de fundaciones", estilos["seccion"]),
        _imagen_figura(fig_grilla(grilla, nombres), 165 * mm),
        Spacer(1, 8),
        Paragraph("Cómputo de fundaciones", estilos["sub"]),
    ]
    filas = [["Fundación", "Cantidad"]]
    filas += [[n, str(c)] for n, c in conteo.items()]
    filas.append(["Total", str(sum(conteo.values()))])
    tabla = Table(filas, colWidths=[120 * mm, 30 * mm])
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ACENTO)),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#eef2c9")),
        ("ALIGN", (1, 0), (1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d3dae3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tabla)
    return story


def _computo_total_obra(proyecto, resultados):
    """Cómputo total de la obra (`computar_materiales_proyecto`): suma el
    cómputo de cada fundación por la cantidad de veces que aparece en el
    plano. Devuelve (items, conteo). Si no hay grilla con asignaciones, usa
    una unidad de cada fundación calculada."""
    from ..calculo.computos import computar_materiales_proyecto

    grilla = getattr(proyecto, "grilla", None)
    nombres = list(resultados.keys())
    conteo = {}
    if grilla is not None and not grilla.vacia:
        conteo = grilla.conteo(set(nombres))
    if not conteo:
        # Sin plano asignado: al menos una de cada fundación calculada.
        conteo = {n: 1 for n in nombres}
    error = None
    try:
        items = computar_materiales_proyecto(resultados, conteo)
    except Exception as exc:
        logger.exception("No se pudo computar el cómputo total de la obra")
        items, error = [], str(exc)
    return items, conteo, error


def _bloque_computo_total_obra(proyecto, resultados, estilos):
    """Sección "Cómputo total de la obra": planilla de materiales sumando
    todas las fundaciones por su cantidad en el plano. Si el cómputo falló
    (excepción interna), el informe deja una nota explícita en vez de
    omitir la sección en silencio — así no se confunde con "no hay
    materiales que computar"."""
    from reportlab.platypus import Paragraph

    items, conteo, error = _computo_total_obra(proyecto, resultados)
    if error is not None:
        return [Paragraph(
            escape(f"Cómputo total de la obra: no se pudo calcular ({error})."),
            estilos["indent"],
        )]
    if not items:
        return []
    partes = ", ".join(f"{n} ×{c}" for n, c in conteo.items())
    return _bloque_computo_materiales(
        items, estilos, titulo="Cómputo total de la obra",
        subtitulo=f"Suma de todas las fundaciones según el plano ({partes})")


def _tabla_computo(items, estilos):
    """Tabla del cómputo de materiales (una lista de `ItemComputo`), agrupada
    por rubro con filas de encabezado de rubro y subtotales/indicadores
    resaltados. Devuelve un `Table` de reportlab (o None si no hay ítems)."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle

    if not items:
        return None

    est_celda = estilos["dato"]
    est_celda_b = estilos["sub"]

    def _p(txt, negrita=False):
        return Paragraph(escape(str(txt)), est_celda_b if negrita else est_celda)

    filas = [[_p("Ítem", True), _p("Detalle", True),
              _p("Cantidad", True), _p("Unidad", True)]]
    estilo = [
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ACENTO)),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("ALIGN", (3, 0), (3, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d3dae3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]

    rubro_actual = None
    fila = 1
    for it in items:
        if it.rubro and it.rubro != rubro_actual:
            rubro_actual = it.rubro
            filas.append([_p(it.rubro, True), _p(""), _p(""), _p("")])
            estilo.append(("SPAN", (0, fila), (-1, fila)))
            estilo.append(("BACKGROUND", (0, fila), (-1, fila),
                           colors.HexColor("#eef2c9")))
            fila += 1
        filas.append([
            _p(it.nombre, it.destacado),
            _p(it.detalle),
            _p(f"{it.cantidad:g}", it.destacado),
            _p(it.unidad, it.destacado),
        ])
        if it.destacado:
            estilo.append(("BACKGROUND", (0, fila), (-1, fila),
                           colors.HexColor("#f3f5e6")))
        fila += 1

    tabla = Table(filas, colWidths=[52 * mm, 63 * mm, 24 * mm, 16 * mm],
                  repeatRows=1)
    tabla.setStyle(TableStyle(estilo))
    return tabla


def _bloque_computo_materiales(items, estilos, *, titulo="Cómputo de materiales",
                               subtitulo=None, salto_pagina=True):
    """Sección "Cómputo de materiales": planilla por rubro (movimiento de
    suelos, hormigón, encofrado, acero) con subtotales y cuantía de acero.
    Devuelve [] si no hay ítems."""
    from reportlab.platypus import (
        NextPageTemplate, PageBreak, Paragraph, Spacer,
    )

    tabla = _tabla_computo(items, estilos)
    if tabla is None:
        return []
    story = []
    if salto_pagina:
        story += [NextPageTemplate("Cuerpo"), PageBreak()]
    story.append(Paragraph(titulo, estilos["seccion"]))
    if subtitulo:
        story.append(Paragraph(escape(subtitulo), estilos["subtitulo"]))
    story.append(Spacer(1, 4))
    story.append(tabla)
    story.append(Spacer(1, 6))
    return story


def _computo_de_zapata(rz):
    """Cómputo de materiales de una zapata, tolerante a fallos (devuelve []
    si el resultado no tiene la geometría esperada, p. ej. otro tipo de
    fundación). El error se loguea siempre — un [] silencioso no debe
    confundirse, sin rastro, con "no hay materiales que computar"."""
    from ..calculo.computos import computar_materiales
    try:
        return computar_materiales(rz)
    except Exception:
        logger.exception("No se pudo computar materiales de la zapata")
        return []


def memoria_pdf_proyecto(proyecto, resultados: dict[str, ResultadoZapata], ruta: str) -> str:
    """Genera un único PDF con la memoria de TODAS las fundaciones de
    `proyecto` (una portada + una sección completa por fundación).

    `resultados`: dict {nombre_fundacion: ResultadoZapata}, ya calculados.
    """
    from reportlab.platypus import NextPageTemplate, PageBreak

    estilos = _estilos_parrafo()
    meta_base = {
        "proyecto": proyecto.nombre, "cliente": proyecto.cliente,
        "obra": proyecto.obra, "ingeniero": proyecto.ingeniero,
        "matricula": proyecto.matricula, "logo_path": proyecto.logo_path,
    }
    doc = _construir_doc(ruta)
    story: list = []
    nombres = list(resultados.keys())
    for i, nombre in enumerate(nombres):
        rz = resultados[nombre]
        meta = {**meta_base, "fundacion": nombre}
        inf = construir_informe(rz)
        story += _portada(rz, meta, estilos)
        story.append(NextPageTemplate("Cuerpo"))
        story.append(PageBreak())
        story += _cuerpo_zapata(inf, rz, estilos)
        # Cómputo de materiales de esta fundación (una sola unidad).
        story += _bloque_computo_materiales(
            _computo_de_zapata(rz), estilos,
            titulo="Cómputo de materiales",
            subtitulo=f"{nombre} — por unidad de fundación")
        if i < len(nombres) - 1:
            story.append(NextPageTemplate("Portada"))
            story.append(PageBreak())
    story += _bloque_plano_grilla(proyecto, estilos)
    story += _bloque_computo_total_obra(proyecto, resultados, estilos)
    pie = proyecto.nombre or "Memoria de cálculo"
    logo = _resolver_logo(meta_base, (_ICONO_NEGRO, _LOGO_NEGRO))
    doc.build(story, canvasmaker=_fabrica_canvas(pie, logo))
    return ruta


# Word (.docx) — implementado en `memoria_docx.py` (requiere python-docx);
# se re-exporta acá para que la UI tenga un único punto de import
# (`from ..reporte.memoria import memoria_docx`, igual que para el PDF).
# Import al final del módulo: `memoria_docx.py` importa de este módulo
# (`_resolver_logo`, `_ICONO_NEGRO`, `_LOGO_NEGRO`), que ya están definidos
# en este punto.
from .memoria_docx import (  # noqa: E402
    memoria_docx, memoria_docx_combinada, memoria_docx_proyecto,
)
