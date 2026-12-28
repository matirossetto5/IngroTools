"""Lanza un módulo como proceso aparte, en su propia carpeta.

Cada herramienta mantiene su propio intérprete/entorno virtual y sus
propias dependencias; el shell no las importa in-process para no arriesgar
colisiones de nombres de paquete (varias usan `engine`, `ui`, `core`) ni
que una dependencia rota de un módulo tumbe a los demás.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ingro_brand.cierre import VAR_ABRIR, entorno_tablero
from ingro_brand.obras import VAR_HERRAMIENTA, VAR_OBRA, Obra, entorno_para
from ingro_shell.modules import PYTHON_PLACEHOLDER, ROOT_DIR, ModuleInfo


def _module_python(module_name: str, cwd: Path) -> str:
    """Intérprete propio del módulo si tiene un venv (`.venv`), para no
    forzarle las dependencias del shell (cada módulo instala las suyas).
    Sin venv propio, cae al `python`/`pythonw` del PATH — el mismo que usa el
    usuario hoy para correr la herramienta a mano — y, si el PATH no tiene ninguno
    (Linux solo con `python3`, Windows sin `python` en el PATH), al intérprete que
    está corriendo el shell.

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
    nombre = "pythonw" if sys.platform == "win32" else "python"
    if shutil.which(nombre):
        return nombre
    return _python_del_shell()


def _python_del_shell() -> str:
    """`sys.executable`; en Windows, su `pythonw.exe` hermano si existe (sin consola)."""
    actual = Path(sys.executable)
    if sys.platform == "win32":
        sin_consola = actual.with_name("pythonw.exe")
        if sin_consola.exists():
            return str(sin_consola)
    return str(actual)


class DependenciasFaltantes(OSError):
    """El intérprete del módulo no tiene instaladas dependencias imprescindibles."""


_BITS_POR_CHEQUEO = 7  # el resultado viaja en el código de salida: 128 | máscara de 7 bits


def faltantes(module: ModuleInfo, python_exe: str) -> list[tuple[str, str]]:
    """Dependencias de `module.requires` que NO encuentra `python_exe`.

    Corre un chequeo corto con ese mismo intérprete (sin importar los
    paquetes, solo `find_spec`). El resultado viaja en el código de salida
    (128 | máscara de faltantes), así funciona también con `pythonw`, que no
    tiene stdout; con más de 7 dependencias se hacen varios chequeos de a 7.
    Un nombre de import con alternativas ("pymupdf|fitz") se considera
    presente si está cualquiera de ellas. Si el chequeo no se puede hacer
    (intérprete roto, timeout), devuelve [] y deja que el lanzamiento real
    informe el problema."""
    faltan: list[tuple[str, str]] = []
    for i in range(0, len(module.requires), _BITS_POR_CHEQUEO):
        bloque = module.requires[i:i + _BITS_POR_CHEQUEO]
        nombres = [imp for imp, _ in bloque]
        codigo = (
            "import importlib.util as u, sys;"
            f"n={nombres!r};"
            "f=lambda m: any(u.find_spec(a) is not None for a in m.split('|'));"
            "sys.exit(128 | sum(1 << i for i, m in enumerate(n) if not f(m)))"
        )
        try:
            resultado = subprocess.run(
                [python_exe, "-c", codigo], cwd=str(module.cwd), capture_output=True, timeout=30
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        rc = resultado.returncode
        if rc < 128 or rc > 255:
            return []
        mascara = rc & 127
        faltan += [req for j, req in enumerate(bloque) if mascara & (1 << j)]
    return faltan


def _mensaje_faltantes(module: ModuleInfo, python_exe: str, faltan: list[tuple[str, str]]) -> str:
    pip = [paquete for _, paquete in faltan if paquete != "tkinter"]
    lineas = [f"Faltan dependencias de '{module.name}': {', '.join(p for _, p in faltan)}."]
    if pip:
        lineas.append(f"Instalalas con:\n    \"{python_exe}\" -m pip install {' '.join(pip)}")
    if any(paquete == "tkinter" for _, paquete in faltan):
        lineas.append("tkinter viene con Python (en Linux: instalá el paquete python3-tk).")
    return "\n\n".join(lineas)


def launch(module: ModuleInfo, obra: Obra | None = None, archivo: Path | None = None) -> subprocess.Popen:
    """Abre el módulo. Con `obra`, la herramienta arranca dentro de esa obra (ver `ingro_brand.obras`):
    datos de identificación precargados y Guardar/Exportar en la carpeta de la obra. Con `archivo`, arranca con
    ese archivo de datos abierto."""
    if not module.cwd.exists():
        raise FileNotFoundError(f"No se encontró la carpeta del módulo: {module.cwd}")
    command = list(module.command)
    if command and command[0] == PYTHON_PLACEHOLDER:
        command[0] = _module_python(module.name, module.cwd)
    faltan = faltantes(module, command[0])
    if faltan:
        raise DependenciasFaltantes(_mensaje_faltantes(module, command[0], faltan))
    # La salida de error del módulo va a un log: con `pythonw` no hay consola
    # y, si el módulo falla al arrancar (dependencia faltante, import roto),
    # de otro modo no se vería nada.
    log_path = log_path_for(module)
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        _guardar_log_anterior(log_path)
        log_file = open(log_path, "wb")
    except OSError:
        log_file = None
    try:
        process = subprocess.Popen(
            command,
            cwd=str(module.cwd),
            env=_entorno(module, obra, archivo),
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


def _entorno(module: ModuleInfo, obra: Obra | None, archivo: Path | None = None) -> dict[str, str]:
    """Entorno del proceso hijo: el del tablero, más cómo volver a él y la obra y el archivo si se abre con ellos (si
    no, se quitan las variables, por si el tablero mismo se lanzó con ellas)."""
    entorno = {k: v for k, v in os.environ.items() if k not in (VAR_OBRA, VAR_HERRAMIENTA, VAR_ABRIR)}
    entorno.update(entorno_tablero([_python_del_shell(), str(ROOT_DIR / "shell" / "main.py")]))
    if obra is not None:
        entorno.update(entorno_para(obra, module.name))
    if archivo is not None:
        entorno[VAR_ABRIR] = str(archivo)
    return entorno


def _guardar_log_anterior(log_path: Path) -> None:
    """Conserva el log de la corrida anterior como `<id>.prev.log` (al relanzar un módulo que
    falló, el nuevo arranque no pisa el error original)."""
    if log_path.exists():
        try:
            os.replace(log_path, log_path.with_suffix(".prev.log"))
        except OSError:
            pass


def log_path_for(module: ModuleInfo) -> Path:
    return Path(tempfile.gettempdir()) / "ingroma_logs" / f"{module.id}.log"


def read_log_tail(path: Path, max_chars: int = 2000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-max_chars:].strip()
    except OSError:
        return ""
