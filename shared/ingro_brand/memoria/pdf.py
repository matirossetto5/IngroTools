"""Memoria -> PDF con el formato único de INGROMA (carátula, índice, membrete, pie «Página n de N»).

`agregar_bloques` vuelca la lista de `Bloque` de una memoria sobre un `Documento`, paginando: los títulos
(`titulo`) abren hoja y entran al índice, los pasos (`seccion`) entran al índice, las ecuaciones se dibujan
como notación matemática (mathtext de matplotlib; si una no se puede, se escribe como texto) y las figuras
ocupan el ancho útil.
"""

from __future__ import annotations

import textwrap
from functools import cache

from matplotlib import rcParams
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont, get_font

from ingro_brand.memoria import mathmarkup as mk
from ingro_brand.memoria.documento_pdf import (
    AZUL,
    AZUL_MEDIO,
    GRIS,
    GRIS_CLARO,
    Documento,
    _linea,
    letra_que_entra,
)
from ingro_brand.memoria.modelo import MATEMATICOS, Bloque, Memoria, columnas_numericas, es_numero, parrafos

_MM_MONO = 7.6 * 1.32 * 25.4 / 72        # paso de renglón preformateado
_COLORES = {"formula": "#7A869A", "calculo": "#3A4A58", "resultado": "#0B6E4F", "dato": "#222222",
            "nota": "#8a6d1f", "ok": "#1B7A3D", "nok": "#B03030"}
_COLS_MONO = 98          # columnas de 7,6 pt que entran en el ancho útil (170 mm)
_LETRA_TEXTO = 8.4         # puntos
_VINETA_MM = 3.5
_LETRA_LEYENDA = 8.0
_FIGURA_MAX_MM = 106.0    # entran dos por hoja
_LETRA_TABLA = 7.8         # puntos
_AIRE_CELDA_MM = 3.0      # 1,5 mm a cada lado del texto
_COLUMNA_MAX_MM = 62.0    # más ancho que esto, el texto se parte en renglones


def _mathtext_valido(expr: str) -> bool:
    from matplotlib.mathtext import MathTextParser
    try:
        MathTextParser("path").parse(expr, dpi=72, prop=None)
        return True
    except Exception:  # noqa: BLE001 -- cualquier error de mathtext => se escribe como texto
        return False


class _Cursor:
    """Página actual y posición vertical (en mm desde el borde superior de la hoja)."""

    def __init__(self, doc: Documento, continuacion: str) -> None:
        self.doc = doc
        self.continuacion = continuacion
        self.fig: Figure | None = None
        self.y = 0.0
        self.limite = 0.0

    def pagina(self, apaisada: bool = False) -> Figure:
        d = self.doc
        self.fig = d.nueva_pagina(apaisada)
        _, y0, _, y1 = d.area(self.fig)
        alto = d._mm(self.fig)[1]
        self.y = (1 - y1) * alto
        self.limite = (1 - y0) * alto
        return self.fig

    def necesita(self, mm: float) -> bool:
        """Pasa de hoja si no entran `mm`; dice si pasó."""
        pasa = self.fig is None or self.y + mm > self.limite
        if pasa:
            self.pagina()
            if self.continuacion:
                x0 = self.doc.area(self.fig)[0]
                self.fig.text(x0, self.doc.y(self.fig, self.y), f"{self.continuacion} (continuación)", fontsize=8,
                              color=GRIS, va="top", style="italic")
                self.y += 6
        return pasa

    def texto(self, x_mm: float, s: str, formula: bool = False, **kw) -> None:
        """`formula`: el texto es mathtext. Si no, un par de «$» (US$ 10 a $ 1.450) se leería como una ecuación."""
        kw["parse_math"] = formula
        self.fig.text(self.doc.x(self.fig, x_mm), self.doc.y(self.fig, self.y), s, va="top", **kw)


@cache
def _ancho_letra(letra: str, familia: tuple[str, ...], negrita: bool) -> float:
    """Ancho [mm] de una letra en el tamaño de las tablas. Si la letra no está en la fuente elegida (p. ej. «⌈»),
    matplotlib la toma de DejaVu Sans, que trae consigo; si tampoco está ahí, se dibuja un recuadro."""
    for nombre in (*familia, "DejaVu Sans"):
        fuente = get_font(findfont(FontProperties(family=nombre, weight="bold" if negrita else "normal")))
        if fuente.get_char_index(ord(letra)):
            fuente.set_size(_LETRA_TABLA, 72)
            return fuente.load_char(ord(letra)).linearHoriAdvance / 65536 * 25.4 / 72
    return _LETRA_TABLA * 25.4 / 72


