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


def memoria_de_texto(titulo: str, texto: str, datos: Sequence[tuple[str, str]] = (),
                     resultados: Sequence[tuple[str, str]] = (), proyecto: DatosProyecto | None = None) -> Memoria:
    return Memoria(titulo=titulo, subtitulo=SUBTITULO, producto=PRODUCTO, bloques=bloques_desde_texto(texto, titulo),
                   datos=datos, resultados=resultados, proyecto=proyecto or DatosProyecto(), alcance=ALCANCE,
                   palabras_clave=("CIRSOC 102-25", "viento"))
