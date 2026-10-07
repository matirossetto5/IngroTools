"""Lanza un módulo como proceso aparte, en su propia carpeta.

Cada herramienta mantiene su propio intérprete/entorno virtual y sus
propias dependencias; el shell no las importa in-process para no arriesgar
colisiones de nombres de paquete (varias usan `engine`, `ui`, `core`) ni
que una dependencia rota de un módulo tumbe a los demás.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from ingro_shell.modules import PYTHON_PLACEHOLDER, ModuleInfo


def _module_python(module_name: str, cwd: Path) -> str:
    """Intérprete propio del módulo si tiene un venv (`.venv`), para no
    forzarle las dependencias del shell (cada módulo instala las suyas).
    Sin venv propio, cae al `python`/`pythonw` del PATH — el mismo que usa el
    usuario hoy para correr la herramienta a mano.

    En Windows se prefiere `pythonw.exe`: es el mismo intérprete pero sin
    subsistema de consola, así no aparece una terminal negra detrás de la
    ventana Qt de cada módulo."""
    venv_dir = cwd / ".venv"
    if sys.platform == "win32":
        exe_name = "pythonw.exe"
        scripts_dir = venv_dir / "Scripts"
    else:
        exe_name = "python"
        scripts_dir = venv_dir / "bin"
    venv_python = scripts_dir / exe_name
    if venv_dir.exists():
        if not venv_python.exists():
            raise FileNotFoundError(
                f"El módulo '{module_name}' tiene un entorno virtual (.venv) pero falta el "
                f"intérprete esperado en: {venv_python}"
            )
        return str(venv_python)
    return "pythonw" if sys.platform == "win32" else "python"


def launch(module: ModuleInfo) -> subprocess.Popen:
    if not module.cwd.exists():
        raise FileNotFoundError(f"No se encontró la carpeta del módulo: {module.cwd}")
    command = list(module.command)
    if command and command[0] == PYTHON_PLACEHOLDER:
        command[0] = _module_python(module.name, module.cwd)
    # La salida de error del módulo va a un log: con `pythonw` no hay consola
    # y, si el módulo falla al arrancar (dependencia faltante, import roto),
    # de otro modo no se vería nada.
    log_path = log_path_for(module)
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_file = open(log_path, "wb")
    except OSError:
        log_file = None
    try:
        process = subprocess.Popen(
            command,
            cwd=str(module.cwd),
            stdout=log_file if log_file else None,
            stderr=subprocess.STDOUT if log_file else None,
        )
    except OSError as exc:
        raise OSError(
            f"No se pudo iniciar '{module.name}' con el intérprete '{command[0]}' "
            f"(comando completo: {command}): {exc}"
        ) from exc
    finally:
        if log_file:
            log_file.close()  # el hijo conserva su propia copia del descriptor
    process.log_path = log_path  # type: ignore[attr-defined]
    return process


def log_path_for(module: ModuleInfo) -> Path:
    return Path(tempfile.gettempdir()) / "ingroma_logs" / f"{module.id}.log"


def read_log_tail(path: Path, max_chars: int = 2000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-max_chars:].strip()
    except OSError:
        return ""
