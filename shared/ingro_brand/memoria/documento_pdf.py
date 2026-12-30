"""Documento PDF con el formato único de las memorias de TODAS las herramientas INGROMA: hoja A4, márgenes fijos, membrete con el logo, pie con
la numeración «Página n de N», carátula con los datos de la obra, índice (con enlaces y marcadores cuando está
PyMuPDF) y metadatos del archivo.

Sin Qt: las páginas son ``matplotlib.figure.Figure`` y las imágenes 3D llegan ya renderizadas (arreglos RGBA).
Uso::

    doc = Documento("Cartel / pared libre", proyecto=DatosProyecto(obra="Galpón Norte"))
    doc.portada(datos, resultados)
    doc.pagina_imagen("Caso A", imagen)
    doc.paginas_texto(reporte)
    doc.guardar("memoria.pdf")
"""

from __future__ import annotations

import importlib.util
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from ingro_brand.memoria.modelo import DatosProyecto

A4_MM = (210.0, 297.0)
MARGEN_LATERAL_MM = 20.0
MARGEN_SUPERIOR_MM = 28.0      # deja lugar al membrete (logo + título + filete)
MARGEN_INFERIOR_MM = 22.0      # deja lugar al pie (filete + leyenda + número de página)
AZUL = "#1a3b5d"
AZUL_MEDIO = "#33475b"
GRIS = "#64738a"
GRIS_CLARO = "#c9d1db"
AUTOR = "INGROMA"
PRODUCTO = "INGROMA"   # valor por defecto; cada herramienta pasa el suyo a Documento(producto=...)
AVISO_RESPONSABILIDAD = ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad\n"
                         "profesional del diseño quedan a cargo del ingeniero actuante.")

_PATRON_SECCION = re.compile(r"^\d+\.\s")
_PATRON_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_PATRON_ZONA = re.compile(r"^\s*·\s")
_TAMAÑO_TEXTO = 7.6            # pt, monoespaciada: 88 columnas entran en 170 mm
_INTERLINEA = 1.32
_ENTRADAS_INDICE_POR_PAGINA = 44


@lru_cache(maxsize=2)
def _logo(alto_mm: float):
    """Isologo INGROMA (RGBA) a 300 dpi para el alto con que se imprime, desde los assets de ``ingro_brand`` y sin
    importar ese paquete (usa Qt)."""
    candidatos = []
    spec = importlib.util.find_spec("ingro_brand")
    if spec is not None and spec.origin:
        candidatos.append(Path(spec.origin).parent / "assets" / "wordmark-black.webp")
    candidatos.append(Path(__file__).resolve().parents[2] / "shared" / "ingro_brand" / "assets" / "wordmark-black.webp")
    for ruta in candidatos:
        if ruta.exists():
            try:
                import numpy as np
                from PIL import Image
                logo = Image.open(ruta).convert("RGBA")
                alto_px = round(alto_mm / 25.4 * 300)
                return np.asarray(logo.resize((round(alto_px * logo.width / logo.height), alto_px), Image.LANCZOS))
            except Exception:  # noqa: BLE001 -- sin logo el PDF sale igual, con el nombre en texto
                return None
    return None


