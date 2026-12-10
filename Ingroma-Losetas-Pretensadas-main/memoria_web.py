"""Memoria de Entrepisos por el motor común de memorias de la plataforma (`shared/ingro_brand/memoria`).

La interfaz web (`utils/memoria.ts`) entrega la memoria del sistema activo como JSON neutro; acá se la convierte a
`Memoria` y el motor común saca PDF, Word y texto con el mismo membrete, carátula, índice y pie que el resto de las
herramientas. Sin Qt: se puede usar y probar sin interfaz.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parent.parent / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

APP = "INGROMA Entrepisos"
_TIPOS = {"titulo", "seccion", "sub", "texto", "dato", "nota", "ok", "nok", "sep", "tabla"}
ALCANCE = (("Responsabilidad", ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad "
                                "profesional del diseño quedan a cargo del profesional actuante.",)),)


def _pares(valor) -> list[tuple[str, str]]:
    return [(str(k), str(v)) for k, v in (valor or [])]


def _bloque(d: dict) -> Bloque:
    tipo = d.get("tipo")
    if tipo not in _TIPOS:
        raise ValueError(f"Tipo de bloque desconocido en la memoria: {tipo!r}")
    if tipo == "tabla":
        filas = tuple(tuple(str(c) for c in fila) for fila in d.get("filas") or ())
        if not filas:
            return Bloque("sep")
        estilos = tuple(d.get("estilos") or ()) or ("",) * len(filas)
        return Bloque("tabla", str(d.get("texto") or ""), filas=filas, estilos=estilos)
    return Bloque(tipo, str(d.get("texto") or ""))


def memoria_desde_json(texto: str) -> Memoria:
    """`Memoria` a partir del JSON de `MemoriaNeutra` (ver `utils/memoria.ts`)."""
    datos = json.loads(texto)
    if not isinstance(datos, dict) or datos.get("app") != APP:
        raise ValueError("La página no entregó una memoria de INGROMA Entrepisos.")
    p = datos.get("proyecto") or {}
    calculista = " — Mat. ".join(x for x in (p.get("profesional", "").strip(), p.get("matricula", "").strip()) if x)
    return Memoria(
        titulo=datos.get("titulo", "Memoria de cálculo"),
        subtitulo=datos.get("subtitulo", ""),
        producto=datos.get("producto", APP),
        bloques=[_bloque(b) for b in datos.get("bloques", [])],
        datos=_pares(datos.get("datos")),
        resultados=_pares(datos.get("resultados")),
        proyecto=DatosProyecto(obra=p.get("obra", ""), comitente=p.get("comitente", ""),
                               ubicacion=p.get("ubicacion", ""), calculista=calculista),
        alcance=ALCANCE,
    )


def nombre_base(texto: str, defecto: str = "memoria_entrepiso") -> str:
    try:
        return str(json.loads(texto).get("nombreBase") or defecto)
    except (ValueError, AttributeError):
        return defecto
