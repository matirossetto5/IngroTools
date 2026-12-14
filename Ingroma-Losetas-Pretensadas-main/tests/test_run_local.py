"""Seguridad del lanzador de escritorio: servidor local y bundle sin claves (Fase 7, puntos 3 y 4)."""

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


# ------------------------------------------------------------------ punto 3: sin claves en el bundle
def test_el_bundle_no_contiene_ninguna_clave():
    for js in (RAIZ / "www").rglob("*"):
        if js.suffix in {".js", ".html", ".css"}:
            texto = js.read_text(encoding="utf-8", errors="ignore")
            assert not re.search(r"AIza[0-9A-Za-z_\-]{30,}", texto), js.name


def test_la_configuracion_de_vite_no_hornea_variables():
    cfg = (RAIZ / "vite.config.ts").read_text(encoding="utf-8")
    assert not re.search(r"\bdefine\s*:", cfg) and "loadEnv" not in cfg      # sin `define:` que hornee variables
