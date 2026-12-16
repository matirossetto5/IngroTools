"""Obras de IngroTools: una carpeta por obra, con los archivos de cada herramienta adentro.

    Documentos/IngroTools/
        Nave Pérez/
            obra.json            datos de la obra (los de la barra de identificación)
            Ingrohydra/          lo que guarda o exporta cada herramienta abierta desde la obra
            Ingrowind/
            ...

El tablero (shell) crea y lista las obras. Al abrir una herramienta desde una obra le pasa dos variables de entorno,
``INGRO_OBRA`` (carpeta de la obra) e ``INGRO_HERRAMIENTA`` (nombre de la herramienta); con ellas, al arrancar
(``ingro_brand.apply_theme``):

- los diálogos de «Guardar» / «Abrir» / «Exportar» proponen la carpeta de la herramienta dentro de la obra;
- la barra de identificación muestra los datos de la obra y, si se editan, los guarda en ``obra.json``.

Cada herramienta conserva su formato de archivo. Este módulo no usa Qt (lo usan también el núcleo de Fundar y los tests).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

VAR_OBRA = "INGRO_OBRA"
VAR_HERRAMIENTA = "INGRO_HERRAMIENTA"
VAR_RAIZ = "INGRO_OBRAS_DIR"           # para cambiar la carpeta raíz (tests, o si el usuario la mueve)
ARCHIVO_OBRA = "obra.json"
#: Campos de la obra, con las mismas etiquetas que la barra de identificación de las herramientas.
CAMPOS = ("Obra", "Comitente", "Ubicación", "Profesional", "Revisión")


def carpeta_raiz() -> Path:
    """Carpeta donde viven las obras: ``INGRO_OBRAS_DIR`` o ``~/Documents/IngroTools``."""
    return Path(os.environ.get(VAR_RAIZ) or Path.home() / "Documents" / "IngroTools")


@dataclass
class Obra:
    carpeta: Path
    datos: dict[str, str] = field(default_factory=dict)
    creada: str = ""

    @property
    def nombre(self) -> str:
        return self.datos.get("Obra") or self.carpeta.name

    def guardar(self) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        contenido = {"datos": {c: self.datos.get(c, "") for c in CAMPOS}, "creada": self.creada}
        temporal = self.carpeta / (ARCHIVO_OBRA + ".tmp")
        temporal.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")
        temporal.replace(self.carpeta / ARCHIVO_OBRA)

    def carpeta_de(self, herramienta: str) -> Path:
        """Subcarpeta de una herramienta (se crea al pedirla)."""
        destino = self.carpeta / nombre_carpeta(herramienta)
        destino.mkdir(parents=True, exist_ok=True)
        return destino

    def archivos(self) -> dict[str, list[Path]]:
        """Archivos de la obra por herramienta (subcarpeta), del más nuevo al más viejo."""
        salida: dict[str, list[Path]] = {}
        if not self.carpeta.is_dir():
            return salida
        for sub in sorted(p for p in self.carpeta.iterdir() if p.is_dir()):
            archivos = [p for p in sub.rglob("*") if p.is_file() and not p.name.startswith(".")]
            if archivos:
                salida[sub.name] = sorted(archivos, key=lambda p: p.stat().st_mtime, reverse=True)
        return salida


def nombre_carpeta(texto: str) -> str:
    """Nombre de carpeta válido en Windows a partir de un texto libre (sin caracteres prohibidos ni puntos finales)."""
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", texto).strip().rstrip(". ")
    return limpio or "Obra sin nombre"


def leer(carpeta: str | Path) -> Obra | None:
    """La obra de ``carpeta`` (None si no tiene ``obra.json`` legible)."""
    carpeta = Path(carpeta)
    try:
        contenido = json.loads((carpeta / ARCHIVO_OBRA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    datos = contenido.get("datos") if isinstance(contenido, dict) else None
    if not isinstance(datos, dict):
        return None
    return Obra(carpeta, {c: str(datos.get(c, "") or "") for c in CAMPOS}, str(contenido.get("creada", "")))


def listar(raiz: Path | None = None) -> list[Obra]:
    """Obras de la carpeta raíz, de la modificada más recientemente a la más vieja."""
    raiz = raiz or carpeta_raiz()
    if not raiz.is_dir():
        return []
    obras = [o for o in (leer(p) for p in raiz.iterdir() if p.is_dir()) if o is not None]
    return sorted(obras, key=lambda o: _ultima_modificacion(o.carpeta), reverse=True)


def _ultima_modificacion(carpeta: Path) -> float:
    try:
        return max(p.stat().st_mtime for p in [carpeta, *carpeta.rglob("*")])
    except (OSError, ValueError):
        return 0.0


def crear(datos: dict[str, str], raiz: Path | None = None) -> Obra:
    """Crea la carpeta de una obra nueva (con un sufijo « (2)», « (3)»… si el nombre ya existe)."""
    raiz = raiz or carpeta_raiz()
    nombre = (datos.get("Obra") or "").strip()
    if not nombre:
        raise ValueError("La obra necesita un nombre.")
    base = nombre_carpeta(nombre)
    carpeta, n = raiz / base, 2
    while carpeta.exists():
        carpeta, n = raiz / f"{base} ({n})", n + 1
    obra = Obra(carpeta, {c: (datos.get(c) or "").strip() for c in CAMPOS}, date.today().isoformat())
    if not obra.datos["Revisión"]:
        obra.datos["Revisión"] = "0"
    obra.guardar()
    return obra


def entorno_para(obra: Obra, herramienta: str) -> dict[str, str]:
    """Variables de entorno con que el tablero abre una herramienta dentro de la obra."""
    return {VAR_OBRA: str(obra.carpeta), VAR_HERRAMIENTA: herramienta}


# ------------------------------------------------------------------ lado de la herramienta
def obra_activa() -> Obra | None:
    """La obra desde la que se abrió esta herramienta (None si se abrió suelta)."""
    carpeta = os.environ.get(VAR_OBRA)
    return leer(carpeta) if carpeta else None


def carpeta_activa() -> Path | None:
    """Carpeta de esta herramienta dentro de la obra activa (None sin obra)."""
    obra = obra_activa()
    if obra is None:
        return None
    return obra.carpeta_de(os.environ.get(VAR_HERRAMIENTA) or "Archivos")


def resolver_ruta_inicial(propuesta: str | None, carpeta: Path) -> str:
    """Ruta que propone un diálogo de archivo: un nombre suelto (o nada) pasa a la carpeta de la obra; una ruta con
    carpeta propia se respeta (la herramienta ya eligió dónde)."""
    texto = propuesta or ""
    ruta = Path(texto)
    if texto and (ruta.is_absolute() or ruta.parent != Path(".")):
        return texto
    return str(carpeta / texto) if texto else str(carpeta)
