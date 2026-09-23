"""Primitivas SVG mínimas para armar diagramas sin depender de una
librería de gráficos externa (los diagramas de la Etapa 9 son deliberadamente
simples: buscan comunicar la topología eléctrica y el layout, no ser planos
de instalación definitivos)."""

from __future__ import annotations

from xml.sax.saxutils import escape

SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def svg_document(width: float, height: float, body: str, title: str = "") -> str:
    title_tag = f"<title>{escape(title)}</title>" if title else ""
    return (
        f'<svg xmlns="{SVG_NAMESPACE}" viewBox="0 0 {width:.1f} {height:.1f}" '
        f'width="{width:.1f}" height="{height:.1f}" font-family="sans-serif">'
        f"{title_tag}{body}</svg>"
    )


def svg_rect(
    x: float, y: float, width: float, height: float,
    fill: str = "white", stroke: str = "black", stroke_width: float = 1.5, rx: float = 4,
) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" '
        f'rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
    )


def svg_line(
    x1: float, y1: float, x2: float, y2: float, stroke: str = "black", stroke_width: float = 1.5,
    marker_end: str = "",
) -> str:
    marker = f' marker-end="url(#{marker_end})"' if marker_end else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{stroke_width}"{marker}/>'
    )


def svg_text(x: float, y: float, text: str, size: float = 13, anchor: str = "middle", weight: str = "normal") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
        f'font-weight="{weight}">{escape(text)}</text>'
    )


def svg_arrow_marker_defs(marker_id: str = "arrow", color: str = "black") -> str:
    return (
        f'<defs><marker id="{marker_id}" markerWidth="8" markerHeight="8" refX="6" refY="3" '
        f'orient="auto"><path d="M0,0 L0,6 L6,3 z" fill="{color}"/></marker></defs>'
    )
