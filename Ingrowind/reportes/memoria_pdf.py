#!/usr/bin/env python3
"""Exporta la memoria de cálculo del SPRFV de Edificio a un PDF
multi-página (portada, diagramas de la nave, esquema de presiones,
desarrollo del cálculo y alcance/limitaciones).

Reusa exactamente los mismos datos que ya calcula
``ejecutar_edificio_sprfv.calcular_resultados`` y los mismos dibujos
que ``visual_edificio`` (vista geométrica y esquema de presiones) --
no agrega ningún cálculo nuevo, solo compagina lo que ya existía en
texto plano / figuras de matplotlib en un documento imprimible.

Usa ``matplotlib.backends.backend_pdf.PdfPages`` en vez de una
librería de PDF nueva porque matplotlib ya es una dependencia del
proyecto (vistas 2D/3D) -- no hace falta instalar nada más.
"""

from __future__ import annotations

import argparse
import re
from datetime import date

from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from reportes import visual_edificio
from gui.ejecutar_edificio_sprfv import ResultadoCalculo, generar_reporte
from viento102.edificio_sprfv.tipos import DireccionViento

_TAMAÑO_A4 = (8.27, 11.69)

_CONSIDERACIONES = [
    (
        "Alcance normativo",
        [
            "Cubre el SPRFV (Sistema Principal Resistente a la Fuerza de Viento) de un",
            "edificio a dos aguas, Procedimiento Direccional, Capítulos 1 y 2 del",
            "CIRSOC 102-25 (ed. julio 2025). No incluye Componentes y Revestimientos",
            "(C&R, Cap. 5), ni otras tipologías (Cartel, Cubierta Aislada, Silos, etc.).",
        ],
    ),
    (
        "Factor de ráfaga G",
        [
            "Según el método elegido: G = 0,85 fijo (Art. 1.9.1), G calculado para",
            "edificio rígido (Ec. 1.9-6) o Gf para edificio flexible (Ec. 1.9-10, con n1",
            "y β ingresados o n1 estimada por el Art. 1.9.3), o un valor forzado. Con G",
            "de rígido no se verifica n1 ≥ 1 Hz; G y Gf se toman como la envolvente de",
            "las dos direcciones. Ver el detalle en «Coeficientes generales».",
        ],
    ),
    (
        "Factor topográfico Kzt",
        [
            "Se asume Kzt = 1,0 (sin efectos topográficos) salvo que se indique un",
            "valor explícito. Este cálculo no deriva Kzt de una geometría real de",
            "loma, escarpa o colina (Art. 1.8) -- si el terreno lo amerita, debe",
            "calcularse aparte y cargarse como dato.",
        ],
    ),
    (
        "Pared a barlovento",
        [
            "Se evalúa con una única qz en z = h (altura media de cubierta), sin",
            "estratificar la pared en franjas de altura variable (simplificación",
            "conservadora/simple del Art. 2.4.1, razonable para h moderado).",
        ],
    ),
    (
        "Carga mínima (Art. 2.1.5)",
        [
            "Se informa como valor de referencia únicamente -- no se aplica ni",
            "recorta el cálculo de arriba. Verificarla requiere integrar presión",
            "por área real de cada superficie, que este proyecto no deriva",
            "automáticamente de la geometría de entrada.",
        ],
    ),
    (
        "Geometría de los diagramas",
        [
            "Los esquemas de esta memoria (planta, gablete, 3D, esquema de",
            "presiones) son ilustrativos, para verificación visual rápida de los",
            "datos cargados -- no son un \"director geométrico\" normativo. En",
            "particular: h es la altura media de cubierta (alero si θ ≤ 10°); para",
            "θ > 10° el alero y la cumbrera se dibujan a h ∓ (normal_cumbrera/4)·tan(θ), y el",
            "ancho de las franjas de cubierta de baja pendiente (0-h/2, h/2-h, h-2h,",
            ">2h) se dibuja en esos quiebres literales en vez del ancho \"a\" real",
            "(Fig. 2.4-1), que este proyecto no deriva geométricamente.",
        ],
    ),
    (
        "Fuente normativa",
        [
            "Todo valor y fórmula citados provienen de Reglamento-CIRSOC-102-25.pdf",
            "(fuente de verdad única del proyecto). Ante cualquier duda, verificar",
            "contra el artículo/tabla/figura citado en cada línea de esta memoria.",
        ],
    ),
]


