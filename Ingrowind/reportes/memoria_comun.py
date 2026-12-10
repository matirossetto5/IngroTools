"""Puente entre las memorias de texto de Ingrowind y el motor común de memorias de la plataforma
(`shared/ingro_brand/memoria`): Word y texto con el mismo formato que en las demás herramientas.

El reporte de Ingrowind es texto monoespaciado con pasos «N. Título» y subpasos «  N.M …»: los pasos y
subpasos pasan a bloques `seccion`/`sub` (entran al índice) y el resto se conserva como `dato` (columnas
alineadas con espacios).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

PRODUCTO = "Ingrowind — CIRSOC 102-25"
SUBTITULO = "CIRSOC 102-25 — Acción del viento sobre las construcciones"
ALCANCE = (("Responsabilidad", ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad "
                                "profesional del diseño quedan a cargo del ingeniero actuante.",)),)
_SECCION = re.compile(r"^\d+\.\s")
_SUBSECCION = re.compile(r"^\s{2}\d+\.\d+\s")


def bloques_desde_texto(texto: str, titulo: str = "") -> list[Bloque]:
    lineas = texto.split("\n")
    while lineas and (not lineas[0].strip() or set(lineas[0].strip()) <= {"═", "─"}
                      or lineas[0].strip().startswith("MEMORIA DE CÁLCULO")):
        lineas.pop(0)
    bloques = [Bloque("titulo", titulo or "Memoria de cálculo")]
    corrido: list[str] = []

    def vaciar() -> None:
        while corrido and not corrido[-1].strip():
            corrido.pop()
        if corrido:
            bloques.append(Bloque("dato", "\n".join(corrido)))
        corrido.clear()

    for linea in lineas:
        despojada = linea.strip()
        if despojada and set(despojada) <= {"═", "─"}:
            continue
        if _SECCION.match(linea):
            vaciar()
            bloques.append(Bloque("seccion", despojada))
        elif _SUBSECCION.match(linea):
            vaciar()
            bloques.append(Bloque("sub", despojada))
        elif not despojada and not corrido:
            continue
        else:
            corrido.append(linea.rstrip())
    vaciar()
    return bloques


def _con_figuras(bloques: list[Bloque], imagenes: Sequence[tuple[str, object]], destinos: Sequence[str],
                 pie: str) -> list[Bloque]:
    """Intercala las vistas 3D: cada una al terminar el paso cuyo título contiene su destino (sin distinguir
    mayúsculas), igual que el PDF. Sin destino o sin paso que coincida, justo después del título."""
    destinos = list(destinos) + [""] * (len(imagenes) - len(destinos))
    figuras = [(d.lower(), Bloque("figura", nombre or "Modelo 3D", imagen))
               for d, (nombre, imagen) in zip(destinos, imagenes, strict=True) if imagen is not None]
    if not figuras:
        return bloques
    secciones = [i for i, b in enumerate(bloques) if b.tipo == "seccion"]

    def fin_del_paso(destino: str) -> int | None:
        for k, i in enumerate(secciones):
            if destino and destino in bloques[i].texto.lower():
                return secciones[k + 1] if k + 1 < len(secciones) else len(bloques)
        return None

    antes: list[Bloque] = []
    despues: dict[int, list[Bloque]] = {}
    for destino, figura in figuras:
        pos = fin_del_paso(destino)
        (antes if pos is None else despues.setdefault(pos, [])).append(figura)
    salida: list[Bloque] = []
    for i, b in enumerate(bloques):
        salida += despues.get(i, [])
        salida.append(b)
        if i == 0:                      # el título del documento
            salida += antes
    salida += despues.get(len(bloques), [])
    if pie:
        salida.append(Bloque("nota", pie))
    return salida


def memoria_de_texto(titulo: str, texto: str, datos: Sequence[tuple[str, str]] = (),
                     resultados: Sequence[tuple[str, str]] = (), proyecto: DatosProyecto | None = None,
                     imagenes: Sequence[tuple[str, object]] = (), destinos: Sequence[str] = (),
                     pie_imagenes: str = "") -> Memoria:
    """`imagenes` son pares (leyenda, arreglo RGBA) ya renderizados (vistas 3D); salen en PDF y Word."""
    bloques = _con_figuras(bloques_desde_texto(texto, titulo), imagenes, destinos, pie_imagenes)
    return Memoria(titulo=titulo, subtitulo=SUBTITULO, producto=PRODUCTO, bloques=bloques,
                   datos=datos, resultados=resultados, proyecto=proyecto or DatosProyecto(), alcance=ALCANCE,
                   palabras_clave=("CIRSOC 102-25", "viento"))
