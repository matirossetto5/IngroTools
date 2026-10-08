"""Resultado tabular genérico (sin Qt) que comparten los runners con varias secciones de resultados
(silos y tanques, otras estructuras): una ``Seccion`` con título, cita normativa, columnas y filas."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Fila:
    etiqueta: str
    valores: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Seccion:
    titulo: str
    cita: str
    columnas: tuple[tuple[str, str, str], ...]       # (clave, título, formato)
    filas: tuple[Fila, ...]
    notas: tuple[str, ...] = ()


def formatear(valor, formato: str) -> str:
    """Aplica el formato; los NaN (celda sin dato) se muestran como «—»."""
    if isinstance(valor, float) and math.isnan(valor):
        return "—"
    return formato.format(valor)


def texto_secciones(secciones, ancho_etiqueta: int = 30, ancho_col: int = 24) -> list[str]:
    """Líneas de texto de las secciones, para las memorias de cálculo."""
    L: list[str] = []
    for sec in secciones:
        L.append(f"  ▸ {sec.titulo}   [{sec.cita}]")
        L.append("      " + f"{'':<{ancho_etiqueta}}" + "".join(
            f"{t:>{ancho_col}}" for _, t, _ in sec.columnas))
        for f in sec.filas:
            celdas = [formatear(f.valores[k], fmt) for k, _, fmt in sec.columnas]
            L.append("      " + f"{f.etiqueta:<{ancho_etiqueta}}" + "".join(
                f"{c:>{ancho_col}}" for c in celdas))
        L += [f"      ({n})" for n in sec.notas]
        L.append("")
    return L