def letra_que_entra(texto: str, ancho_mm: float, letra: float, minima: float, negrita: bool = False) -> float:
    """Tamaño de letra (hasta `letra`) con el que un renglón, también una ecuación, entra en `ancho_mm`."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    ancho = TextPath((0, 0), texto, size=letra, prop=FontProperties(weight="bold" if negrita else "normal")).get_extents().x1
    return max(minima, min(letra, letra * ancho_mm / (ancho * 25.4 / 72))) if ancho > 0 else letra


@dataclass
class _Pagina:
    fig: Figure
    apaisada: bool
    portada: bool = False


@dataclass
class _Entrada:
    texto: str
    nivel: int
    pagina: int                 # índice en la lista de páginas de contenido (0 = carátula)


class Documento:
    def __init__(self, titulo: str, subtitulo: str = "CIRSOC 102-25 — Acción del viento sobre las construcciones",
                 proyecto: DatosProyecto | None = None, producto: str = PRODUCTO,
                 palabras_clave: Sequence[str] = (), clase: str = "Memoria de cálculo", aviso: str = "") -> None:
        self.producto = producto
        self.clase = clase
        self.aviso = aviso or AVISO_RESPONSABILIDAD
        self.palabras_clave = tuple(palabras_clave)
        self.titulo = titulo
        self.subtitulo = subtitulo
        self.proyecto = proyecto or DatosProyecto()
        self._paginas: list[_Pagina] = []
        self._indice: list[_Entrada] = []

    # ------------------------------------------------------------------ geometría de la hoja
    @staticmethod
    def _mm(fig: Figure) -> tuple[float, float]:
        ancho, alto = fig.get_size_inches()
        return ancho * 25.4, alto * 25.4

    def x(self, fig: Figure, mm: float) -> float:
        return mm / self._mm(fig)[0]

    def y(self, fig: Figure, mm_desde_arriba: float) -> float:
        return 1 - mm_desde_arriba / self._mm(fig)[1]

    def area(self, fig: Figure) -> tuple[float, float, float, float]:
        """Rectángulo útil (izquierda, abajo, derecha, arriba) en fracción de figura, dentro de los márgenes."""
        ancho, alto = self._mm(fig)
        return (MARGEN_LATERAL_MM / ancho, MARGEN_INFERIOR_MM / alto,
                1 - MARGEN_LATERAL_MM / ancho, 1 - MARGEN_SUPERIOR_MM / alto)

    # ------------------------------------------------------------------ páginas
    def nueva_pagina(self, apaisada: bool = False) -> Figure:
        ancho, alto = A4_MM if not apaisada else A4_MM[::-1]
        fig = Figure(figsize=(ancho / 25.4, alto / 25.4))
        self._paginas.append(_Pagina(fig, apaisada))
        return fig

    def seccion(self, texto: str, nivel: int = 0) -> None:
        """Agrega una entrada al índice que apunta a la última página creada."""
        self._indice.append(_Entrada(texto, nivel, len(self._paginas) - 1))

    def encabezado(self, fig: Figure, texto: str, nivel: int = 0, indexar: bool = True) -> float:
        """Título de sección al tope del área útil; devuelve la coordenada y libre debajo."""
        x0, _, x1, y1 = self.area(fig)
        tamaño = 13 if nivel == 0 else 11
        fig.text(x0, y1, texto, fontsize=tamaño, weight="bold", color=AZUL, va="top")
        filete = y1 - (7.5 / self._mm(fig)[1])
        fig.add_artist(_linea(fig, x0, x1, filete, AZUL, 0.9))
        if indexar:
            self.seccion(texto, nivel)
        return filete - 4 / self._mm(fig)[1]

    def _caja(self, fig: Figure, x_mm: float, arriba_mm: float, ancho_mm: float, alto_mm: float, color: str) -> None:
        """Rectángulo relleno, sin borde, con coordenadas en mm desde el borde superior izquierdo de la hoja."""
        from matplotlib.patches import Rectangle
        fig.add_artist(Rectangle((self.x(fig, x_mm), self.y(fig, arriba_mm + alto_mm)), self.x(fig, ancho_mm),
                                 alto_mm / self._mm(fig)[1], transform=fig.transFigure, facecolor=color,
                                 edgecolor="none"))

    def _campo(self, fig: Figure, x_mm: float, arriba_mm: float, clave: str, valor: str) -> None:
        """Dato apilado: rótulo chico gris arriba y valor en negrita debajo."""
        fig.text(self.x(fig, x_mm), self.y(fig, arriba_mm), clave, fontsize=7.2, color=GRIS, va="top")
        fig.text(self.x(fig, x_mm), self.y(fig, arriba_mm + 3.6), valor, parse_math=False, fontsize=9.6, weight="bold",
                 color="#111111", va="top")

    def _titulo_bloque(self, fig: Figure, arriba_mm: float, texto: str) -> None:
        x0, _, x1, _ = self.area(fig)
        fig.text(x0, self.y(fig, arriba_mm), texto.upper(), fontsize=8.2, weight="bold", color=AZUL, va="top")
        fig.add_artist(_linea(fig, x0, x1, self.y(fig, arriba_mm + 5.2), AZUL, 0.8))

    def portada(self, datos: Sequence[tuple[str, str]] = (), resultados: Sequence[tuple[str, str]] = (),
                nota: str = "") -> Figure:
        fig = self.nueva_pagina()
        self._paginas[-1].portada = True
        ancho_mm = A4_MM[0]
        izq, der = MARGEN_LATERAL_MM, A4_MM[0] - MARGEN_LATERAL_MM
        ancho_util = der - izq
        # Franja de marca a sangre en el borde superior.
        self._caja(fig, 0, 0, ancho_mm, 9, AZUL)
        alto_logo = 15
        logo = _logo(alto_logo)
        if logo is not None:
            ancho_logo = alto_logo * logo.shape[1] / logo.shape[0]
            self._imagen(fig, (self.x(fig, izq), self.y(fig, 22 + alto_logo), self.x(fig, ancho_logo),
                               alto_logo / self._mm(fig)[1]), logo)
        else:
            fig.text(self.x(fig, izq), self.y(fig, 22), AUTOR, fontsize=26, weight="bold", color="#111111", va="top")

        # Título del documento.
        fig.text(self.x(fig, izq), self.y(fig, 54), self.clase.upper(), fontsize=11, weight="bold", color=GRIS,
                 va="top")
        fig.text(self.x(fig, izq), self.y(fig, 62), self.titulo,
                 fontsize=letra_que_entra(self.titulo, ancho_util, 24, 12, negrita=True), weight="bold", color=AZUL, va="top")
        fig.text(self.x(fig, izq), self.y(fig, 77), self.subtitulo, fontsize=9.5, color=GRIS, va="top")
        fig.add_artist(_linea(fig, self.x(fig, izq), self.x(fig, izq + 28), self.y(fig, 85), "#e0a526", 2.6))

        pie = A4_MM[1] - MARGEN_INFERIOR_MM - 10     # ahí empieza el aviso de responsabilidad

        # Tarjeta de la obra.
        y = 94.0
        p = self.proyecto
        if p.filas():
            alto = 36
            self._caja(fig, izq, y, ancho_util, alto, "#f1f4f8")
            self._caja(fig, izq, y, 1.8, alto, AZUL)
            fig.text(self.x(fig, izq + 7), self.y(fig, y + 5), p.obra or "Obra sin nombre",
                     fontsize=letra_que_entra(p.obra, ancho_util - 14, 15, 8, negrita=True) if p.obra else 15,
                     weight="bold", color=AZUL, va="top")
            linea = " · ".join(t for t in (p.comitente, p.ubicacion) if t)
            if linea:
                fig.text(self.x(fig, izq + 7), self.y(fig, y + 13), linea, fontsize=9.5, color=AZUL_MEDIO, va="top")
            otros = [(k, v) for k, v in p.filas() if k in ("Calculista", "Revisión", "Fecha")]
            for n, (clave, valor) in enumerate(otros):
                self._campo(fig, izq + 7 + n * 54, y + 23, clave, valor)
            y += alto + 11

        # Datos de entrada en dos columnas.
        if datos:
            self._titulo_bloque(fig, y, "Datos de entrada")
            y += 9
            mitad = (len(datos) + 1) // 2
            # Con muchos datos las filas se juntan un poco, así los resultados no pisan el aviso del pie.
            libre = pie - y - 7 - (12 + 6.8 * len(resultados) if resultados else 0)
            paso = max(8.0, min(10.2, libre / mitad))
            for n, (clave, valor) in enumerate(datos):
                col, fila = divmod(n, mitad)
                self._campo(fig, izq + 3 + col * (ancho_util / 2 + 2), y + fila * paso, clave, valor)
            y += mitad * paso + 7

        # Resultados principales: filas con fondo alternado y valores destacados.
        if resultados:
            self._titulo_bloque(fig, y, "Resultados principales")
            y += 8
            for n, (clave, valor) in enumerate(resultados):
                if n % 2 == 0:
                    self._caja(fig, izq, y - 1.2, ancho_util, 6.8, "#f1f4f8")
                fig.text(self.x(fig, izq + 3), self.y(fig, y + 0.4), clave, fontsize=9, color=AZUL_MEDIO, va="top")
                fig.text(self.x(fig, der - 3), self.y(fig, y + 0.2), valor, parse_math=False, fontsize=10, color=AZUL, ha="right",
                         weight="bold", va="top")
                y += 6.8
            y += 4
        if nota:
            fig.text(self.x(fig, izq), self.y(fig, y), nota, fontsize=8, color=GRIS, va="top", wrap=True)
        if y <= pie + 4:                             # si no hay lugar, está igual en «Alcance y limitaciones»
            fig.text(0.5, self.y(fig, A4_MM[1] - MARGEN_INFERIOR_MM - 2), self.aviso, fontsize=7.5,
                     color="#888888", style="italic", ha="center", va="bottom")
        self.seccion("Carátula")
        return fig

    def pagina_imagen(self, titulo: str, imagen, pie: str = "", nivel: int = 1) -> Figure:
        """Imagen del visor 3D en hoja apaisada, ajustada al área útil y con su título de sección."""
        fig = self.nueva_pagina(apaisada=True)
        x0, y0, x1, _ = self.area(fig)
        tope = self.encabezado(fig, titulo, nivel) if titulo else self.area(fig)[3]
        piso = y0 + (self._f(fig, 8) if pie else 0)
        self._imagen(fig, (x0, piso, x1 - x0, tope - piso), imagen)
        if pie:
            fig.text(0.5, y0 + self._f(fig, 2), pie, ha="center", fontsize=8, color="#555555", wrap=True)
        return fig

    def paginas_texto(self, texto: str, titulo: str = "Memoria de cálculo",
                      insertos: Sequence[tuple[str, Callable[[], object]]] = ()) -> None:
        """Reporte de texto monoespaciado, paginado dentro del área útil. Las líneas «N. Título» del reporte
        entran al índice; un título nunca queda solo al pie de una página.

        ``insertos`` son pares (destino, función que agrega sus páginas): cada uno se intercala al terminar el paso
        cuyo título contiene el destino (sin distinguir mayúsculas), así las figuras quedan junto a su cálculo. Los
        que no tienen paso se agregan antes del texto."""
        lineas = texto.split("\n")
        # El encabezado de texto del reporte (═══ / MEMORIA DE CÁLCULO — … / ═══) ya lo dice la sección.
        while lineas and (not lineas[0].strip() or set(lineas[0].strip()) <= {"═", "─"}
                          or lineas[0].strip().startswith("MEMORIA DE CÁLCULO")):
            lineas.pop(0)
        paso_mm = _TAMAÑO_TEXTO * _INTERLINEA * 25.4 / 72
        lineas = _ajustar(lineas, int((A4_MM[0] - 2 * MARGEN_LATERAL_MM) / (0.6 * _TAMAÑO_TEXTO * 25.4 / 72)))
        cortes = self._cortes_de_insertos(lineas, insertos)
        for _, agregar in cortes.pop(-1, []):  # sin paso: antes del texto
            agregar()
        primera = True
        i = 0
        while i < len(lineas):
            fig = self.nueva_pagina()
            x0, y0, _, _ = self.area(fig)
            tope = self.encabezado(fig, titulo, 0, indexar=primera) if primera else self.area(fig)[3]
            if not primera:
                fig.text(x0, tope, f"{titulo} (continuación)", fontsize=8, color=GRIS, va="top", style="italic")
                tope -= self._f(fig, 6)
            primera = False
            capacidad = int((tope - y0) * self._mm(fig)[1] / paso_mm)
            fin = min(len(lineas), i + capacidad)
            # No dejar un título de sección (ni la línea en blanco que lo precede) en las últimas 3 líneas.
            if fin < len(lineas):
                for j in range(fin - 1, max(i, fin - 3) - 1, -1):
                    if _PATRON_SECCION.match(lineas[j]):
                        fin = j
                        break
            # Un paso con figuras termina su página: las figuras entran justo después de su último renglón.
            fin = min([fin, *(c for c in cortes if i < c < fin)])
            y = tope
            for linea in lineas[i:fin]:
                despojada = linea.strip()
                peso, color, tamaño = "normal", "#111111", _TAMAÑO_TEXTO
                if despojada and set(despojada) <= {"═", "─"}:
                    color = "#9aa5b1"
                elif _PATRON_SECCION.match(linea):
                    peso, color, tamaño = "bold", AZUL, _TAMAÑO_TEXTO + 0.8
                    self.seccion(despojada if len(despojada) <= 78 else despojada[:75] + "…", 1)
                elif _PATRON_SUBSECCION.match(linea):
                    peso, color = "bold", AZUL_MEDIO
                elif _PATRON_ZONA.match(linea):
                    peso = "bold"
                fig.text(x0, y, linea, fontsize=tamaño, fontfamily="monospace", weight=peso, color=color, va="top")
                y -= self._f(fig, paso_mm)
            i = fin if fin > i else i + 1
            for c in sorted(c for c in cortes if c <= i):
                for _, agregar in cortes.pop(c):
                    agregar()
        for c in sorted(cortes):
            for _, agregar in cortes[c]:
                agregar()

    @staticmethod
    def _cortes_de_insertos(lineas: list[str], insertos) -> dict[int, list]:
        """Línea donde termina el paso de cada inserto (-1 si ningún paso lo reclama)."""
        inicios = [k for k, linea in enumerate(lineas) if _PATRON_SECCION.match(linea)]
        cortes: dict[int, list] = {}
        for destino, agregar in insertos:
            corte = -1
            if destino:
                for n, k in enumerate(inicios):
                    if destino.casefold() in lineas[k].casefold():
                        corte = inicios[n + 1] if n + 1 < len(inicios) else len(lineas)
                        break
            cortes.setdefault(corte, []).append((destino, agregar))
        return cortes

    def pagina_lista(self, titulo: str, items: Sequence[tuple[str, Sequence[str]]]) -> Figure:
        """Página de viñetas con título (p. ej. «Alcance y limitaciones»). Cada párrafo se reacomoda al ancho
        de la hoja, así que no importan los cortes de línea con los que venga escrito."""
        import textwrap
        fig = self.nueva_pagina()
        x0, _, _, _ = self.area(fig)
        y = self.encabezado(fig, titulo, 0)
        for subtitulo, lineas in items:
            fig.text(x0, y, subtitulo, fontsize=9.5, weight="bold", color=AZUL_MEDIO, va="top")
            fig.add_artist(_linea(fig, x0, x0 + self._fx(fig, 6), y - self._f(fig, 5.2), AZUL, 1.2))
            y -= self._f(fig, 7.2)
            parrafo = " ".join(" ".join(lineas).replace(" -- ", " — ").replace("--", "—").split())
            for linea in textwrap.wrap(parrafo, 104):
                fig.text(x0, y, linea, fontsize=8.4, color="#222222", va="top")
                y -= self._f(fig, 4.4)
            y -= self._f(fig, 4.5)
        return fig

    # ------------------------------------------------------------------ armado final
    def _paginas_indice(self, desplazamiento: int) -> list[tuple[Figure, list[tuple[_Entrada, float]]]]:
        entradas = [e for e in self._indice if e.texto != "Carátula"]
        hojas = []
        for k in range(max(1, math.ceil(len(entradas) / _ENTRADAS_INDICE_POR_PAGINA))):
            fig = Figure(figsize=(A4_MM[0] / 25.4, A4_MM[1] / 25.4))
            x0, _, x1, _ = self.area(fig)
            y = self.encabezado(fig, "Índice" if k == 0 else "Índice (continuación)", 0, indexar=False)
            posiciones = []
            render = FigureCanvasAgg(fig).get_renderer()
            for e in entradas[k * _ENTRADAS_INDICE_POR_PAGINA:(k + 1) * _ENTRADAS_INDICE_POR_PAGINA]:
                sangria = x0 + self._fx(fig, 6 * e.nivel)
                numero = str(e.pagina + 1 + desplazamiento)
                texto = fig.text(sangria, y, e.texto, fontsize=10 if e.nivel == 0 else 9, va="top",
                                 weight="bold" if e.nivel == 0 else "normal",
                                 color=AZUL if e.nivel == 0 else "#222222")
                fig.text(x1, y, numero, fontsize=9.5, va="top", ha="right", color=AZUL_MEDIO)
                # Puntos guía desde el final real del título hasta el número de página.
                caja = texto.get_window_extent(render).transformed(fig.transFigure.inverted())
                inicio = caja.x1 + self._fx(fig, 2)
                fin = x1 - self._fx(fig, 2.5 * len(numero) + 3)
                if fin > inicio:
                    fig.add_artist(_linea(fig, inicio, fin, y - self._f(fig, 3.2), GRIS_CLARO, 0.9, (0, (1, 3))))
                posiciones.append((e, y))
                y -= self._f(fig, 6.6 if e.nivel == 0 else 5.4)
            hojas.append((fig, posiciones))
        return hojas

    def _membrete(self, fig: Figure, numero: int, total: int, portada: bool) -> None:
        x0, _, x1, _ = self.area(fig)
        alto = self._mm(fig)[1]
        if not portada:
            alto_mm = 7.0
            logo = _logo(alto_mm)
            if logo is not None:
                ancho_mm = alto_mm * logo.shape[1] / logo.shape[0]
                self._imagen(fig, (x0, self.y(fig, 10 + alto_mm), self.x(fig, ancho_mm), alto_mm / alto), logo)
            else:
                fig.text(x0, self.y(fig, 10), AUTOR, fontsize=12, weight="bold", va="top")
            fig.text(x1, self.y(fig, 10), f"{self.clase} — {self.titulo}", fontsize=8.5, weight="bold",
                     color=AZUL, ha="right", va="top")
            segunda = " · ".join(p for p in (self.proyecto.obra, self.proyecto.comitente) if p) or self.subtitulo
            fig.text(x1, self.y(fig, 14.2), segunda, fontsize=7.5, color=GRIS, ha="right", va="top")
            fig.add_artist(_linea(fig, x0, x1, self.y(fig, 19.5), AZUL, 0.8))
        y_pie = MARGEN_INFERIOR_MM - 9
        fig.add_artist(_linea(fig, x0, x1, (y_pie + 4.5) / alto, GRIS_CLARO, 0.6))
        izquierda = f"{AUTOR} · {self.producto}"
        centro = f"Rev. {self.proyecto.revision} · {self.proyecto.fecha.strftime('%d/%m/%Y')}"
        fig.text(x0, y_pie / alto, izquierda, fontsize=7, color=GRIS, va="bottom")
        fig.text(0.5, y_pie / alto, centro, fontsize=7, color=GRIS, va="bottom", ha="center")
        fig.text(x1, y_pie / alto, f"Página {numero} de {total}", fontsize=7.5, color=AZUL_MEDIO, va="bottom",
                 ha="right", weight="bold")

    def guardar(self, ruta: str) -> None:
        if not self._paginas or not self._paginas[0].portada:
            raise ValueError("El documento necesita una carátula (llamar a portada() primero).")
        n_indice = max(1, math.ceil(len([e for e in self._indice if e.texto != "Carátula"])
                                    / _ENTRADAS_INDICE_POR_PAGINA))
        hojas_indice = self._paginas_indice(desplazamiento=n_indice)
        orden = [self._paginas[0]] + [_Pagina(f, False) for f, _ in hojas_indice] + self._paginas[1:]
        total = len(orden)
        for n, pagina in enumerate(orden, start=1):
            self._membrete(pagina.fig, n, total, pagina.portada)

        metadatos = {"Title": f"{self.clase} — {self.titulo}", "Author": self.proyecto.calculista or AUTOR,
                     "Subject": self.subtitulo, "Creator": self.producto,
                     "Keywords": " ".join(p for p in (*self.palabras_clave, self.proyecto.obra) if p)}
        with PdfPages(ruta, metadata=metadatos) as pdf:
            for pagina in orden:
                pdf.savefig(pagina.fig)
        self._marcadores_y_enlaces(ruta, hojas_indice, n_indice)

    def _marcadores_y_enlaces(self, ruta: str, hojas_indice, n_indice: int) -> None:
        """Marcadores (panel lateral del visor) y enlaces del índice a cada página. Opcional: requiere PyMuPDF."""
        try:
            import pymupdf
        except ImportError:
            return
        doc = pymupdf.open(ruta)
        try:
            toc = [[1, "Carátula", 1], [1, "Índice", 2]]
            for e in self._indice:
                if e.texto != "Carátula":
                    nivel = min(e.nivel + 1, toc[-1][0] + 1)
                    toc.append([nivel, e.texto, e.pagina + 1 + n_indice])
            doc.set_toc(toc)
            for k, (fig, posiciones) in enumerate(hojas_indice):
                pagina = doc[1 + k]
                ancho_pt, alto_pt = pagina.rect.width, pagina.rect.height
                x0, _, x1, _ = self.area(fig)
                for e, y in posiciones:
                    arriba = (1 - y) * alto_pt
                    rect = pymupdf.Rect(x0 * ancho_pt, arriba - 1, x1 * ancho_pt, arriba + 12)
                    pagina.insert_link({"kind": pymupdf.LINK_GOTO, "from": rect, "page": e.pagina + n_indice})
            doc.saveIncr()
        finally:
            doc.close()

    # ------------------------------------------------------------------ utilidades
    @staticmethod
    def _imagen(fig: Figure, rect: tuple[float, float, float, float], imagen) -> None:
        """Imagen en `rect` (fracciones de la hoja) con sus propios píxeles: con otra interpolación matplotlib la
        vuelve a muestrear en cada hoja, que es lento y engorda el PDF sin agregar detalle."""
        eje = fig.add_axes(rect)
        eje.imshow(imagen, interpolation="none")
        eje.axis("off")

    def _f(self, fig: Figure, mm: float) -> float:
        """mm verticales -> fracción de figura."""
        return mm / self._mm(fig)[1]

    def _fx(self, fig: Figure, mm: float) -> float:
        return mm / self._mm(fig)[0]


def _ajustar(lineas: list[str], columnas: int) -> list[str]:
    """Corta las líneas más anchas que el área útil, con sangría colgante (sin salirse del margen derecho)."""
    import textwrap
    salida = []
    for linea in lineas:
        if len(linea) <= columnas:
            salida.append(linea)
            continue
        sangria = " " * (len(linea) - len(linea.lstrip()) + 4)
        salida += textwrap.wrap(linea, columnas, subsequent_indent=sangria, break_long_words=True,
                                drop_whitespace=True, replace_whitespace=False) or [linea]
    return salida


def _linea(fig: Figure, x0: float, x1: float, y: float, color: str, ancho: float, estilo: str = "-"):
    from matplotlib.lines import Line2D
    return Line2D([x0, x1], [y, y], transform=fig.transFigure, color=color, linewidth=ancho, linestyle=estilo)
