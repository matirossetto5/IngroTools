"""
Proyectos predefinidos — IngroCZ.

Un proyecto predefinido es un proyecto normal (`proyecto.Proyecto`, mismo
JSON) guardado una vez en la carpeta de predefinidos, con las correas de
referencia de cada ubicación (cubierta, lateral, ...) y sus cargas ya
cargadas — p.ej. "Nave industrial – Mar del Plata, cat. 2, exp. C, chapa".
Después se elige por nombre para:

  - arrancar un proyecto nuevo con esas correas ya cargadas, o
  - correr un estudio de correas (`estudio_correas.py`) con esas cargas.

Carpeta: `IngroCZ/predefinidos/` (junto al código, así se comparte con
el repositorio), o la que indique la variable de entorno
`INGROCZ_PREDEFINIDOS`. Ahí también vive la lista de perfiles de stock
del estudio (`perfiles_stock.txt`).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .proyecto import Proyecto, cargar_proyecto, guardar_proyecto, TIPOS_CORREA, NOMBRES_TIPO_CORREA

ARCHIVO_STOCK = "perfiles_stock.txt"


def carpeta_predefinidos(crear: bool = False) -> Path:
    """Carpeta de predefinidos. Solo se CREA si se va a escribir (`crear=True`):
    listar o leer no debe tocar el disco, así una instalación de solo lectura
    (p. ej. en `Program Files`) puede listar y cargar predefinidos."""
    ruta = os.environ.get("INGROCZ_PREDEFINIDOS")
    carpeta = Path(ruta) if ruta else Path(__file__).resolve().parent.parent / "predefinidos"
    if crear:
        carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _archivo(nombre: str) -> Path:
    seguro = re.sub(r'[<>:"/\\|?*]+', "_", nombre).strip(" .") or "predefinido"
    return carpeta_predefinidos(crear=True) / f"{seguro}.json"


def listar_predefinidos() -> list[str]:
    """Nombres de los proyectos predefinidos disponibles (orden alfabético)."""
    nombres = []
    for ruta in sorted(carpeta_predefinidos().glob("*.json")):
        try:
            nombres.append(cargar_proyecto(str(ruta)).nombre_proyecto)
        except Exception:  # noqa: BLE001 -- un archivo dañado no oculta los demás
            continue
    return sorted(nombres, key=str.lower)


def cargar_predefinido(nombre: str) -> Proyecto:
    for ruta in carpeta_predefinidos().glob("*.json"):
        try:
            proyecto = cargar_proyecto(str(ruta))
        except Exception:  # noqa: BLE001
            continue
        if proyecto.nombre_proyecto == nombre:
            return proyecto
    raise ValueError(f"No existe el proyecto predefinido {nombre!r}.")


def guardar_como_predefinido(proyecto: Proyecto, nombre: str) -> Path:
    """Guarda una copia de `proyecto` como predefinido `nombre` (pisa uno
    existente con el mismo nombre). Devuelve la ruta del archivo."""
    copia = Proyecto.desde_dict(proyecto.a_dict())
    copia.nombre_proyecto = nombre
    ruta = _archivo(nombre)
    guardar_proyecto(copia, str(ruta))
    return ruta


def existe_predefinido(nombre: str) -> bool:
    return nombre in listar_predefinidos()


def referencias_de_proyecto(proyecto: Proyecto) -> list[dict]:
    """Una correa de referencia por ubicación (la primera de cada tipo, en
    el orden de `TIPOS_CORREA`): [{"ubicacion", "tipo_correa", "nombre", "caso"}]."""
    refs = []
    for tipo in TIPOS_CORREA:
        correa = next((c for c in proyecto.correas if c.tipo_correa == tipo), None)
        if correa is not None:
            refs.append({"ubicacion": NOMBRES_TIPO_CORREA[tipo], "tipo_correa": tipo,
                         "nombre": correa.nombre, "caso": correa.caso})
    return refs


def leer_stock_texto() -> str | None:
    ruta = carpeta_predefinidos() / ARCHIVO_STOCK
    return ruta.read_text(encoding="utf-8") if ruta.exists() else None


def guardar_stock_texto(texto: str) -> None:
    (carpeta_predefinidos(crear=True) / ARCHIVO_STOCK).write_text(texto, encoding="utf-8")
