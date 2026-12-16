"""Puente entre las memorias de Ingrohydra (lista de segmentos `(etiqueta, texto)`) y el motor común de
memorias de la plataforma (`shared/ingro_brand/memoria`): el mismo PDF, Word, HTML y texto que el resto de las
herramientas INGROMA.

Las barras ASCII (`bar`, `secbar`) y el título centrado con relleno son del formato de texto plano; el motor
común dibuja sus propios encabezados y filetes, así que acá se descartan y los pasos se numeran como en
Ingrowind («1. Geometría…»).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[3] / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

PRODUCTO = "Ingrohydra"
SUBTITULO = "Cálculo pluvial e hidráulico — Manning, Wyly-Eaton y Darcy-Weisbach"
ALCANCE = (
    ("Alcance", ("Memoria generada por Ingrohydra a partir de los datos ingresados por el usuario. Los cálculos "
                 "siguen las expresiones citadas en cada paso; la intensidad de lluvia de las localidades marcadas "
                 "como «estimado» debe verificarse contra la curva IDF local.",)),
    ("Responsabilidad", ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad "
                         "profesional del diseño quedan a cargo del ingeniero actuante.",)),
)
_PREFIJO_TITULO = re.compile(r"^\s*INGROHYDRA\s*-\s*MEMORIA DE CALCULO\s*-\s*", re.IGNORECASE)


def _bloques(segmentos: Sequence[tuple[str, str]], titulo: str | None = None) -> list[Bloque]:
    bloques: list[Bloque] = []
    n_paso = 0
    for tag, texto in segmentos:
        if tag in ("bar", "secbar"):
            continue
        if tag == "titulo":
            texto = _PREFIJO_TITULO.sub("", texto).strip() or (titulo or "")
            n_paso = 0
        elif tag == "seccion":
            n_paso += 1
            texto = f"{n_paso}. {texto.strip().capitalize()}"
        elif tag == "sub":
            texto = texto.strip()
        elif tag == "sep" and bloques and bloques[-1].tipo == "sep":
            continue
        bloques.append(Bloque(tag, texto))
    return bloques


Figuras = Sequence[tuple[str, object]]  # (leyenda, imagen RGBA) — los esquemas de la pestaña


def memoria_de(nombre: str, segmentos: Sequence[tuple[str, str]],
               identificacion: dict[str, str] | None = None, figuras: Figuras = ()) -> Memoria:
    """Memoria de una sola pestaña (Canales, Bajantes, Conductales o Presión)."""
    return memoria_completa([(nombre, segmentos)], identificacion, titulo=nombre, figuras={nombre: figuras})


def memoria_completa(memorias: Sequence[tuple[str, Sequence[tuple[str, str]]]],
                     identificacion: dict[str, str] | None = None, titulo: str | None = None,
                     figuras: Mapping[str, Figuras] | None = None) -> Memoria:
    """Varias pestañas en un solo documento (cada una abre hoja nueva y entra al índice). `figuras` da, por nombre
    de pestaña, los esquemas que van al principio de su parte, debajo del título (los mismos de la pantalla)."""
    ident = identificacion or {}
    proyecto = DatosProyecto(obra=ident.get("Obra", ""), comitente=ident.get("Comitente", ""),
                             ubicacion=ident.get("Ubicación", ""), calculista=ident.get("Profesional", ""),
                             revision=ident.get("Revisión") or "0")
    bloques: list[Bloque] = []
    for nombre, segmentos in memorias:
        parte = _bloques(segmentos, nombre)
        if not any(b.tipo == "titulo" for b in parte):
            parte.insert(0, Bloque("titulo", nombre))
        esquemas = [Bloque("figura", leyenda, imagen=imagen)
                    for leyenda, imagen in (figuras or {}).get(nombre, ()) if imagen is not None]
        if esquemas:
            i = next(k for k, b in enumerate(parte) if b.tipo == "titulo") + 1
            parte[i:i] = esquemas
        bloques += parte
    nombres = [n for n, _ in memorias]
    return Memoria(
        titulo=titulo or " · ".join(nombres) or "Memoria de cálculo", subtitulo=SUBTITULO, producto=PRODUCTO,
        bloques=bloques, proyecto=proyecto, alcance=ALCANCE,
        palabras_clave=("hidráulica", "pluvial", *nombres), datos=(), resultados=())
