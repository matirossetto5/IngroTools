"""Memoria -> Word (.docx) con el mismo contenido y colores que el PDF y la pantalla.

`python-docx` es opcional: si falta, `exportar_docx` lanza un error con el comando de instalación y
`DISPONIBLE` vale False (la interfaz avisa y el resto sigue funcionando).
"""

from __future__ import annotations

import io

from ingro_brand.memoria import mathmarkup as mk
from ingro_brand.memoria.modelo import MATEMATICOS, Memoria, columnas_numericas, es_numero, parrafos

DISPONIBLE = True
try:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
except ImportError:
    DISPONIBLE = False

_MONO = "Consolas"
_SERIF = "Cambria"
_COLORES = {
    "titulo": "1A3B5D", "seccion": "1A3B5D", "sub": "33475B", "texto": "222222",
    "formula": "7A869A", "calculo": "3A4A58", "resultado": "0B6E4F",
    "dato": "33424F", "nota": "9A7B2E", "ok": "1B7A3D", "nok": "B03030",
}


def _requerir() -> None:
    if not DISPONIBLE:
        raise RuntimeError("La exportación a Word requiere 'python-docx'. Instalar con: pip install python-docx")


def _color(run, tipo: str) -> None:
    hex_ = _COLORES.get(tipo)
    if hex_:
        run.font.color.rgb = RGBColor.from_string(hex_)


def _sombrear(parrafo, hex_fondo: str) -> None:
    pPr = parrafo._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fondo)
    pPr.append(shd)


def _campo_pagina(parrafo) -> None:
    run = parrafo.add_run()
    for tipo, texto in (("begin", None), (None, "PAGE"), ("end", None)):
        if tipo:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tipo)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = texto
        run._r.append(el)


def _encabezado_y_pie(documento, memoria: Memoria) -> None:
    sec = documento.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(20)
    sec.top_margin, sec.bottom_margin = Mm(25), Mm(20)
    cab = sec.header.paragraphs[0]
    cab.text = f"INGROMA · Memoria de cálculo — {memoria.titulo}"
    for r in cab.runs:
        r.font.size, r.font.bold = Pt(8.5), True
        r.font.color.rgb = RGBColor.from_string("1A3B5D")
    p = memoria.proyecto
    linea = " · ".join(x for x in (p.obra, p.comitente) if x)
    if linea:
        s = sec.header.add_paragraph(linea)
        for r in s.runs:
            r.font.size = Pt(7.5)
            r.font.color.rgb = RGBColor.from_string("64738A")
    pie = sec.footer.paragraphs[0]
    pie.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = pie.add_run(f"{memoria.producto} · Rev. {p.revision} · {p.fecha.strftime('%d/%m/%Y')} · Página ")
    r.font.size = Pt(7.5)
    _campo_pagina(pie)


def _caratula(documento, memoria: Memoria) -> None:
    t = documento.add_paragraph()
    r = t.add_run("MEMORIA DE CÁLCULO")
    r.bold, r.font.size = True, Pt(11)
    r.font.color.rgb = RGBColor.from_string("64738A")
    t = documento.add_paragraph()
    r = t.add_run(memoria.titulo)
    r.bold, r.font.size = True, Pt(22)
    r.font.color.rgb = RGBColor.from_string("1A3B5D")
    if memoria.subtitulo:
        s = documento.add_paragraph()
        r = s.add_run(memoria.subtitulo)
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor.from_string("64738A")
    filas = memoria.proyecto.filas()
    if filas:
        tabla = documento.add_table(rows=0, cols=2)
        tabla.style = "Light List Accent 1" if "Light List Accent 1" in [e.name for e in documento.styles] else None
        for k, v in filas:
            c = tabla.add_row().cells
            c[0].text, c[1].text = k, v
    for titulo, pares in (("Datos de entrada", memoria.datos), ("Resultados principales", memoria.resultados)):
        if pares:
            h = documento.add_paragraph()
            r = h.add_run(titulo.upper())
            r.bold, r.font.size = True, Pt(9)
            r.font.color.rgb = RGBColor.from_string("1A3B5D")
            tabla = documento.add_table(rows=0, cols=2)
            for k, v in pares:
                c = tabla.add_row().cells
                c[0].text, c[1].text = k, v
                for run in c[1].paragraphs[0].runs:
                    run.bold = True
    documento.add_page_break()


