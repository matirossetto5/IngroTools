"""Informe de cálculo -> HTML para un `QTextBrowser` (sin dependencias de Qt).

Toma los mismos segmentos que el PDF y que la Tkinter (`fundar.reporte.informe.segmentos`)
y los traduce a HTML: estilos de párrafo y de fragmento, sub/superíndices y las
ecuaciones como imágenes (mismo motor `matexpr` que el PDF). Las imágenes no van
embebidas: se devuelven aparte como recursos (nombre -> PNG) para que la página las
registre en el documento. Después de «Combinaciones críticas» se inserta el esquema de
cargas pésimas (`esquemas.fig_cargas`), como en la Tkinter."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from io import BytesIO

from ..reporte import esquemas as esq
from ..reporte import matexpr
from ..reporte.informe import construir_informe, segmentos, texto_de_runs

OK, MAL, MUTED, TEXTO, ACENTO = "#15803d", "#b91c1c", "#6b7280", "#1f2937", "#4b5a28"
SECCION_CRITICAS = "Combinaciones críticas"
DPI_PANTALLA = 96

# Estilo de fragmento ("run") -> CSS inline.
_RUN = {
    "normal": f"color:{TEXTO}",
    "muted": f"color:{MUTED}; font-size:9pt",
    "dato": f"color:{TEXTO}; font-weight:bold",
    "ok": f"color:{OK}; font-weight:bold",
    "fail": f"color:{MAL}; font-weight:bold",
    "checkname": f"color:{TEXTO}; font-weight:bold; font-size:12pt",
    "ref": f"color:{MUTED}; font-style:italic; font-size:9pt",
    "form": "color:#0b3d91; font-family:Consolas,monospace",
    "devel": "color:#374151; font-family:Consolas,monospace; font-size:9pt",
    "paso_num": f"color:{ACENTO}; font-family:Consolas,monospace; font-weight:bold; font-size:9pt",
    "reco_h": "color:#b45309; font-weight:bold",
    "reco": f"color:{TEXTO}",
    "badge_ok": f"color:white; background-color:{OK}; font-weight:bold; font-size:9pt",
    "badge_fail": f"color:white; background-color:{MAL}; font-weight:bold; font-size:9pt",
    "compresion": "color:#1d4ed8; font-weight:bold",
    "traccion": "color:#b45309; font-weight:bold",
}

# Estilo de párrafo -> CSS inline del <p>.
_PARRAFO = {
    "titulo": f"font-size:15pt; font-weight:bold; color:{ACENTO}; margin:0 0 6px 0",
    "subtitulo": "margin:0 0 10px 0",
    "estado": "margin:2px 0 12px 0",
    "seccion": f"font-size:13pt; font-weight:bold; color:{ACENTO}; margin:16px 0 6px 0",
    "sub": "margin:6px 0 0 16px; font-weight:bold",
    "indent": "margin:0 0 0 34px",
    "dato": "margin:2px 0 0 34px",
    "check": "margin:10px 0 0 14px",
    "reco": "margin:0 0 4px 34px",
    "paso": "margin:2px 0 0 54px",
}


@dataclass
class InformeHtml:
    html: str
    recursos: dict[str, bytes]      # nombre -> PNG, para registrar en el documento


def _span(texto: str, estilo: str) -> str:
    if estilo == "sub":
        return f"<sub>{escape(texto)}</sub>"
    if estilo == "sup":
        return f"<sup>{escape(texto)}</sup>"
    css = _RUN.get(estilo, _RUN["normal"])
    return f'<span style="{css}">{escape(texto).replace("  ", "&nbsp; ")}</span>'


def _imagen(nombre: str, ancho: int | None = None, alto: int | None = None) -> str:
    medidas = f' width="{ancho}" height="{alto}"' if ancho and alto else ""
    return f'<img src="{nombre}"{medidas}>'


def construir_html(rz) -> InformeHtml:
    """Informe completo de una `ResultadoZapata` ya calculada."""
    inf = construir_informe(rz)
    recursos: dict[str, bytes] = {}
    partes: list[str] = []

    def imagen_cargas() -> None:
        fig = esq.fig_cargas(rz)
        buf = BytesIO()
        fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
        recursos["cargas"] = buf.getvalue()
        partes.append(f"<p>{_imagen('cargas')}</p>")

    dentro_criticas = False
    for estilo, runs in segmentos(inf):
        if estilo == "espacio":
            partes.append("<p style='margin:0'>&nbsp;</p>")
            continue
        if estilo == "seccion":
            texto = texto_de_runs(runs)
            if dentro_criticas and texto != SECCION_CRITICAS:
                imagen_cargas()
                dentro_criticas = False
            if texto == SECCION_CRITICAS:
                dentro_criticas = True
        if estilo == "check":
            partes.append("<hr>")
        css = _PARRAFO.get(estilo, _PARRAFO["indent"])
        cuerpo: list[str] = []
        for run in runs:
            if run.bloque and run.tex:
                for linea in run.tex:
                    png, (ancho_pt, alto_pt) = matexpr.formula_png(linea, fontsize=8.0)
                    nombre = f"formula{len(recursos)}"
                    recursos[nombre] = png
                    cuerpo.append("<br>&nbsp;&nbsp;&nbsp;&nbsp;" + _imagen(
                        nombre, max(1, round(ancho_pt * DPI_PANTALLA / 72)),
                        max(1, round(alto_pt * DPI_PANTALLA / 72))))
            elif run.texto:
                cuerpo.append(_span(run.texto, run.estilo))
        partes.append(f'<p style="{css}">{"".join(cuerpo)}</p>')
    if dentro_criticas:
        imagen_cargas()
    return InformeHtml(html="\n".join(partes), recursos=recursos)