def _ancho_texto(texto: str, negrita: bool = False, letra: float = _LETRA_TABLA) -> float:
    familia = tuple(rcParams["font.family"])
    return sum(_ancho_letra(c, familia, negrita) for c in texto) * letra / _LETRA_TABLA


def _partir(texto: str, ancho: float, negrita: bool = False, letra: float = _LETRA_TABLA) -> list[str]:
    """Parte el texto en renglones que entran en `ancho` mm; una palabra más larga que ese ancho se corta."""
    renglones, actual = [], ""
    for palabra in texto.split():
        propuesta = f"{actual} {palabra}" if actual else palabra
        if _ancho_texto(propuesta, negrita, letra) <= ancho:
            actual = propuesta
            continue
        if actual:
            renglones.append(actual)
        while len(palabra) > 1 and _ancho_texto(palabra, negrita, letra) > ancho:
            n = 1
            while n < len(palabra) - 1 and _ancho_texto(palabra[:n + 1], negrita, letra) <= ancho:
                n += 1
            renglones.append(palabra[:n])
            palabra = palabra[n:]
        actual = palabra
    return [*renglones, actual] if actual or not renglones else renglones


def _anchos_columnas(b: Bloque, ancho: float) -> list[float]:
    """Reparte el ancho de la hoja: cada columna recibe al menos su palabra más larga y, si no entra todo en un
    renglón, lo que sobra va a las que más texto tienen."""
    n = max(len(f) for f in b.filas)
    natural, minimo = [6.0] * n, [6.0] * n
    for i, fila in enumerate(b.filas):
        negrita = i == 0 or bool(b.estilos[i] if i < len(b.estilos) else "")
        for j, celda in enumerate(fila):
            natural[j] = max(natural[j], min(_COLUMNA_MAX_MM, _ancho_texto(celda, negrita)) + _AIRE_CELDA_MM)
            palabra = max((_ancho_texto(p, negrita) for p in celda.split()), default=0.0)
            minimo[j] = max(minimo[j], min(_COLUMNA_MAX_MM, palabra) + _AIRE_CELDA_MM)
    if sum(natural) <= ancho:
        return [ancho * v / sum(natural) for v in natural]
    if sum(minimo) >= ancho:
        return [ancho * v / sum(minimo) for v in minimo]
    extra = (ancho - sum(minimo)) / (sum(natural) - sum(minimo))
    return [m + extra * (v - m) for m, v in zip(minimo, natural, strict=True)]


def _tabla(doc: Documento, cur: _Cursor, b: Bloque, izq: float, ancho: float) -> None:
    """Tabla con encabezado de color, filas de rubro/destacadas y celdas que se acomodan al ancho de su columna.
    Si pasa de hoja, el encabezado se repite."""
    if not b.filas:
        return
    mm_col, a_derecha = _anchos_columnas(b, ancho), columnas_numericas(b)
    estilos = [b.estilos[i] if i < len(b.estilos) else "" for i in range(len(b.filas))]
    renglones = [[_partir(fila[j], mm - _AIRE_CELDA_MM, i == 0 or bool(estilos[i])) if j < len(fila) else [""]
                  for j, mm in enumerate(mm_col)] for i, fila in enumerate(b.filas)]
    altos = [1.6 + 3.7 * max(len(c) for c in celdas) for celdas in renglones]

    def dibujar(i: int) -> None:
        fig, est = cur.fig, estilos[i]
        fondo = AZUL if i == 0 else "#eef1f5" if est == "rubro" else "#f6f8fa" if est == "destacado" else "#ffffff"
        doc._caja(fig, izq, cur.y, ancho, altos[i], fondo)
        fig.add_artist(_linea(fig, doc.x(fig, izq), doc.x(fig, izq + ancho), doc.y(fig, cur.y + altos[i]),
                              GRIS_CLARO, 0.5))
        x = izq
        for lineas, mm, derecha in zip(renglones[i], mm_col, a_derecha, strict=True):
            derecha = derecha and (est != "rubro" or es_numero(" ".join(lineas)))
            for k, linea in enumerate(lineas):
                fig.text(doc.x(fig, x + mm - 1.5) if derecha else doc.x(fig, x + 1.5),
                         doc.y(fig, cur.y + 0.9 + 3.7 * k), linea, parse_math=False, fontsize=_LETRA_TABLA, va="top",
                         ha="right" if derecha else "left", color="#ffffff" if i == 0 else "#222222",
                         weight="bold" if (i == 0 or est) else "normal")
            x += mm
        cur.y += altos[i]

    comienzo = altos[0] + (altos[1] if len(altos) > 1 else 0) + 1   # el encabezado no queda solo al pie de la hoja
    if b.texto:
        cur.necesita(5.6 + comienzo)
        cur.texto(izq, b.texto, fontsize=8.8, weight="bold", color=AZUL_MEDIO)
        cur.y += 5.6
    cur.necesita(comienzo)
    for i, alto in enumerate(altos):
        if cur.necesita(alto + 1) and i > 0:
            dibujar(0)
        dibujar(i)
    cur.y += 3


