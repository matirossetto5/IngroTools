"""`pyproject.toml` declara Python >= 3.9. CI corre en 3.12, así que estos tests miran el
código fuente para que una sintaxis o una anotación de 3.10+ no rompa la importación en 3.9."""

import ast
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS = sorted(p for d in ("ingrohydra", "ui") for p in (RAIZ / d).rglob("*.py")) + [RAIZ / "main.py"]


@pytest.mark.parametrize("ruta", ARCHIVOS, ids=lambda p: str(p.relative_to(RAIZ)))
def test_sintaxis_valida_en_python_39(ruta):
    ast.parse(ruta.read_text(encoding="utf-8"), feature_version=(3, 9))


def _anotaciones(arbol):
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if nodo.returns is not None:
                yield nodo.returns
            args = nodo.args
            for a in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
                if a is not None and a.annotation is not None:
                    yield a.annotation
        elif isinstance(nodo, ast.AnnAssign):
            yield nodo.annotation


@pytest.mark.parametrize("ruta", ARCHIVOS, ids=lambda p: str(p.relative_to(RAIZ)))
def test_anotaciones_con_barra_exigen_future_annotations(ruta):
    """`float | None` se evalúa al definir la función y en 3.9 es un TypeError, salvo que el
    módulo tenga `from __future__ import annotations`."""
    fuente = ruta.read_text(encoding="utf-8")
    if "from __future__ import annotations" in fuente:
        return
    arbol = ast.parse(fuente)
    for anot in _anotaciones(arbol):
        for nodo in ast.walk(anot):
            assert not (isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.BitOr)), (
                f"{ruta.name}:{nodo.lineno}: anotación con «|» sin `from __future__ import annotations`")


def test_rugosidad_importa_y_tiene_el_pvc_corregido():
    from ingrohydra.datos import rugosidad
    assert rugosidad.rugosidad("PVC") == pytest.approx(0.0015)
    assert rugosidad.rugosidad("Concreto") == (0.3, 3.0)
