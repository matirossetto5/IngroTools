"""Helpers HTML mínimos para armar el reporte sin depender de un motor de
plantillas externo (mismo criterio que `engine.diagrams.svg_primitives`)."""

from __future__ import annotations

from collections.abc import Mapping
from xml.sax.saxutils import escape


def esc(text: object) -> str:
    return escape(str(text))


def section(title: str, body_html: str) -> str:
    return f"<section><h2>{esc(title)}</h2>{body_html}</section>"


def key_value_table(pairs: Mapping[str, str]) -> str:
    rows = "".join(
        f"<tr><th>{esc(label)}</th><td>{esc(value)}</td></tr>" for label, value in pairs.items()
    )
    return f'<table class="kv">{rows}</table>'


def data_table(headers: list[str], rows: list[list[object]]) -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f'<table class="data"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


DEFAULT_STYLE = """
body { font-family: Arial, Helvetica, sans-serif; color: #1f2937; margin: 2rem; line-height: 1.4; }
header.report-header { display: flex; align-items: center; gap: 1rem; border-bottom: 3px solid #1f2937; padding-bottom: 1rem; margin-bottom: 1.5rem; }
header.report-header img { max-height: 64px; }
h1 { font-size: 1.6rem; margin: 0; }
h2 { font-size: 1.2rem; border-bottom: 1px solid #d1d5db; padding-bottom: 0.25rem; margin-top: 2rem; }
section { margin-bottom: 1.5rem; }
table { border-collapse: collapse; width: 100%; margin-top: 0.5rem; }
table.kv th { text-align: left; width: 40%; background: #f3f4f6; }
table th, table td { border: 1px solid #d1d5db; padding: 0.4rem 0.6rem; text-align: left; font-size: 0.92rem; }
table.data thead { background: #1f2937; color: white; }
.diagram { text-align: center; margin: 1rem 0; }
.chart { margin: 0.8rem 0 1.2rem; page-break-inside: avoid; }
.chart svg { max-width: 100%; height: auto; }
.note { color: #6b7280; font-size: 0.85rem; }
h3 { font-size: 1rem; margin-bottom: 0.2rem; }
h2, h3 { page-break-after: avoid; break-after: avoid; }
table, tr, .diagram { page-break-inside: avoid; }
@page { size: A4; margin: 15mm; }
.severity-error { color: #b91c1c; font-weight: bold; }
.severity-warning { color: #b45309; font-weight: bold; }
footer { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #d1d5db; font-size: 0.8rem; color: #6b7280; }
"""


def html_document(title: str, body_html: str, style: str = DEFAULT_STYLE) -> str:
    return (
        "<!DOCTYPE html>"
        f'<html lang="es"><head><meta charset="utf-8"><title>{esc(title)}</title>'
        f"<style>{style}</style></head><body>{body_html}</body></html>"
    )