def _volcar(documento, b) -> None:
    t = b.tipo
    if t == "sep":
        documento.add_paragraph()
    elif t == "bar":
        p = documento.add_paragraph("─" * 60)
        for r in p.runs:
            r.font.size = Pt(6)
            r.font.color.rgb = RGBColor.from_string("C3D0DD")
    elif t == "titulo":
        p = documento.add_heading(b.texto.strip(), level=1)
        for r in p.runs:
            r.font.color.rgb = RGBColor.from_string(_COLORES["titulo"])
    elif t == "seccion":
        p = documento.add_heading(b.texto.strip(), level=2)
        for r in p.runs:
            r.font.color.rgb = RGBColor.from_string(_COLORES["seccion"])
        _sombrear(p, "EEF1F5")
    elif t == "sub":
        p = documento.add_paragraph()
        r = p.add_run(b.texto.strip())
        r.bold = True
        _color(r, "sub")
    elif t == "texto":
        for texto in parrafos(b.texto):
            vineta = texto.startswith("• ")
            p = documento.add_paragraph(style="List Bullet" if vineta else None)
            _color(p.add_run(texto[2:] if vineta else texto), "texto")
    elif t in MATEMATICOS:
        p = documento.add_paragraph()
        sangria = len(b.texto) - len(b.texto.lstrip(" "))
        if sangria:
            p.add_run(" " * sangria).font.name = _MONO
        for frag, estilo in mk.to_runs(b.texto.strip()):
            r = p.add_run(frag)
            r.font.name, r.italic = _SERIF, True
            r.font.superscript = estilo == "sup" or None
            r.font.subscript = estilo == "sub" or None
            r.bold = t == "resultado" or None
            _color(r, t)
    elif t == "ecuacion":
        p = documento.add_paragraph()
        p.paragraph_format.left_indent = Mm(8)
        r = p.add_run(b.texto)
        r.font.name, r.italic = _SERIF, True
        _color(r, "calculo")
    elif t == "tabla":
        if b.texto:
            h = documento.add_paragraph()
            r = h.add_run(b.texto)
            r.bold = True
            _color(r, "sub")
        if b.filas:
            tabla = documento.add_table(rows=0, cols=max(len(f) for f in b.filas))
            tabla.style = "Table Grid"
            a_derecha = columnas_numericas(b)
            for i, f in enumerate(b.filas):
                est = b.estilos[i] if i < len(b.estilos) else ""
                celdas = tabla.add_row().cells
                for j, c in enumerate(f):
                    celdas[j].text = c
                    if a_derecha[j] and (est != "rubro" or es_numero(c)):
                        celdas[j].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    for run in celdas[j].paragraphs[0].runs:
                        run.font.size = Pt(8.5)
                        run.bold = (i == 0 or bool(est)) or None
                        if i == 0:
                            run.font.color.rgb = RGBColor(255, 255, 255)
                    fondo = "1A3B5D" if i == 0 else "EEF1F5" if est == "rubro" else "F6F8FA" if est == "destacado" else None
                    if fondo:
                        tc = celdas[j]._tc.get_or_add_tcPr()
                        shd = OxmlElement("w:shd")
                        shd.set(qn("w:val"), "clear")
                        shd.set(qn("w:color"), "auto")
                        shd.set(qn("w:fill"), fondo)
                        tc.append(shd)
            documento.add_paragraph()
    elif t == "figura" and b.imagen is not None:
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(b.imagen).convert("RGB").save(buf, "PNG")
        buf.seek(0)
        documento.add_picture(buf, width=Mm(165))
        documento.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if b.texto:
            c = documento.add_paragraph(b.texto)
            c.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in c.runs:
                r.italic, r.font.size = True, Pt(8)
    elif t in ("dato", "nota", "ok", "nok"):
        p = documento.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(b.texto)
        r.font.name, r.font.size = _MONO, Pt(9)
        r.bold = t in ("ok", "nok") or None
        _color(r, t)


def exportar_docx(memoria: Memoria, ruta: str) -> str:
    _requerir()
    documento = docx.Document()
    normal = documento.styles["Normal"]
    normal.font.name, normal.font.size = _SERIF, Pt(10)
    _encabezado_y_pie(documento, memoria)
    _caratula(documento, memoria)
    for b in memoria.bloques:
        _volcar(documento, b)
    if memoria.alcance:
        documento.add_heading("Alcance y limitaciones", level=1)
        for sub, lineas in memoria.alcance:
            p = documento.add_paragraph()
            p.add_run(sub).bold = True
            documento.add_paragraph(" ".join(" ".join(lineas).split()))
    documento.core_properties.title = f"Memoria de cálculo — {memoria.titulo}"
    documento.core_properties.author = memoria.proyecto.calculista or "INGROMA"
    documento.save(ruta)
    return ruta