def _medidas_figura(b: Bloque, ancho: float) -> tuple[float, float]:
    """(ancho, alto) en mm de una figura, ajustada al ancho de la hoja y al alto máximo."""
    alto_px, ancho_px = b.imagen.shape[:2]
    alto = min(_FIGURA_MAX_MM, ancho * alto_px / ancho_px)
    return alto * ancho_px / alto_px, alto


def _renglones(texto: str, ancho: float) -> list[tuple[bool, float, str]]:
    """(lleva viñeta, sangría en mm, renglón) de un bloque «texto», partido al ancho de la hoja."""
    salida = []
    for p in parrafos(texto):
        vineta = p.startswith("• ")
        sangria = _VINETA_MM if vineta else 0.0
        partes = _partir(p[2:] if vineta else p, ancho - sangria, letra=_LETRA_TEXTO)
        salida += [(vineta and k == 0, sangria, r) for k, r in enumerate(partes)]
    return salida


def _leyenda(b: Bloque, ancho: float) -> list[str]:
    return _partir(b.texto, ancho, letra=_LETRA_LEYENDA) if b.texto else []


def _alto_figura(b: Bloque, ancho: float) -> float:
    return _medidas_figura(b, ancho)[1] + 8.4 + 3.6 * max(1, len(_leyenda(b, ancho)))


def _alto_con_lo_que_sigue(bloques: list[Bloque], i: int, ancho: float) -> float:
    """Alto [mm] que hay que reservar para que el título `i` no quede solo al pie de la hoja: el suyo, el de los
    subtítulos o el texto corto que lo siguen y el de la figura (o el comienzo) de lo que viene después."""
    alto = 0.0
    for b in bloques[i:i + 5]:
        if b.tipo == "seccion":
            alto += 10.5
        elif b.tipo == "sub":
            alto += 6.7
        elif b.tipo == "texto" and len(renglones := _renglones(b.texto, ancho)) <= 2:
            alto += 4.4 * len(renglones)
        elif b.tipo == "figura" and b.imagen is not None:
            return alto + _alto_figura(b, ancho)
        else:
            break
    return alto + 9


