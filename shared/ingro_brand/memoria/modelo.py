"""Modelo neutro de una memoria de cálculo: lo mismo para todas las herramientas.

Un `Bloque` es un par (tipo, texto) — el mismo vocabulario de etiquetas que ya usaba Ingrohydra — más
``figura`` (imagen RGBA lista para insertar). Cada herramienta convierte su propio cálculo a bloques y
el resto (pantalla, PDF, Word, txt) lo resuelve el motor común.

Tipos:
  titulo     encabezado de un cálculo (empieza hoja nueva y entra al índice)
  seccion    paso numerado («1. Datos de entrada»); entra al índice
  sub        subtítulo dentro de un paso
  texto      párrafo corrido (se acomoda al ancho)
  dato       líneas preformateadas (columnas alineadas con espacios)
  nota       aclaración / advertencia (preformateada)
  formula    ecuación simbólica        ┐ marcado matemático
  calculo    reemplazo de valores      │ (\\frac{}{}, ^{}, _{}, \\sqrt{})
  resultado  resultado destacado       ┘
  ok / nok   veredicto «verifica» / «no verifica»
  bar        filete separador
  sep        espacio en blanco
  figura     imagen (``imagen`` = arreglo RGBA; ``texto`` = título/leyenda)
  ecuacion   ecuación ya escrita en mathtext (``extra``); ``texto`` es su versión en texto plano
  tabla      ``filas`` (la primera es el encabezado); ``estilos`` por fila: "", "rubro" o "destacado";
             ``texto`` es el título opcional
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

MATEMATICOS = frozenset({"formula", "calculo", "resultado"})
PREFORMATEADOS = frozenset({"dato", "nota", "ok", "nok"})
TIPOS = frozenset({"titulo", "seccion", "sub", "texto", "bar", "sep", "figura", "ecuacion", "tabla"}
                  | MATEMATICOS | PREFORMATEADOS)


@dataclass
class DatosProyecto:
    """Datos de la carátula y del membrete (todos opcionales)."""

    obra: str = ""
    comitente: str = ""
    ubicacion: str = ""
    calculista: str = ""
    revision: str = "0"
    fecha: date = field(default_factory=date.today)

    def filas(self) -> list[tuple[str, str]]:
        filas = [("Obra", self.obra), ("Comitente", self.comitente), ("Ubicación", self.ubicacion),
                 ("Calculista", self.calculista), ("Revisión", self.revision),
                 ("Fecha", self.fecha.strftime("%d/%m/%Y"))]
        return [(k, v) for k, v in filas if v]

    def encabezado(self) -> list[tuple[str, str]]:
        """Las filas para la pantalla y el .txt (que no tienen carátula), o nada si no se cargó ningún dato de la obra."""
        return self.filas() if self.obra or self.comitente or self.ubicacion or self.calculista else []


@dataclass(frozen=True)
class Bloque:
    tipo: str
    texto: str = ""
    imagen: object = None
    extra: str = ""                                  # ecuacion: mathtext
    filas: tuple[tuple[str, ...], ...] = ()          # tabla
    estilos: tuple[str, ...] = ()                    # tabla: estilo de cada fila

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS:
            raise ValueError(f"Tipo de bloque desconocido: {self.tipo!r}")


_NUMERO = re.compile(r"[$US ]*[-−+]?[$ ]*\d[\d.,]*( ?[^\s\d]{1,6}[²³]?)?")   # con su unidad: «20 %», «6 mm²»


def parrafos(texto: str) -> list[str]:
    """Párrafos de un bloque «texto». Cada renglón que empieza con «• » es una viñeta y va aparte; los demás saltos de
    línea son del código que lo escribió y se leen como espacios."""
    return [" ".join(p.split()) for p in re.split(r"\n(?=\s*• )", texto)]


def es_numero(celda: str) -> bool:
    return bool(_NUMERO.fullmatch(celda.strip()))


def columnas_numericas(b: Bloque) -> list[bool]:
    """Qué columnas de una tabla van alineadas a la derecha: las que solo tienen números, con o sin unidad
    («—» y vacío no cuentan).
    La primera nunca, y en las de concepto y valor tampoco: el valor quedaría lejos de su concepto."""
    n = max((len(f) for f in b.filas), default=0)
    if n < 3:
        return [False] * n
    datos = [f for i, f in enumerate(b.filas) if i > 0 and (b.estilos[i:i + 1] or ("",))[0] != "rubro"]
    columnas = [[f[j].strip() for f in datos if j < len(f) and f[j].strip() not in ("", "—", "–", "-")]
                for j in range(n)]
    return [j > 0 and bool(c) and all(map(es_numero, c)) for j, c in enumerate(columnas)]


@dataclass
class Memoria:
    titulo: str
    subtitulo: str = ""
    producto: str = "INGROMA"
    bloques: list[Bloque] = field(default_factory=list)
    datos: Sequence[tuple[str, str]] = ()          # datos de entrada (carátula)
    resultados: Sequence[tuple[str, str]] = ()     # resultados principales (carátula)
    proyecto: DatosProyecto = field(default_factory=DatosProyecto)
    alcance: Sequence[tuple[str, Sequence[str]]] = ()   # «Alcance y limitaciones» (subtítulo, párrafos)
    palabras_clave: Sequence[str] = ()
    nota_caratula: str = ""
    clase: str = "Memoria de cálculo"              # qué documento es: carátula, encabezado y título del archivo
    aviso: str = ""                                # pie de la carátula, si no va el de responsabilidad

    def agregar(self, tipo: str, texto: str = "", imagen: object = None, **kw) -> None:
        self.bloques.append(Bloque(tipo, texto, imagen, **kw))
