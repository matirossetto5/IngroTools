#!/usr/bin/env python3
"""Exporta las memorias de cálculo a PDF con el formato INGROMA de
``documento_pdf`` (carátula, índice, membrete con logo, márgenes y
numeración): la del SPRFV de Edificio (diagramas de la nave, esquemas
de presiones, desarrollo del cálculo y alcance/limitaciones) y la
genérica de las demás tipologías.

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
from collections.abc import Callable, Sequence

from reportes import escena_3d, visual_edificio
from reportes.documento_pdf import DatosProyecto, Documento

PRODUCTO = "Ingrowind — CIRSOC 102-25"
PALABRAS_CLAVE = ("CIRSOC 102-25", "viento")
from gui.ejecutar_edificio_sprfv import ResultadoCalculo, generar_reporte
from viento102.edificio_sprfv.tipos import DireccionViento

# Convierte una escena 3D en una imagen RGB(A) (arreglo alto x ancho x 3|4). La interfaz pasa el visor de Qt
# (``ui.widgets.visor_3d.renderizar``) para que el PDF muestre el mismo 3D que la pantalla; sin él se usan los
# dibujos de matplotlib de siempre. Así este módulo no depende de Qt.
Renderizador = Callable[[escena_3d.Escena], object]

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
            "Se calculan los mínimos de paredes (0,75 kN/m²) y de cubierta (0,40 kN/m²) sobre las",
            "áreas proyectadas, y se compara solo la fuerza horizontal de paredes. La de cubierta no",
            "se integra (depende de la forma); el mínimo es un caso de carga separado, no recorta",
            "las presiones.",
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


_PIE_3D = ("Flechas normales a cada cara, de largo proporcional a |p|: la presión llega a la cara, la succión "
           "sale de ella. Valores de p neta en kN/m².")

_ALCANCE_GENERICO = [
    ("Vistas 3D", [
        "Las vistas son esquemáticas, para verificar de un vistazo los datos y el signo de las",
        "acciones. No reemplazan las figuras del reglamento: la ubicación y el ancho de las zonas,",
        "y las dimensiones de elementos auxiliares, pueden estar simplificados.",
    ]),
    ("Fuente normativa", [
        "Todo valor y fórmula citados provienen del Reglamento CIRSOC 102-25. Ante cualquier",
        "duda, verificar contra el artículo, tabla o figura citado en cada línea de la memoria.",
    ]),
    ("Responsabilidad", [
        "Ayuda de cálculo. La verificación final y la responsabilidad profesional del diseño",
        "quedan a cargo del ingeniero actuante.",
    ]),
]


def _datos_sprfv(args: argparse.Namespace, r: ResultadoCalculo) -> list[tuple[str, str]]:
    return [
        ("Dimensión paralela a la cumbrera", f"{args.cumbrera:.2f} m"),
        ("Dimensión normal a la cumbrera", f"{args.normal_cumbrera:.2f} m"),
        ("Altura media de cubierta h", f"{args.altura:.2f} m"),
        ("Ángulo de cubierta θ", f"{args.theta:.1f}°"),
        ("Velocidad básica V", f"{args.v:.1f} m/s"),
        ("Categoría de exposición", r.exposicion.value),
        ("Clasificación de cerramiento", r.clasificacion.value),
        ("Factor topográfico Kzt", f"{args.kzt:.3f}" if not r.kzt_variable else
         " / ".join(f"{k:.3f}" for k in r.kzt_por_direccion.values()) + " (normal / paralelo, a h; ver memoria)"),
        ("Altitud", f"{args.altitud:.0f} m s.n.m."),
        *([("Rumbo de la cumbrera", f"{args.rumbo_cumbrera % 180:g}° desde el Norte")]
          if getattr(args, "rumbo_cumbrera", None) is not None else []),
    ]


def _pagina_geometria(doc: Documento, geo: visual_edificio.GeometriaValida, renderizar: Renderizador | None) -> None:
    fig = doc.nueva_pagina()
    x0, y0, x1, _ = doc.area(fig)
    tope = doc.encabezado(fig, "Geometría de la nave (esquema ilustrativo)", 2) - doc._f(fig, 4)
    ancho = x1 - x0
    alto = tope - y0
    corte = y0 + alto * 0.36              # la vista 3D ocupa el 60 % superior; planta y gablete, el resto
    if renderizar is not None:
        eje = fig.add_axes((x0, corte + 0.02, ancho, tope - corte - 0.02))
        eje.imshow(renderizar(escena_3d.escena_nave(geo)), interpolation="lanczos")
        eje.axis("off")
    else:
        visual_edificio._dibujar_3d(fig.add_axes((x0, corte + 0.01, ancho, tope - corte - 0.04),
                                                 projection="3d"), geo)
    base = y0 + doc._f(fig, 4)
    visual_edificio._dibujar_planta(fig.add_axes((x0 + 0.03, base + 0.02, ancho * 0.42, corte - base - 0.07)), geo)
    visual_edificio._dibujar_gablete(fig.add_axes((x0 + ancho * 0.56, base + 0.02, ancho * 0.42,
                                                   corte - base - 0.07)), geo)


def _paginas_direccion(doc: Documento, geo, r: ResultadoCalculo, direccion: DireccionViento, gcpi_positivo: bool,
                       techo_succion: bool, renderizar: Renderizador | None) -> None:
    nombre = ("Viento normal a la cumbrera" if direccion == DireccionViento.NORMAL_A_CUMBRERA
              else "Viento paralelo a la cumbrera")
    fig = doc.nueva_pagina(apaisada=True)
    x0, y0, x1, y1 = doc.area(fig)
    # El esquema limpia la figura: se dibuja primero y el título de la página después. La planta va siempre a todo
    # el ancho (así los rótulos de las zonas entran sin pisarse); el 3D, en la hoja siguiente.
    visual_edificio.dibujar_esquema_presiones(fig, geo, r.resultados[direccion], direccion, gcpi_positivo,
                                              techo_succion, con_3d=False, rect=(x0, y0, x1, y1 - 0.085),
                                              rumbo_cumbrera=getattr(r.args, "rumbo_cumbrera", None))
    doc.encabezado(fig, f"Presiones — {nombre.lower()}", 2)
    fig.text(x0, y1 - 0.05, visual_edificio.titulo_esquema_presiones(direccion, gcpi_positivo, techo_succion)
             .replace("--", "—") + " · zonas en planta", fontsize=8.5, color="#64738a", va="top")
    if renderizar is not None:
        escena = escena_3d.escena_presiones(geo, r.resultados[direccion], direccion, gcpi_positivo, techo_succion)
        doc.pagina_imagen(f"{nombre} — vista 3D", renderizar(escena), pie=_PIE_3D, nivel=2)
    else:
        fig3d = doc.nueva_pagina(apaisada=True)
        visual_edificio.dibujar_esquema_presiones(fig3d, geo, r.resultados[direccion], direccion, gcpi_positivo,
                                                  techo_succion, rect=(x0, y0, x1, y1 - 0.06), solo_3d=True)
        doc.encabezado(fig3d, f"{nombre} — vista 3D", 2)


def generar_memoria_pdf(
    ruta: str,
    args: argparse.Namespace,
    r: ResultadoCalculo,
    direccion_esquema: DireccionViento,
    caso_gcpi_positivo: bool,
    caso_techo_succion: bool,
    renderizar: Renderizador | None = None,
    proyecto: DatosProyecto | None = None,
    resultados: Sequence[tuple[str, str]] = (),
) -> None:
    """Arma el PDF completo en ``ruta``: carátula, índice, geometría, presiones por dirección (planta de zonas y
    vista 3D), memoria de cálculo en texto (mismo contenido que ``generar_reporte``) y alcance/limitaciones.
    ``direccion_esquema`` se conserva por compatibilidad: el PDF trae las dos direcciones."""
    del direccion_esquema
    geo = visual_edificio.geometria_valida(args.cumbrera, args.normal_cumbrera, args.altura, args.theta)
    doc = Documento("SPRFV de Edificio", "CIRSOC 102-25 — Capítulos 1 y 2, Procedimiento Direccional", proyecto,
                    producto=PRODUCTO, palabras_clave=PALABRAS_CLAVE)
    doc.portada(_datos_sprfv(args, r), resultados)
    insertos: list[tuple[str, Callable[[], object]]] = []
    if geo is not None:  # cada dibujo va a continuación del paso de la memoria al que corresponde
        insertos.append(("Datos de entrada", lambda: _pagina_geometria(doc, geo, renderizar)))
        for direccion in DireccionViento:
            clave = ("viento normal" if direccion == DireccionViento.NORMAL_A_CUMBRERA else "viento paralelo")
            insertos.append((clave, lambda d=direccion: _paginas_direccion(
                doc, geo, r, d, caso_gcpi_positivo, caso_techo_succion, renderizar)))
    doc.paginas_texto(generar_reporte(args), insertos=insertos)
    doc.pagina_lista("Alcance y limitaciones", _CONSIDERACIONES)
    doc.guardar(ruta)


def generar_memoria_generica(
    ruta: str,
    titulo: str,
    subtitulo: str,
    texto: str,
    datos: Sequence[tuple[str, str]] = (),
    resultados: Sequence[tuple[str, str]] = (),
    imagenes: Sequence[tuple[str, object]] = (),
    pie_imagenes: str = "",
    proyecto: DatosProyecto | None = None,
    destinos: Sequence[str] = (),
) -> None:
    """PDF de una tipología cualquiera: carátula con datos y resultados, índice, la memoria de texto con una página
    por vista 3D (ya renderizada por la interfaz) a continuación del paso al que pertenece y el alcance.
    ``destinos[k]`` es un texto del título del paso de la figura ``k``; sin él (o sin paso que coincida) la vista va
    antes del texto."""
    doc = Documento(titulo, subtitulo, proyecto, producto=PRODUCTO, palabras_clave=PALABRAS_CLAVE)
    doc.portada(datos, resultados)
    destinos = list(destinos) + [""] * (len(imagenes) - len(destinos))

    def pagina(nombre: str, imagen) -> Callable[[], object]:
        return lambda: doc.pagina_imagen(nombre or "Modelo 3D", imagen, pie=pie_imagenes, nivel=2)

    doc.paginas_texto(texto, insertos=[(d, pagina(n, im)) for d, (n, im) in zip(destinos, imagenes, strict=True)])
    doc.pagina_lista("Alcance y limitaciones", _ALCANCE_GENERICO)
    doc.guardar(ruta)


def imagenes_sprfv(args: argparse.Namespace, r: ResultadoCalculo, gcpi_positivo: bool, techo_succion: bool,
                   renderizar: Renderizador) -> tuple[list[tuple[str, object]], list[str]]:
    """Figuras del SPRFV para la memoria común (PDF, Word y texto): la nave en 3D con su planta y gablete y, por
    dirección, la planta de zonas y la vista 3D de presiones. Devuelve (imágenes, destinos): cada una va en el paso
    de la memoria que corresponde."""
    from matplotlib.figure import Figure

    from ingro_brand.memoria import figura_a_array

    geo = visual_edificio.geometria_valida(args.cumbrera, args.normal_cumbrera, args.altura, args.theta)
    if geo is None:
        return [], []

    def plano(dibujar: Callable[[Figure], None], tamano: tuple[float, float]):
        fig = Figure(figsize=tamano)
        dibujar(fig)
        return figura_a_array(fig, dpi=150)

    rumbo = getattr(args, "rumbo_cumbrera", None)
    imagenes = [("Geometría de la nave", renderizar(escena_3d.escena_nave(geo))),
                ("Planta y gablete", plano(lambda f: visual_edificio.dibujar_planta_gablete(f, geo), (9, 4)))]
    destinos = ["Datos de entrada", "Datos de entrada"]
    for direccion in DireccionViento:
        normal = direccion == DireccionViento.NORMAL_A_CUMBRERA
        nombre = "Viento normal a la cumbrera" if normal else "Viento paralelo a la cumbrera"
        zonas = r.resultados[direccion]
        imagenes.append((f"{nombre} — zonas en planta · "
                         + visual_edificio.titulo_esquema_presiones(direccion, gcpi_positivo, techo_succion)
                         .replace("--", "—"),
                         plano(lambda f, z=zonas, d=direccion: visual_edificio.dibujar_esquema_presiones(
                             f, geo, z, d, gcpi_positivo, techo_succion, con_3d=False, rumbo_cumbrera=rumbo),
                             (11, 7))))
        imagenes.append((f"{nombre} — vista 3D", renderizar(escena_3d.escena_presiones(
            geo, zonas, direccion, gcpi_positivo, techo_succion))))
        destinos += ["viento normal" if normal else "viento paralelo"] * 2
    return imagenes, destinos