def agregar_bloques(doc: Documento, bloques: list[Bloque], titulo_defecto: str = "Memoria de cálculo") -> None:
    from ingro_brand.memoria.documento_pdf import MARGEN_LATERAL_MM, A4_MM
    izq = MARGEN_LATERAL_MM
    ancho = A4_MM[0] - 2 * MARGEN_LATERAL_MM
    cur = _Cursor(doc, titulo_defecto)

    def abrir(titulo: str) -> None:
        cur.continuacion = titulo
        fig = cur.pagina()
        tope = doc.encabezado(fig, titulo, 0)
        cur.y = (1 - tope) * doc._mm(fig)[1] + 1

    if not bloques or bloques[0].tipo != "titulo":
        abrir(titulo_defecto)

    for i, b in enumerate(bloques):
        t = b.tipo
        if t == "titulo":
            abrir(b.texto.strip() or titulo_defecto)
        elif t == "seccion":
            cur.necesita(max(22, _alto_con_lo_que_sigue(bloques, i, ancho)))
            cur.y += 2.5
            doc._caja(cur.fig, izq, cur.y - 0.8, ancho, 6.2, "#eef1f5")
            doc._caja(cur.fig, izq, cur.y - 0.8, 1.2, 6.2, AZUL)
            cur.texto(izq + 3, b.texto.strip(), fontsize=9.6, weight="bold", color=AZUL)
            doc.seccion(b.texto.strip() if len(b.texto.strip()) <= 78 else b.texto.strip()[:75] + "…", 1)
            cur.y += 8
        elif t == "sub":
            cur.necesita(max(14, _alto_con_lo_que_sigue(bloques, i, ancho)))
            cur.y += 1.5
            cur.texto(izq, b.texto.strip(), fontsize=8.8, weight="bold", color=AZUL_MEDIO)
            cur.y += 5.2
        elif t == "texto":
            for vineta, sangria, linea in _renglones(b.texto, ancho):
                cur.necesita(4.6)
                if vineta:
                    cur.texto(izq, "•", fontsize=_LETRA_TEXTO, color="#222222")
                cur.texto(izq + sangria, linea, fontsize=_LETRA_TEXTO, color="#222222")
                cur.y += 4.4
        elif t in MATEMATICOS:
            expr = mk.to_mathtext(b.texto.strip())
            usa_math = _mathtext_valido(expr)
            alto = 10.5 if (usa_math and mk.tiene_fraccion(b.texto)) else 5.6
            cur.necesita(alto)
            sangria = (len(b.texto) - len(b.texto.lstrip(" "))) * 1.4
            color = _COLORES[t]
            if usa_math:
                cur.texto(izq + 2 + sangria, expr, formula=True, fontsize=letra_que_entra(expr, ancho - 2 - sangria, 10.6, 5), color=color, weight="bold" if t == "resultado" else "normal")
            else:
                cur.texto(izq + 2 + sangria, mk.to_plain(b.texto.strip()), fontsize=7.8, fontfamily="monospace",
                          color=color, weight="bold" if t == "resultado" else "normal")
            cur.y += alto
        elif t == "ecuacion":
            usa_math = bool(b.extra) and _mathtext_valido(b.extra)
            alto = 10.5 if usa_math else 5.2
            cur.necesita(alto)
            if usa_math:
                cur.texto(izq + 6, b.extra, formula=True, fontsize=letra_que_entra(b.extra, ancho - 6, 10, 5), color=_COLORES["calculo"])
            else:
                cur.texto(izq + 6, b.texto, fontsize=7.8, fontfamily="monospace", color=_COLORES["calculo"])
            cur.y += alto
        elif t == "tabla":
            _tabla(doc, cur, b, izq, ancho)
        elif t in ("dato", "nota", "ok", "nok"):
            for linea in b.texto.split("\n"):
                partes = textwrap.wrap(linea, _COLS_MONO, subsequent_indent=" " * (len(linea) - len(linea.lstrip()) + 4),
                                       replace_whitespace=False, drop_whitespace=False) or [""]
                for parte in partes:
                    cur.necesita(_MM_MONO)
                    cur.texto(izq, parte, fontsize=7.6, fontfamily="monospace", color=_COLORES[t],
                              weight="bold" if t in ("ok", "nok") else "normal")
                    cur.y += _MM_MONO
        elif t == "bar":
            cur.necesita(4)
            fig = cur.fig
            fig.add_artist(_linea(fig, doc.x(fig, izq), doc.x(fig, izq + ancho), doc.y(fig, cur.y + 1.2),
                                  GRIS_CLARO, 0.6))
            cur.y += 3
        elif t == "sep":
            cur.y += 3
        elif t == "figura" and b.imagen is not None:
            ancho_mm, alto_mm = _medidas_figura(b, ancho)
            cur.necesita(_alto_figura(b, ancho))
            fig = cur.fig
            doc._imagen(fig, (doc.x(fig, izq + (ancho - ancho_mm) / 2), doc.y(fig, cur.y + alto_mm),
                              doc.x(fig, ancho_mm), alto_mm / doc._mm(fig)[1]), b.imagen)
            cur.y += alto_mm + 1
            for linea in _leyenda(b, ancho):
                fig.text(0.5, doc.y(fig, cur.y), linea, parse_math=False, ha="center", va="top", fontsize=_LETRA_LEYENDA, color="#555555")
                cur.y += 3.6
            cur.y += 2.4 if b.texto else 0


def exportar_pdf(memoria: Memoria, ruta: str) -> str:
    """Escribe la memoria completa en ``ruta`` y la devuelve."""
    doc = Documento(memoria.titulo, memoria.subtitulo, memoria.proyecto, producto=memoria.producto,
                    palabras_clave=memoria.palabras_clave, clase=memoria.clase, aviso=memoria.aviso)
    doc.portada(memoria.datos, memoria.resultados, memoria.nota_caratula)
    agregar_bloques(doc, list(memoria.bloques), memoria.clase)
    if memoria.alcance:
        doc.pagina_lista("Alcance y limitaciones", memoria.alcance)
    doc.guardar(ruta)
    return ruta
