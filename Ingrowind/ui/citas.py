"""Detección de citas normativas en un texto: «Art. 5.3.2», «Figs. 5.9-1A/B», «Tabla 1.11-1»…

Módulo puro (sin Qt). Cada referencia se devuelve por separado, con su posición en el texto, para poder
subrayarla y abrir la página del reglamento al hacer clic. Las ecuaciones («Ec. 5.3-1») no se enlazan: no tienen
una página propia que se pueda ubicar de forma confiable."""

from __future__ import annotations

import re
from dataclasses import dataclass

_ID = r"(?:C\s?)?\d+(?:\.\d+)*(?:-\d+)?[A-Z]?"
_CLAVE = re.compile(r"\b(Arts?\.|Figs?\.|Tablas?)\s+(" + _ID + r")")
_SEPARADOR = re.compile(r"\s*(?:,|/|\sy\s|\sa\s)\s*")
_ID_COMPLETO = re.compile(_ID)
_TIPOS = {"art": "Art.", "fig": "Fig.", "tabla": "Tabla"}


@dataclass(frozen=True)
class Cita:
    tipo: str            # "art" | "fig" | "tabla"
    id: str              # normalizado: «5.3-2A», «4.5.1», «C5.3-1»
    inicio: int
    fin: int

    @property
    def clave(self) -> str:
        return f"{self.tipo}:{self.id}"

    @property
    def etiqueta(self) -> str:
        return f"{_TIPOS[self.tipo]} {self.id}"


def _tipo(palabra: str) -> str:
    return "art" if palabra.startswith("Art") else "fig" if palabra.startswith("Fig") else "tabla"


def _normalizar(id_: str) -> str:
    return re.sub(r"\s+", "", id_)


def _expandir(corto: str, previo: str) -> str | None:
    """«2» tras «5.5-1» -> «5.5-2»; «B» tras «5.9-1A» -> «5.9-1B»; otro caso: None."""
    if corto.isdigit() and re.search(r"-\d+[A-Z]?$", previo):
        return re.sub(r"-\d+[A-Z]?$", f"-{corto}", previo)
    if re.fullmatch(r"[A-Z]", corto) and re.search(r"-\d+[A-Z]$", previo):
        return previo[:-1] + corto
    return None


def encontrar_citas(texto: str) -> list[Cita]:
    citas: list[Cita] = []
    pos = 0
    while True:
        m = _CLAVE.search(texto, pos)
        if m is None:
            return citas
        tipo = _tipo(m.group(1))
        previo = _normalizar(m.group(2))
        citas.append(Cita(tipo, previo, m.start(2), m.end(2)))
        pos = m.end()
        while True:                                  # lista: «5.9-1A/B», «2.4-4/5/6», «5.3-1, 5.3-2», «4.5.2 y 5.10»
            s = _SEPARADOR.match(texto, pos)
            if s is None:
                break
            barra = "/" in s.group(0)
            completo = _ID_COMPLETO.match(texto, s.end())
            corto = re.match(r"[A-Z]\b|\d+\b(?![.\-\d])", texto[s.end():]) if barra else None
            if completo and (completo.group(0).count(".") or "-" in completo.group(0)):
                id_, fin = _normalizar(completo.group(0)), completo.end()
            elif corto:
                id_, fin = _expandir(corto.group(0), previo), s.end() + corto.end()
                if id_ is None:
                    break
            else:
                break
            citas.append(Cita(tipo, id_, s.end(), fin))
            previo, pos = id_, fin
    return citas


def cita_en(texto: str, posicion: int) -> Cita | None:
    """La cita que contiene `posicion` (índice dentro de `texto`), si hay una."""
    for c in encontrar_citas(texto):
        if c.inicio <= posicion < c.fin:
            return c
    return None
