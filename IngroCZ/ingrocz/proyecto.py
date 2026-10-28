"""
Modelo de Proyecto — un proyecto agrupa varios cálculos de correa tipados
(cubierta, lateral, frente/posterior, entrepiso). Reemplaza el viejo
"caso" suelto (un solo cálculo) como unidad de guardado de `app.py`.

Formato de archivo `.json`:
    {
        "nombre_proyecto": "...",
        "correas": [
            {"id": 1, "tipo_correa": "cubierta", "nombre": "...", "cantidad": 1, "caso": {...}},
            ...
        ],
    }

Cada `caso` es exactamente el mismo dict que ya arma
`app._caso_por_defecto()` / `app._volcar_widgets_en_caso()` — no se
rediseña el esquema del caso individual, solo se lo envuelve.

Migración: un archivo viejo (un solo caso, sin "correas"/"nombre_proyecto")
se envuelve automáticamente como proyecto de una sola correa tipo
"cubierta", para no romper archivos ya generados (p.ej. por `demo.py`).
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TIPOS_CORREA = ["cubierta", "lateral", "frente_posterior", "entrepiso"]
NOMBRES_TIPO_CORREA = {
    "cubierta": "Cubierta",
    "lateral": "Lateral",
    "frente_posterior": "Frente/posterior",
    "entrepiso": "Entrepiso",
}

# Valores esperados de `geometria.correa_lateral` (dominio.GeometriaPortico)
# y `configuracion.tipo_elemento_flecha` (verif_flecha.py) según el tipo de
# correa del proyecto — usados para (a) precargar una correa NUEVA con
# valores coherentes y (b) avisar en la UI si una correa ya cargada quedó
# con esos campos en desacuerdo con su tipo. Solo "cubierta" proyecta las
# cargas gravitatorias con la pendiente del techo (ver
# `GeometriaPortico.correa_lateral`); lateral, frente/posterior y entrepiso
# son todos paramentos sin esa proyección. El límite de flecha usa L/150
# para cubierta y lateral, L/300 (más exigente) para entrepiso — ver
# `verif_flecha.py`.
CORREA_LATERAL_POR_TIPO: dict[str, bool] = {
    "cubierta": False,
    "lateral": True,
    "frente_posterior": True,
    "entrepiso": True,
}
TIPO_ELEMENTO_FLECHA_POR_TIPO: dict[str, str] = {
    "cubierta": "cubierta",
    "lateral": "lateral",
    "frente_posterior": "lateral",
    "entrepiso": "entrepiso",
}


@dataclass
class CorreaProyecto:
    id: int
    tipo_correa: str
    nombre: str
    caso: dict
    cantidad: int = 1   # líneas de correa iguales en la obra (para el cómputo de materiales)

    def a_dict(self) -> dict:
        return {"id": self.id, "tipo_correa": self.tipo_correa, "nombre": self.nombre,
                "cantidad": self.cantidad, "caso": self.caso}

    @staticmethod
    def desde_dict(d: dict) -> "CorreaProyecto":
        # `cantidad` con default 1: archivos guardados antes de este campo.
        return CorreaProyecto(id=int(d["id"]), tipo_correa=d["tipo_correa"], nombre=d["nombre"],
                              caso=d["caso"], cantidad=int(d.get("cantidad", 1)))


@dataclass
class Proyecto:
    nombre_proyecto: str
    correas: list[CorreaProyecto] = field(default_factory=list)

    def a_dict(self) -> dict:
        return {
            "nombre_proyecto": self.nombre_proyecto,
            "correas": [c.a_dict() for c in self.correas],
        }

    @staticmethod
    def desde_dict(d: dict) -> "Proyecto":
        return Proyecto(
            nombre_proyecto=d["nombre_proyecto"],
            correas=[CorreaProyecto.desde_dict(c) for c in d["correas"]],
        )

    def siguiente_id(self) -> int:
        return (max((c.id for c in self.correas), default=0)) + 1


def _es_formato_proyecto(data: dict) -> bool:
    return isinstance(data, dict) and "correas" in data and "nombre_proyecto" in data


def proyecto_nuevo(nombre_proyecto: str = "Proyecto sin nombre") -> Proyecto:
    return Proyecto(nombre_proyecto=nombre_proyecto, correas=[])


def cargar_proyecto(ruta: str) -> Proyecto:
    """Lee un `.json` de proyecto. Si es un caso viejo de una sola correa
    (formato anterior a este Bloque), lo migra envolviéndolo como proyecto
    de una sola correa tipo "cubierta"."""
    with open(ruta, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if _es_formato_proyecto(data):
        return Proyecto.desde_dict(data)

    nombre = Path(ruta).stem or "Proyecto sin nombre"
    return Proyecto(
        nombre_proyecto=nombre,
        correas=[CorreaProyecto(id=1, tipo_correa="cubierta", nombre="Correa 1", caso=data)],
    )


def guardar_proyecto(proyecto: Proyecto, ruta: str) -> None:
    """Escritura ATÓMICA: se vuelca a un archivo temporal en el mismo
    directorio y se reemplaza `ruta` con `os.replace` (operación atómica
    en el mismo filesystem) — si el proceso se interrumpe a mitad de
    camino (falla de disco, cierre inesperado), el archivo original queda
    intacto en vez de truncado/corrupto."""
    directorio = os.path.dirname(os.path.abspath(ruta)) or "."
    fd, ruta_temp = tempfile.mkstemp(dir=directorio, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(proyecto.a_dict(), fh, ensure_ascii=False, indent=2)
        os.replace(ruta_temp, ruta)
    except BaseException:
        try:
            os.remove(ruta_temp)
        except OSError:
            pass            # no tapar el error original con uno de limpieza
        raise
