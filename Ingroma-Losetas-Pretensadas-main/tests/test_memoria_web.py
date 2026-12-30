"""La memoria que arma la página (utils/memoria.ts) pasa por el motor común y sale en PDF, Word y texto."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import memoria_web  # noqa: E402

JSON = json.dumps({
    "app": "INGROMA Entrepisos",
    "titulo": "Verificación de losa", "subtitulo": "CIRSOC 201", "producto": "INGROMA Entrepisos",
    "datos": [["Luz", "4,50 m"]], "resultados": [["Conclusión", "VERIFICA"]],
    "proyecto": {"obra": "Nave", "comitente": "ACME", "ubicacion": "Rosario", "profesional": "Ing. Pérez",
                 "matricula": "1234"},
    "bloques": [
        {"tipo": "seccion", "texto": "1. Datos"},
        {"tipo": "texto", "texto": "Párrafo"},
        {"tipo": "dato", "texto": "Mu = 10 kgm"},
        {"tipo": "tabla", "filas": [["A", "B"], ["1", "2"]], "estilos": ["", "destacado"]},
        {"tipo": "ok", "texto": "VERIFICA"},
    ],
})


def test_convierte_los_bloques_y_el_proyecto():
    m = memoria_web.memoria_desde_json(JSON)
    assert [b.tipo for b in m.bloques] == ["seccion", "texto", "dato", "tabla", "ok"]
    assert m.bloques[3].filas == (("A", "B"), ("1", "2"))
    assert m.proyecto.obra == "Nave" and m.proyecto.calculista == "Ing. Pérez — Mat. 1234"
    assert m.proyecto.revision == "0"  # sin revisión cargada


def test_rechaza_lo_que_no_es_una_memoria():
    with pytest.raises(ValueError):
        memoria_web.memoria_desde_json('{"app": "otra"}')
    with pytest.raises(ValueError):
        memoria_web.memoria_desde_json(JSON.replace('"seccion"', '"raro"'))


def test_sale_en_pdf_word_y_texto(tmp_path):
    from ingro_brand import memoria as motor
    from ingro_brand.memoria import docx_
    m = memoria_web.memoria_desde_json(JSON)
    motor.exportar_pdf(m, str(tmp_path / "m.pdf"))
    assert (tmp_path / "m.pdf").read_bytes().startswith(b"%PDF")
    if docx_.DISPONIBLE:
        motor.exportar_docx(m, str(tmp_path / "m.docx"))
        assert (tmp_path / "m.docx").stat().st_size > 0
    motor.exportar_texto(m, str(tmp_path / "m.txt"))
    assert "Mu = 10 kgm" in (tmp_path / "m.txt").read_text(encoding="utf-8")


def test_las_figuras_se_resuelven_o_se_omiten(tmp_path):
    import numpy as np
    from PIL import Image
    Image.new("RGB", (4, 3), "red").save(tmp_path / "d.webp")
    texto = json.dumps({"app": "INGROMA Entrepisos", "bloques": [
        {"tipo": "figura", "svg": "<svg/>", "texto": "esquema"},
        {"tipo": "figura", "archivo": "d.webp", "texto": "detalle"},
        {"tipo": "figura", "archivo": "../fuera.webp", "texto": "fuera de www"},
    ]})
    m = memoria_web.memoria_desde_json(texto, lambda svg: np.zeros((2, 2, 4), np.uint8), tmp_path)
    assert [b.texto for b in m.bloques] == ["esquema", "detalle"]
    assert m.bloques[1].imagen.shape == (3, 4, 4)
    assert memoria_web.memoria_desde_json(texto).bloques == []      # sin rasterizador ni carpeta: se omiten


def test_la_web_exporta_con_las_figuras_ya_dibujadas():
    import base64
    import io

    from PIL import Image
    png = io.BytesIO()
    Image.new("RGB", (60, 30), "white").save(png, "PNG")
    d = json.loads(JSON)
    d["bloques"].append({"tipo": "figura", "texto": "Corte", "png": base64.b64encode(png.getvalue()).decode()})
    assert memoria_web.memoria_desde_json(json.dumps(d)).bloques[-1].imagen.shape == (30, 60, 4)
    r = json.loads(memoria_web.exportar("pdf", json.dumps(d)))
    assert r["ok"] and base64.b64decode(r["base64"]).startswith(b"%PDF")
