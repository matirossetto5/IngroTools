"""Render de la memoria de cálculo (lista de segmentos `(etiqueta, texto)`
que producen `reporte.memoria`, `reporte.memoria_bajantes` y
`reporte.memoria_conductales`) como HTML dentro de un QTextBrowser.

Mismos colores por etiqueta que usa la exportación a Word
(`reporte.word._COLORES`), para que la memoria se vea igual en pantalla y en
el .docx exportado."""

from __future__ import annotations

import html as _html

from PySide6.QtWidgets import QTextBrowser

from ingrohydra.reporte.memoria import MATH_TAGS

from .mathview import markup_to_html

MONO_TAGS = {"dato", "nota", "bar", "secbar"}

# Mismos colores (hex) que `reporte.word._COLORES`, para que la memoria en
# pantalla y el .docx exportado se vean consistentes.
_COLORES = {
    "titulo": "#0D3B66", "seccion": "#1c2531", "sub": "#12507E",
    "formula": "#7A869A", "calculo": "#3A4A58", "resultado": "#0B6E4F",
    "dato": "#33424F", "nota": "#9A7B2E", "ok": "#1B7A3D", "nok": "#B03030",
    "bar": "#C3D0DD", "secbar": "#8FB0CF",
}


def segmentos_a_html(segmentos: list[tuple[str, str]]) -> str:
    partes = ['<div style="font-family: \'Segoe UI\', sans-serif; font-size: 13px;">']
    for tag, texto in segmentos:
        if tag == "sep":
            partes.append('<div style="height:6px;"></div>')
            continue
        color = _COLORES.get(tag, "#33424F")
        if tag in MATH_TAGS:
            contenido = markup_to_html(texto)
            estilo = f"font-family:'Cambria','Georgia',serif; font-style:italic; color:{color};"
        elif tag in MONO_TAGS:
            contenido = _html.escape(texto)
            estilo = f"font-family:'Consolas','Courier New',monospace; color:{color}; white-space:pre;"
        elif tag == "titulo":
            contenido = _html.escape(texto)
            estilo = f"font-family:'Consolas','Courier New',monospace; font-weight:700; color:{color}; white-space:pre;"
        elif tag == "seccion":
            contenido = _html.escape(texto)
            estilo = f"font-weight:700; color:{color}; background-color:#eef1f5; white-space:pre;"
        elif tag in ("ok", "nok"):
            contenido = _html.escape(texto)
            estilo = f"font-weight:700; color:{color}; white-space:pre;"
        else:
            contenido = _html.escape(texto)
            estilo = f"color:{color}; white-space:pre;"
        partes.append(f'<div style="{estilo}">{contenido}</div>')
    partes.append("</div>")
    return "".join(partes)


def render_memoria(browser: QTextBrowser, segmentos: list[tuple[str, str]]) -> None:
    browser.setHtml(segmentos_a_html(segmentos))
