"""Empaqueta el código de cálculo de una herramienta en el .zip que el navegador descomprime dentro de Pyodide. Lo usan
los `web/scripts/empaquetar_python.py`, que solo dicen qué archivos van.

Antes de escribirlo revisa que no falte nada: si un archivo del paquete importa otro del repositorio que quedó afuera, la
compilación falla. Sin esa revisión el escritorio y las pruebas andan igual y la página publicada no arranca."""

from __future__ import annotations

import ast
import zipfile
from collections.abc import Iterable
from pathlib import Path


def _importados(ruta: Path, nombre: Path) -> set[str]:
    """Módulos que puede necesitar el archivo (`nombre` es su lugar en el paquete), también los que importa recién al
    usarlos. De `from a.b import c` salen `a.b` y `a.b.c`: `c` puede ser un módulo."""
    paquete = nombre.parent.parts
    salida: set[str] = set()
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            salida.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            base = paquete[:len(paquete) - nodo.level + 1] if nodo.level else ()
            modulo = ".".join([*base, *([nodo.module] if nodo.module else [])])
            salida.add(modulo)
            salida.update(f"{modulo}.{a.name}" for a in nodo.names)
    return salida


def faltantes(archivos: Iterable[tuple[Path, Path]], a_proposito: Iterable[str] = ()) -> list[str]:
    """Imports que apuntan a un archivo del repositorio que no está en el paquete. `a_proposito`: módulos que quedan
    afuera adrede (los importa solo el escritorio)."""
    archivos = list(archivos)
    incluidos = {nombre for _, nombre in archivos}
    raices = {ruta.parents[len(nombre.parts) - 1] for ruta, nombre in archivos}
    falta = set()
    for ruta, nombre in archivos:
        for modulo in _importados(ruta, nombre) - set(a_proposito):
            base = Path(*modulo.split("."))
            for candidato in (base.with_suffix(".py"), base / "__init__.py"):
                if candidato not in incluidos and any((r / candidato).is_file() for r in raices):
                    falta.add(f"{nombre.as_posix()} importa {modulo}")
    return sorted(falta)


def empaquetar(salida: Path, archivos: Iterable[tuple[Path, Path]], a_proposito: Iterable[str] = ()) -> int:
    """Escribe el .zip con los `(ruta, nombre en el paquete)`. Devuelve el código de salida del programa."""
    archivos = list(archivos)
    if falta := faltantes(archivos, a_proposito):
        print(f"El paquete {salida.name} no puede funcionar: faltan archivos.\n  " + "\n  ".join(falta))
        return 1
    salida.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, nombre in archivos:
            z.write(ruta, nombre.as_posix())
    print(f"{salida.name}: {salida.stat().st_size / 1024:.0f} KB")
    return 0
