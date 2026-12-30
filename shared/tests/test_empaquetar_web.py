"""El .zip de Python de cada web tiene todo lo que importa (shared/web/empaquetar.py). Si falta algo, el escritorio y sus
pruebas andan igual, pero la página publicada no arranca."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
WEBS = ["Ingrohydra", "Ingrowind", "Ingroma-Fundar-main", "IngroCZ", "Ingroma Solar"]
SCRIPTS = [*(f"{w}/web/scripts" for w in WEBS), "Ingroma-Losetas-Pretensadas-main/scripts"]


@pytest.fixture
def empaquetar():
    spec = importlib.util.spec_from_file_location("empaquetar", RAIZ / "shared" / "web" / "empaquetar.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("carpeta", SCRIPTS)
def test_el_paquete_de_cada_web_esta_completo(carpeta):
    r = subprocess.run([sys.executable, str(RAIZ / carpeta / "empaquetar_python.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr


def test_avisa_que_archivo_falta_y_no_escribe_el_paquete(empaquetar, tmp_path, capsys):
    (tmp_path / "paq").mkdir()
    for nombre, texto in {"api.py": "import json\nfrom paq import a\nfrom paq.a import f\n", "paq/__init__.py": "",
                          "paq/a.py": "def f():\n    from .b import g\n    return g\n", "paq/b.py": "g = 1\n"}.items():
        (tmp_path / nombre).write_text(texto, encoding="utf-8")
    archivos = [(tmp_path / n, Path(n)) for n in ("api.py", "paq/__init__.py", "paq/a.py")]
    salida = tmp_path / "salida" / "x.zip"
    assert empaquetar.empaquetar(salida, archivos) == 1
    assert not salida.exists() and "paq/a.py importa paq.b" in capsys.readouterr().out
    assert empaquetar.empaquetar(salida, archivos, a_proposito=["paq.b"]) == 0
    assert empaquetar.empaquetar(salida, [*archivos, (tmp_path / "paq/b.py", Path("paq/b.py"))]) == 0
    assert salida.exists()
