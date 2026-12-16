import json
from pathlib import Path

import pytest

from ingro_brand import obras


@pytest.fixture(autouse=True)
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv(obras.VAR_RAIZ, str(tmp_path))
    monkeypatch.delenv(obras.VAR_OBRA, raising=False)
    monkeypatch.delenv(obras.VAR_HERRAMIENTA, raising=False)
    return tmp_path


def test_crear_leer_y_listar(raiz):
    a = obras.crear({"Obra": "Nave: Pérez/2", "Comitente": " Pérez SA "})
    assert a.carpeta == raiz / "Nave_ Pérez_2"
    assert a.datos == {"Obra": "Nave: Pérez/2", "Comitente": "Pérez SA", "Ubicación": "", "Profesional": "",
                       "Revisión": "0"}
    assert obras.leer(a.carpeta) == a
    b = obras.crear({"Obra": "Nave: Pérez/2"})
    assert b.carpeta.name == "Nave_ Pérez_2 (2)"
    (raiz / "suelta").mkdir()  # carpeta sin obra.json: no es una obra
    assert {o.carpeta for o in obras.listar()} == {a.carpeta, b.carpeta}


def test_crear_exige_nombre():
    with pytest.raises(ValueError):
        obras.crear({"Obra": "  "})


def test_leer_tolera_archivos_rotos(raiz):
    (raiz / "rota").mkdir()
    (raiz / "rota" / obras.ARCHIVO_OBRA).write_text("{no es json")
    assert obras.leer(raiz / "rota") is None
    assert obras.leer(raiz / "no_existe") is None


def test_guardar_escribe_json_legible():
    obra = obras.crear({"Obra": "Casa"})
    obra.datos["Ubicación"] = "Córdoba"
    obra.guardar()
    contenido = json.loads((obra.carpeta / obras.ARCHIVO_OBRA).read_text(encoding="utf-8"))
    assert contenido["datos"]["Ubicación"] == "Córdoba" and contenido["creada"]


def test_archivos_por_herramienta():
    obra = obras.crear({"Obra": "Casa"})
    (obra.carpeta_de("Ingrohydra") / "a.ihy").write_text("1")
    (obra.carpeta_de("Ingrohydra") / ".oculto").write_text("1")
    obra.carpeta_de("Ingrowind")
    assert obra.archivos() == {"Ingrohydra": [obra.carpeta / "Ingrohydra" / "a.ihy"]}


def test_obra_activa_desde_el_entorno(monkeypatch):
    obra = obras.crear({"Obra": "Casa"})
    assert obras.obra_activa() is None and obras.carpeta_activa() is None
    for clave, valor in obras.entorno_para(obra, "Ingroma Fundar").items():
        monkeypatch.setenv(clave, valor)
    assert obras.obra_activa() == obra
    assert obras.carpeta_activa() == obra.carpeta / "Ingroma Fundar" and obras.carpeta_activa().is_dir()


def test_resolver_ruta_inicial(tmp_path):
    carpeta = tmp_path / "obra" / "Ingrowind"
    assert obras.resolver_ruta_inicial("", carpeta) == str(carpeta)
    assert obras.resolver_ruta_inicial(None, carpeta) == str(carpeta)
    assert obras.resolver_ruta_inicial("memoria.pdf", carpeta) == str(carpeta / "memoria.pdf")
    assert obras.resolver_ruta_inicial(str(tmp_path / "x.pdf"), carpeta) == str(tmp_path / "x.pdf")
    assert obras.resolver_ruta_inicial(str(Path("sub") / "x.pdf"), carpeta) == str(Path("sub") / "x.pdf")
