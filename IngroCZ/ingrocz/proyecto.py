"""
Proyecto: las correas de una obra (cubierta, lateral, frente/posterior y entrepiso) y su
archivo `.json`:

    {
        "nombre_proyecto": "...",
        "correas": [
            {"id": 1, "tipo_correa": "cubierta", "nombre": "...", "cantidad": 1, "caso": {...}},
            ...
        ],
    }

`caso` son los datos de cálculo de esa correa (ver `entrada.py`).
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

# Orientación y límite de flecha que corresponden a cada tipo de correa. Se cargan en una
# correa nueva o al cambiarle el tipo, y la interfaz avisa si después quedan distintos.
CORREA_LATERAL_POR_TIPO: dict[str, bool] = {
    "cubierta": False,
    "lateral": True,
    "frente_posterior": True,
    "entrepiso": False,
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
    """Lee un `.json` de proyecto. Un archivo con un solo caso suelto (el formato
    anterior a los proyectos) se abre como proyecto de una correa de cubierta."""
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
    """Escribe en un archivo temporal de la misma carpeta y reemplaza `ruta` de una vez:
    si algo falla a mitad de camino, el archivo original queda intacto."""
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
