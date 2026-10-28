"""Seguridad del lanzador de escritorio: servidor local y manejo de la clave de Gemini (Fase 7, puntos 3 y 4)."""

from __future__ import annotations

import http.client
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import run_local  # noqa: E402  (importa sin Qt: PySide6 se importa dentro de main())


@pytest.fixture(scope="module")
def servidor():
    s = run_local._servir()
    yield s
    s.shutdown()
    s.server_close()


def _get(servidor, ruta: str) -> tuple[int, bytes]:
    """GET con la ruta TAL CUAL (http.client no la normaliza, a diferencia de urllib/navegadores)."""
    c = http.client.HTTPConnection("127.0.0.1", servidor.server_address[1], timeout=5)
    try:
        c.request("GET", ruta)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


# ------------------------------------------------------------------ punto 4: servidor local
def test_escucha_solo_en_loopback_y_puerto_efimero(servidor):
    host, puerto = servidor.server_address[:2]
    assert host == "127.0.0.1"                    # no 0.0.0.0 ni '': inaccesible desde otras máquinas
    assert puerto > 0


def test_sirve_la_pagina_y_el_bundle(servidor):
    estado, cuerpo = _get(servidor, "/index.html")
    assert estado == 200 and b'<div id="root">' in cuerpo
    bundle = next((RAIZ / "www" / "assets").glob("*.js")).name
    assert _get(servidor, f"/assets/{bundle}")[0] == 200


@pytest.mark.parametrize("ruta", [
    "/../run_local.py", "/..%2Frun_local.py", "/%2e%2e/run_local.py", "/assets/../../run_local.py",
    "/assets/..%2f..%2frun_local.py", "/../.env.local", "/.env.local", "/..%5Crun_local.py",
    "/%2e%2e%2f%2e%2e%2fetc/passwd", "//etc/passwd", "/package.json", "/utils/calculations.ts",
])
def test_no_sirve_nada_fuera_de_www(servidor, ruta):
    estado, cuerpo = _get(servidor, ruta)
    assert estado == 404, ruta
    assert b"GEMINI" not in cuerpo and b"def main" not in cuerpo and b"root:" not in cuerpo


def test_no_lista_carpetas(servidor):
    for ruta in ("/", "/assets/", "/assets"):
        estado, cuerpo = _get(servidor, ruta)
        if ruta == "/":
            assert estado == 200 and b'<div id="root">' in cuerpo      # la raíz entrega index.html
        else:
            assert estado in (301, 404), ruta                           # nunca un «Index of /assets/»
            assert b"Directory listing" not in cuerpo


def test_solo_acepta_lectura(servidor):
    c = http.client.HTTPConnection("127.0.0.1", servidor.server_address[1], timeout=5)
    for metodo in ("POST", "PUT", "DELETE"):
        c.request(metodo, "/index.html", body=b"x")
        r = c.getresponse()
        r.read()
        assert r.status in (501, 405), metodo
        c.close()
        c = http.client.HTTPConnection("127.0.0.1", servidor.server_address[1], timeout=5)
    c.close()


def test_el_servidor_muere_con_shutdown():
    s = run_local._servir()
    puerto = s.server_address[1]
    s.shutdown()
    s.server_close()
    with pytest.raises(OSError):
        http.client.HTTPConnection("127.0.0.1", puerto, timeout=1).request("GET", "/")


def test_la_pagina_no_pide_recursos_externos_al_cargar():
    html = (RAIZ / "www" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'(?:src|href)=["\']https?:', html)


# ------------------------------------------------------------------ punto 3: clave de Gemini
def test_el_bundle_no_contiene_ninguna_clave():
    for js in (RAIZ / "www").rglob("*"):
        if js.suffix in {".js", ".html", ".css"}:
            texto = js.read_text(encoding="utf-8", errors="ignore")
            assert not re.search(r"AIza[0-9A-Za-z_\-]{30,}", texto), js.name


def test_la_clave_del_env_local_real_no_esta_en_el_bundle():
    env = run_local._leer_env_local()
    clave = env.get("GEMINI_API_KEY")
    if not clave:
        pytest.skip("no hay .env.local con clave en esta máquina")
    for js in (RAIZ / "www").rglob("*.js"):
        assert clave not in js.read_text(encoding="utf-8", errors="ignore")


def test_env_local_se_ignora_en_git():
    if shutil.which("git") is None:
        pytest.skip("sin git")
    r = subprocess.run(["git", "check-ignore", "-q", ".env.local"], cwd=RAIZ)
    assert r.returncode == 0


def test_solo_se_entrega_a_la_pagina_la_clave_de_gemini(tmp_path, monkeypatch):
    (tmp_path / ".env.local").write_text(
        "# comentario\nGEMINI_API_KEY = \"abc=123\"\nOTRA_CLAVE=secreta\nDB_PASSWORD='x'\n\nvacia\n", encoding="utf-8")
    monkeypatch.setattr(run_local, "HERE", tmp_path)
    assert run_local._leer_env_local() == {"GEMINI_API_KEY": "abc=123"}


def test_el_modelo_de_ia_tambien_se_puede_elegir_desde_env_local(tmp_path, monkeypatch):
    (tmp_path / ".env.local").write_text("GEMINI_API_KEY=k\nGEMINI_MODEL=gemini-otro\nSECRETO=x\n", encoding="utf-8")
    monkeypatch.setattr(run_local, "HERE", tmp_path)
    assert run_local._leer_env_local() == {"GEMINI_API_KEY": "k", "GEMINI_MODEL": "gemini-otro"}


def test_sin_env_local_no_hay_variables(tmp_path, monkeypatch):
    monkeypatch.setattr(run_local, "HERE", tmp_path)
    assert run_local._leer_env_local() == {}


def test_el_servicio_de_ia_lee_la_clave_solo_del_entorno_inyectado():
    codigo = "\n".join((RAIZ / "services" / n).read_text(encoding="utf-8")
                       for n in ("geminiService.ts", "aiConfig.ts"))
    assert "__INGRO_ENV__" in codigo
    assert "process.env" not in codigo and "import.meta.env" not in codigo     # nunca se hornea en el bundle
    cfg = (RAIZ / "vite.config.ts").read_text(encoding="utf-8")
    assert not re.search(r"\bdefine\s*:", cfg) and "loadEnv" not in cfg      # sin `define:` que hornee variables