def _pagina_portada(args: argparse.Namespace, r: ResultadoCalculo) -> Figure:
    fig = Figure(figsize=_TAMAÑO_A4)
    eje = fig.add_axes((0, 0, 1, 1))
    eje.axis("off")
    eje.set_xlim(0, 1)
    eje.set_ylim(0, 1)

    eje.text(0.5, 0.86, "MEMORIA DE CÁLCULO", ha="center", fontsize=24, weight="bold", color="#1a3b5d")
    eje.text(0.5, 0.815, "SPRFV de Edificio", ha="center", fontsize=16, color="#1a3b5d")
    eje.text(
        0.5,
        0.78,
        "CIRSOC 102-25 -- Reglamento Argentino de Acción del Viento sobre las Construcciones\n"
        "(edición julio 2025), Capítulos 1 y 2 -- Procedimiento Direccional",
        ha="center",
        fontsize=10,
        color="#444444",
    )
    eje.plot([0.15, 0.85], [0.74, 0.74], color="#1a3b5d", linewidth=1.2)

    datos = [
        ("Dimensión paralela a la cumbrera", f"{args.cumbrera:.2f} m"),
        ("Dimensión normal a la cumbrera", f"{args.normal_cumbrera:.2f} m"),
        ("Altura media de cubierta h", f"{args.altura:.2f} m"),
        ("Ángulo de cubierta θ", f"{args.theta:.1f}°"),
        ("Velocidad básica V", f"{args.v:.1f} m/s"),
        ("Categoría de exposición", r.exposicion.value),
        ("Clasificación de cerramiento", r.clasificacion.value),
        ("Factor topográfico Kzt", f"{args.kzt:.3f}"),
        ("Altitud", f"{args.altitud:.0f} m s.n.m."),
    ]
    y = 0.66
    for etiqueta, valor in datos:
        eje.text(0.15, y, etiqueta, fontsize=9.5, color="#333333")
        eje.text(0.68, y, valor, fontsize=9.5, weight="bold", color="#111111", ha="right")
        y -= 0.03

    eje.text(
        0.5,
        0.16,
        "Herramienta propia de cálculo de cargas de viento -- INGROMA / Solana SRL",
        ha="center",
        fontsize=9,
        color="#666666",
    )
    eje.text(0.5, 0.13, f"Generado el {date.today().strftime('%d/%m/%Y')}", ha="center", fontsize=9, color="#666666")
    eje.text(
        0.5,
        0.06,
        "Este documento es una ayuda de cálculo interna. La verificación final y la\n"
        "responsabilidad profesional del diseño quedan a cargo del ingeniero actuante.",
        ha="center",
        fontsize=8,
        color="#888888",
        style="italic",
    )
    return fig


def _pagina_diagramas_geometricos(geo: visual_edificio.GeometriaValida) -> Figure:
    fig = Figure(figsize=_TAMAÑO_A4)
    fig.suptitle("Geometría de la nave (esquema ilustrativo)", fontsize=13, weight="bold", color="#1a3b5d")
    eje_planta = fig.add_axes((0.08, 0.55, 0.4, 0.32))
    eje_gablete = fig.add_axes((0.55, 0.55, 0.4, 0.32))
    eje_3d = fig.add_axes((0.15, 0.08, 0.7, 0.4), projection="3d")
    visual_edificio._dibujar_planta(eje_planta, geo)
    visual_edificio._dibujar_gablete(eje_gablete, geo)
    visual_edificio._dibujar_3d(eje_3d, geo)
    return fig


