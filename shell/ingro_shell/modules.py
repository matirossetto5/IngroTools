"""Registro de los módulos (herramientas) de la plataforma INGROMA.

Cada módulo vive en su propia carpeta, con su propio entorno y sus propias
dependencias, y se lanza como proceso aparte (ver `launcher.py`). Así una
herramienta se actualiza sin tocar ni reiniciar las demás — el shell solo
sabe cómo mostrarla y cómo arrancarla.

Para agregar un módulo nuevo alcanza con sumar una entrada acá: no hace
falta tocar el resto del shell.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Raíz del monorepo (…/IngroTools), dos niveles arriba de este archivo.
ROOT_DIR = Path(__file__).resolve().parent.parent.parent


@dataclass(frozen=True)
class ModuleInfo:
    id: str
    name: str
    description: str
    cwd: Path
    command: list[str]
    ready: bool  # True = ya migrado al look de la plataforma (PySide6 + tema INGROMA)


MODULES: list[ModuleInfo] = [
    ModuleInfo(
        id="ingroma_solar",
        name="Ingroma Solar",
        description="Diseño y cálculo de instalaciones fotovoltaicas.",
        cwd=ROOT_DIR / "Ingroma Solar",
        command=["python", "-m", "ui.app"],
        ready=True,
    ),
    ModuleInfo(
        id="ingrohydra",
        name="Ingrohydra",
        description="Cálculo de instalaciones pluviales e hidráulicas.",
        cwd=ROOT_DIR / "Ingrohydra",
        command=["python", "-m", "ui.app"],
        ready=True,
    ),
    ModuleInfo(
        id="ingrowind",
        name="Ingrowind",
        description="Acción del viento sobre construcciones (CIRSOC 102).",
        cwd=ROOT_DIR / "Ingrowind",
        command=["python", "gui_edificio.py"],
        ready=False,
    ),
    ModuleInfo(
        id="fundar",
        name="Ingroma Fundar",
        description="Diseño y cálculo de fundaciones.",
        cwd=ROOT_DIR / "Ingroma-Fundar-main",
        command=["python", "run_ui.py"],
        ready=False,
    ),
    ModuleInfo(
        id="ingrocz",
        name="IngroCZ",
        description="Verificación de correas C y Z (CIRSOC 303).",
        cwd=ROOT_DIR / "IngroCZ",
        command=["python", "app.py"],
        ready=False,
    ),
]
