"""Memoria como HTML (visor en pantalla de cualquier herramienta, y salida .html). Sin Qt: el HTML usa solo el
subconjunto que entiende QTextBrowser (superíndices, subíndices y fracciones como tabla de 2 filas)."""

from __future__ import annotations

import base64
import html as _html
import io

from ingro_brand.memoria import mathmarkup as mk
from ingro_brand.memoria.modelo import MATEMATICOS, PREFORMATEADOS, Memoria, parrafos

COLORES = {
    "titulo": "#1a3b5d", "seccion": "#1a3b5d", "sub": "#33475b", "texto": "#222222",
    "formula": "#7A869A", "calculo": "#3A4A58", "resultado": "#0B6E4F",
    "dato": "#33424F", "nota": "#9A7B2E", "ok": "#1B7A3D", "nok": "#B03030",
}

_FRAC = ('<table style="display:inline-table;vertical-align:middle;border-collapse:collapse;" cellspacing="0" '
         'cellpadding="0"><tr><td style="border-bottom:1px solid #5b6b80;text-align:center;padding:0 3px;">{num}'
         '</td></tr><tr><td style="text-align:center;padding:0 3px;">{den}</td></tr></table>')
_SQRT = ('<table style="display:inline-table;vertical-align:middle;border-collapse:collapse;" cellspacing="0" '
         'cellpadding="0"><tr><td style="font-size:0.9em;padding:0 1px 0 0;vertical-align:bottom;">&#8730;</td>'
         '<td style="border-top:1px solid #5b6b80;text-align:center;padding:1px 3px 0 0;">{arg}</td></tr></table>')


def _nodo(n) -> str:
    k = n[0]
    if k == "text":
        return _html.escape(n[1])
    if k == "row":
        return "".join(_nodo(c) for c in n[1])
    if k == "sup":
        return _nodo(n[1]) + f"<sup>{_nodo(n[2])}</sup>"
    if k == "sub":
        return _nodo(n[1]) + f"<sub>{_nodo(n[2])}</sub>"
    if k == "frac":
        return _FRAC.format(num=_nodo(n[1]), den=_nodo(n[2]))
    if k == "sqrt":
        return _SQRT.format(arg=_nodo(n[1]))
    return ""


def markup_a_html(texto: str) -> str:
    """Una línea de marcado matemático -> HTML con superíndices, subíndices y fracciones reales."""
    return "".join(_nodo(n) for n in mk.parse(texto))


def _imagen_uri(imagen) -> str | None:
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(imagen).save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:  # noqa: BLE001 -- sin imagen la memoria sale igual
        return None


def bloques_a_html(memoria: Memoria) -> str:
    """Cuerpo de la memoria (un <div>), con los mismos colores por tipo que el Word y el PDF."""
    p = ['<div style="font-family:\'Segoe UI\',sans-serif;font-size:13px;">']
    datos = memoria.proyecto.encabezado()
    if datos:
        p.append('<table border="0" cellspacing="0" cellpadding="2" style="border-collapse:collapse;">' + "".join(
            f'<tr><td style="color:#64738a;">{_html.escape(k)}</td><td><b>{_html.escape(v)}</b></td></tr>'
            for k, v in datos) + "</table>")
    for b in memoria.bloques:
        color = COLORES.get(b.tipo, "#33424F")
        if b.tipo in ("sep",):
            p.append('<div style="height:6px;"></div>')
        elif b.tipo == "bar":
            p.append('<hr style="border:0;border-top:1px solid #c9d1db;"/>')
        elif b.tipo in MATEMATICOS:
            peso = "font-weight:700;" if b.tipo == "resultado" else ""
            p.append(f'<div style="font-family:\'Cambria\',\'Georgia\',serif;font-style:italic;color:{color};{peso}'
                     f'margin:2px 0;">{markup_a_html(b.texto)}</div>')
        elif b.tipo in PREFORMATEADOS:
            peso = "font-weight:700;" if b.tipo in ("ok", "nok") else ""
            p.append(f'<div style="font-family:Consolas,\'Courier New\',monospace;color:{color};{peso}'
                     f'white-space:pre;">{_html.escape(b.texto)}</div>')
        elif b.tipo == "titulo":
            p.append(f'<h2 style="color:{color};margin:14px 0 4px;">{_html.escape(b.texto.strip())}</h2>')
        elif b.tipo == "seccion":
            p.append(f'<div style="font-weight:700;color:{color};background-color:#eef1f5;margin-top:10px;'
                     f'padding:2px 4px;">{_html.escape(b.texto.strip())}</div>')
        elif b.tipo == "sub":
            p.append(f'<div style="font-weight:700;color:{color};margin-top:6px;">{_html.escape(b.texto.strip())}</div>')
        elif b.tipo == "ecuacion":
            p.append(f'<div style="font-family:Consolas,monospace;color:{COLORES["calculo"]};margin:2px 0 2px 24px;">'
                     f'{_html.escape(b.texto)}</div>')
        elif b.tipo == "tabla":
            if b.texto:
                p.append(f'<div style="font-weight:700;color:{COLORES["sub"]};margin-top:6px;">{_html.escape(b.texto)}</div>')
            filas = ['<table border="0" cellspacing="0" cellpadding="3" style="border-collapse:collapse;">']
            for i, f in enumerate(b.filas):
                est = b.estilos[i] if i < len(b.estilos) else ""
                fondo = "#1a3b5d" if i == 0 else "#eef1f5" if est == "rubro" else "#f6f8fa" if est == "destacado" else "#ffffff"
                color = "#ffffff" if i == 0 else "#222222"
                peso = "700" if i == 0 or est else "400"
                filas.append("<tr>" + "".join(
                    f'<td style="border:1px solid #d3dae3;background-color:{fondo};color:{color};font-weight:{peso};">'
                    f"{_html.escape(c)}</td>" for c in f) + "</tr>")
            filas.append("</table>")
            p.append("".join(filas))
        elif b.tipo == "figura":
            uri = _imagen_uri(b.imagen) if b.imagen is not None else None
            if uri:
                p.append(f'<div style="text-align:center;margin:8px 0;"><img src="{uri}" width="560"/>'
                         f'<br/><i style="color:#64738a;">{_html.escape(b.texto)}</i></div>')
        else:  # texto
            p += [f'<p style="color:{color};margin:3px 0;">{_html.escape(x)}</p>' for x in parrafos(b.texto)]
    p.append("</div>")
    return "".join(p)