def _pagina_esquema_presiones(
    geo: visual_edificio.GeometriaValida,
    r: ResultadoCalculo,
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> Figure:
    fig = Figure(figsize=(_TAMAÑO_A4[1], _TAMAÑO_A4[0]))  # apaisado, más lugar para los 2 esquemas
    visual_edificio.dibujar_esquema_presiones(
        fig, geo, r.resultados[direccion], direccion, caso_gcpi_positivo, caso_techo_succion
    )
    return fig


def _pagina_presiones_3d(
    geo: visual_edificio.GeometriaValida,
    r: ResultadoCalculo,
    direccion: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> Figure:
    fig = Figure(figsize=(_TAMAÑO_A4[1], _TAMAÑO_A4[0]))
    visual_edificio.dibujar_presiones_3d(
        fig, geo, r.resultados[direccion], direccion, caso_gcpi_positivo, caso_techo_succion
    )
    return fig


_PATRON_SECCION = re.compile(r"^\d+\.\s")
_PATRON_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")
_PATRON_ZONA = re.compile(r"^\s*·\s")

_LINEAS_POR_PAGINA = 62


def _paginas_texto(texto: str) -> list[Figure]:
    lineas = texto.split("\n")
    paginas = [lineas[i : i + _LINEAS_POR_PAGINA] for i in range(0, len(lineas), _LINEAS_POR_PAGINA)]

    figuras = []
    total = len(paginas)
    for n, bloque in enumerate(paginas, start=1):
        fig = Figure(figsize=_TAMAÑO_A4)
        eje = fig.add_axes((0, 0, 1, 1))
        eje.axis("off")
        eje.set_xlim(0, 1)
        eje.set_ylim(0, 1)

        y = 0.97
        paso = 0.95 / _LINEAS_POR_PAGINA
        for linea in bloque:
            despojada = linea.strip()
            peso = "normal"
            color = "#111111"
            tamaño = 7.6
            if despojada and set(despojada) in ({"═"}, {"─"}):
                color = "#9aa5b1"
            elif _PATRON_SECCION.match(linea) or despojada.startswith("MEMORIA DE CÁLCULO"):
                peso, color, tamaño = "bold", "#1a3b5d", 8.4
            elif _PATRON_SUBSECCION.match(linea):
                peso, color = "bold", "#33475b"
            elif _PATRON_ZONA.match(linea):
                peso = "bold"
            eje.text(
                0.04,
                y,
                linea,
                fontsize=tamaño,
                fontfamily="monospace",
                weight=peso,
                color=color,
                va="top",
            )
            y -= paso

        eje.text(0.96, 0.015, f"Página {n} / {total}", fontsize=7, color="#888888", ha="right")
        figuras.append(fig)
    return figuras


def _pagina_consideraciones() -> Figure:
    fig = Figure(figsize=_TAMAÑO_A4)
    eje = fig.add_axes((0, 0, 1, 1))
    eje.axis("off")
    eje.set_xlim(0, 1)
    eje.set_ylim(0, 1)

    eje.text(0.05, 0.96, "ALCANCE Y LIMITACIONES", fontsize=14, weight="bold", color="#1a3b5d")
    eje.plot([0.05, 0.95], [0.935, 0.935], color="#1a3b5d", linewidth=1.0)

    y = 0.90
    for titulo, lineas in _CONSIDERACIONES:
        eje.text(0.05, y, f"• {titulo}", fontsize=9.5, weight="bold", color="#33475b")
        y -= 0.024
        for linea in lineas:
            eje.text(0.08, y, linea, fontsize=8, color="#222222")
            y -= 0.0175
        y -= 0.012
    return fig


def generar_memoria_pdf(
    ruta: str,
    args: argparse.Namespace,
    r: ResultadoCalculo,
    direccion_esquema: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
) -> None:
    """Arma el PDF completo en ``ruta``: portada, diagramas geométricos,
    esquema de presiones y vista 3D con flechas por dirección, memoria de cálculo en texto
    (mismo contenido que ``generar_reporte``) y alcance/limitaciones.
    """

    geo = visual_edificio.geometria_valida(args.cumbrera, args.normal_cumbrera, args.altura, args.theta)
    texto = generar_reporte(args)

    with PdfPages(ruta) as pdf:
        pdf.savefig(_pagina_portada(args, r))
        if geo is not None:
            pdf.savefig(_pagina_diagramas_geometricos(geo))
            for direccion in DireccionViento:
                pdf.savefig(
                    _pagina_esquema_presiones(geo, r, direccion, caso_gcpi_positivo, caso_techo_succion)
                )
                pdf.savefig(
                    _pagina_presiones_3d(geo, r, direccion, caso_gcpi_positivo, caso_techo_succion)
                )
        for pagina in _paginas_texto(texto):
            pdf.savefig(pagina)
        pdf.savefig(_pagina_consideraciones())
