"""Traduce el marcado matemático de `ingrohydra.reporte.mathmarkup` a HTML
para mostrarlo en un QTextBrowser (Qt entiende un subconjunto de HTML/CSS,
suficiente para superíndices, subíndices y fracciones reales apiladas con
una tabla de 2 filas — sin depender de un Canvas propio como la GUI de
Tkinter original)."""

from __future__ import annotations

import html as _html

from ingrohydra.reporte import mathmarkup as mk

_FRAC_TEMPLATE = (
    '<table style="display:inline-table;vertical-align:middle;border-collapse:collapse;" '
    'cellspacing="0" cellpadding="0">'
    '<tr><td style="border-bottom:1px solid #5b6b80;text-align:center;padding:0 3px;">{num}</td></tr>'
    '<tr><td style="text-align:center;padding:0 3px;">{den}</td></tr></table>'
)

_SQRT_TEMPLATE = (
    '<table style="display:inline-table;vertical-align:middle;border-collapse:collapse;" '
    'cellspacing="0" cellpadding="0">'
    '<tr><td style="font-size:0.9em;padding:0 1px 0 0;vertical-align:bottom;">&#8730;</td>'
    '<td style="border-top:1px solid #5b6b80;text-align:center;padding:1px 3px 0 0;">{arg}</td></tr>'
    '</table>'
)


def _node_html(node) -> str:
    kind = node[0]
    if kind == "text":
        return _html.escape(node[1])
    if kind == "row":
        return "".join(_node_html(c) for c in node[1])
    if kind == "sup":
        return _node_html(node[1]) + f"<sup>{_node_html(node[2])}</sup>"
    if kind == "sub":
        return _node_html(node[1]) + f"<sub>{_node_html(node[2])}</sub>"
    if kind == "frac":
        return _FRAC_TEMPLATE.format(num=_node_html(node[1]), den=_node_html(node[2]))
    if kind == "sqrt":
        return _SQRT_TEMPLATE.format(arg=_node_html(node[1]))
    return ""


def markup_to_html(texto: str) -> str:
    """Convierte una línea de marcado matemático (ver `mathmarkup`) a HTML
    con superíndices, subíndices y fracciones reales."""
    return "".join(_node_html(n) for n in mk.parse(texto))
