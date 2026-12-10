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

# Placeholder que `launcher._module_python` reemplaza por el intérprete
# propio del módulo (venv o `python`/`pythonw` del PATH). Usar SIEMPRE este
# sentinel como primer token de `command` (nunca "python3" ni una ruta
# absoluta) — `launcher.launch` solo sustituye una coincidencia exacta con
# este valor, así que cualquier otra forma cae silenciosamente al `python`
# global sin pasar por el venv del módulo.
PYTHON_PLACEHOLDER = "python"


@dataclass(frozen=True)
class ModuleInfo:
    id: str
    name: str
    description: str
    cwd: Path
    command: list[str]
    ready: bool  # True = ya migrado al look de la plataforma (PySide6 + tema INGROMA)
    # Dependencias de terceros imprescindibles: pares (nombre de import, nombre
    # en pip). El shell las verifica con el intérprete del módulo ANTES de
    # lanzarlo, para avisar qué falta en vez de dejar que el módulo muera mudo.
    # El nombre de import admite alternativas separadas por «|» ("pymupdf|fitz").
    requires: tuple[tuple[str, str], ...] = ()


MODULES: list[ModuleInfo] = [
    ModuleInfo(
        id="ingroma_solar",
        name="Ingroma Solar",
        description="Diseño y cálculo de instalaciones fotovoltaicas.",
        cwd=ROOT_DIR / "Ingroma Solar",
        command=[PYTHON_PLACEHOLDER, "-m", "ui.app"],
        ready=True,
        requires=(("PySide6", "PySide6"), ("pvlib", "pvlib"), ("numpy", "numpy"),
                  ("pandas", "pandas"), ("scipy", "scipy"), ("pydantic", "pydantic"),
                  ("matplotlib", "matplotlib"), ("PIL", "pillow")),
    ),
    ModuleInfo(
        id="ingrohydra",
        name="Ingrohydra",
        description="Cálculo de instalaciones pluviales e hidráulicas.",
        cwd=ROOT_DIR / "Ingrohydra",
        command=[PYTHON_PLACEHOLDER, "-m", "ui.app"],
        ready=True,
        requires=(("PySide6", "PySide6"), ("matplotlib", "matplotlib"), ("PIL", "pillow"), ("numpy", "numpy")),
    ),
    ModuleInfo(
        id="ingrowind",
        name="Ingrowind",
        description="Acción del viento sobre construcciones (CIRSOC 102).",
        cwd=ROOT_DIR / "Ingrowind",
        command=[PYTHON_PLACEHOLDER, "run_ui_qt.py"],
        ready=True,
        requires=(("PySide6", "PySide6"), ("matplotlib", "matplotlib"), ("pymupdf|fitz", "PyMuPDF")),
    ),
    ModuleInfo(
        id="fundar",
        name="Ingroma Fundar",
        description="Diseño y cálculo de fundaciones.",
        cwd=ROOT_DIR / "Ingroma-Fundar-main",
        command=[PYTHON_PLACEHOLDER, "run_ui_qt.py"],
        ready=True,
        requires=(("PySide6", "PySide6"), ("numpy", "numpy"), ("matplotlib", "matplotlib"),
                  ("PIL", "pillow")),
    ),
    ModuleInfo(
        id="ingrocz",
        name="IngroCZ",
        description="Verificación de correas C y Z (CIRSOC 303).",
        cwd=ROOT_DIR / "IngroCZ",
        command=[PYTHON_PLACEHOLDER, "app.py"],
        ready=False,
        requires=(("tkinter", "tkinter"), ("numpy", "numpy"), ("matplotlib", "matplotlib"),
                  ("openpyxl", "openpyxl"), ("PIL", "pillow")),
    ),
    ModuleInfo(
        id="losetas_pretensadas",
        name="Entrepisos",
        description="Losas huecas pretensadas SHAP y steel deck Alcor 75.",
        cwd=ROOT_DIR / "Ingroma-Losetas-Pretensadas-main",
        command=[PYTHON_PLACEHOLDER, "run_local.py"],
        ready=False,
        requires=(("PySide6", "PySide6"),),
    ),
]
