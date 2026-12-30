"""Puente web (`web_api.py`): mismos resultados que el controlador de escritorio y formularios coherentes con él."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import web_api as w  # noqa: E402
from fundar import controlador as ctrl  # noqa: E402

CAT = json.loads(w.catalogos())
TIPOS = {t["id"]: t for t in CAT["tipologias"]}


def _claves_spec(tipo: dict) -> set[str]:
    return {c["k"] for s in tipo["secciones"] for c in s["campos"] if "k" in c}


def _calcular(tid: str, datos: dict, hipotesis: list | None = None) -> dict:
    t = TIPOS[tid]
    return json.loads(w.calcular(tid, json.dumps({"datos": datos, "hipotesis": hipotesis or t["hipotesis"]})))


def test_catalogo_tiene_las_dos_tipologias():
    assert set(TIPOS) == {"aislada", "combinada"}
    assert CAT["tipos_accion"][:3] == ["D", "L", "Lr"]


@pytest.mark.parametrize("tid", ["aislada", "combinada"])
def test_todo_campo_del_formulario_tiene_valor_inicial(tid):
    t = TIPOS[tid]
    faltan = _claves_spec(t) - set(t["defectos"])
    assert not faltan, faltan


@pytest.mark.parametrize("tid", ["aislada", "combinada"])
def test_condiciones_apuntan_a_campos_que_existen(tid):
    t = TIPOS[tid]
    for s in t["secciones"]:
        for si in [s.get("si", {})] + [c.get("si", {}) for c in s["campos"]]:
            assert set(si) <= set(t["defectos"]), si


def test_aislada_web_igual_al_controlador():
    d = TIPOS["aislada"]["defectos"]
    web = _calcular("aislada", d)
    campos = {k: (v in ("1", "true") if k in w.CASILLAS else v) for k, v in d.items()}
    campos["db"], campos["db_top"] = "0.016", ""
    rz, combos = ctrl.calcular_desde_hipotesis(campos, TIPOS["aislada"]["hipotesis"])
    assert web["ok"] and web["verifica"] == bool(rz.verifica)
    assert len(web["combos"]) == len(combos)
    assert {r["nombre"] for r in web["resumen"]} == {v.nombre for v in rz.verificaciones}
    assert "Informe" in web["informe_txt"] or len(web["informe_txt"]) > 500
    assert {g["rubro"] for g in web["computo"]} >= {"Hormigón", "Acero"}


def test_diametros_van_en_mm_y_se_pasan_a_m():
    c = w._campos({"db": "20", "db_top": "", "incluir_sup": "1", "tronco_gancho_2": "", "L": "2,6"})
    assert c["db"] == "0.02" and c["db_top"] == "" and c["incluir_sup"] is True and c["tronco_gancho_2"] is False
    assert c["L"] == "2,6"  # el controlador acepta coma decimal


def test_cambiar_el_diametro_cambia_la_armadura():
    d = dict(TIPOS["aislada"]["defectos"])
    a = _calcular("aislada", d)["armaduras"][0]
    d["db"] = "25"
    assert _calcular("aislada", d)["armaduras"][0] != a


def test_datos_incompletos_no_rompen():
    d = dict(TIPOS["aislada"]["defectos"], L="")
    r = _calcular("aislada", d)
    assert r["ok"] is False and r["error"]


def test_combinada_dos_columnas_calcula():
    r = _calcular("combinada", TIPOS["combinada"]["defectos"])
    assert r["ok"] and r["resumen"] and r["armaduras"] and "columna" in r["informe_txt"].lower()
    assert [g["rubro"] for g in r["computo"]] == ["Movimiento de suelos", "Hormigón", "Encofrado", "Acero"]


def test_la_respuesta_es_json_valido_aunque_no_haya_capacidad():
    """Un uso infinito (sin capacidad) se escribía como `Infinity`, que el navegador no puede leer."""
    def rechazar(valor):
        raise AssertionError(f"JSON inválido: {valor}")

    d = dict(TIPOS["aislada"]["defectos"])
    hip = [{"tipo": "D", "nombre": "Tracción", "Rx": "0", "Ry": "0", "Rz": "60", "Mx": "0", "My": "0"}]
    r = json.loads(w.calcular("aislada", json.dumps({"datos": d, "hipotesis": hip})), parse_constant=rechazar)
    assert r["ok"] and not r["verifica"]


def test_ajustar_reparte_las_columnas_nuevas_dentro_de_L():
    d = dict(TIPOS["combinada"]["defectos"], n_columnas="3", L="6")
    n = json.loads(w.ajustar("combinada", json.dumps(d), "2"))
    assert n["bx_3"] == "0.4" and n["pos_y_3"] == "0" and n["pos_x_3"] == "1.5"  # -3 + 6/4*3
    assert n["pos_x_1"] == d["pos_x_1"]  # no toca lo existente
    d["bx_3"] = "0.5"
    assert json.loads(w.ajustar("combinada", json.dumps(d), "2"))["bx_3"] == "0.5"
    assert json.loads(w.ajustar("aislada", json.dumps(d), "2")) == d


def _tres_columnas(**cambios) -> dict:
    d = dict(TIPOS["combinada"]["defectos"], n_columnas="3")
    return {**json.loads(w.ajustar("combinada", json.dumps(d), "2")), **cambios}


def test_combinada_tres_columnas_con_posiciones_validas():
    assert _calcular("combinada", _tres_columnas(pos_x_3="0"))["ok"]


def test_columnas_superpuestas_dan_mensaje_claro():
    r = _calcular("combinada", _tres_columnas())  # la columna nueva cae sobre una existente
    assert not r["ok"] and "superponen" in r["error"]


def test_el_informe_html_no_deja_etiquetas_sin_escapar():
    d = dict(TIPOS["aislada"]["defectos"])
    h = _calcular("aislada", d)["informe_html"]
    assert "<script" not in h and "<p " in h


@pytest.mark.parametrize("tid", list(TIPOS))
def test_esquemas_en_svg_iguales_al_escritorio(tid):
    """Cada vista que ofrece el resultado se dibuja (las mismas figuras de matplotlib que el escritorio)."""
    pytest.importorskip("matplotlib")
    t = TIPOS[tid]
    entrada = json.dumps({"datos": t["defectos"], "hipotesis": t["hipotesis"]})
    web = json.loads(w.calcular(tid, entrada))
    claves = [v["clave"] for v in web["vistas"]]
    assert {"planta", "corte_x", "corte_y", "3d"} <= set(claves)
    assert ("cargas" in claves) == (tid == "aislada") and ("diagramas" in claves) == (tid == "combinada")
    for clave in claves:
        e = json.loads(w.esquema(tid, entrada, clave, json.dumps({"elev": 10, "azim": 30})))
        assert e["ok"], (clave, e.get("error"))
        assert "<svg" in e["svg"]


def test_esquemas_del_tronco_solo_con_tronco_armado():
    pytest.importorskip("matplotlib")
    t = TIPOS["aislada"]
    d = {**t["defectos"], "tronco_h": "0.5", "tronco_n_esquina": "4", "tronco_de_esq": "16", "tronco_de": "8",
         "tronco_se": "15"}
    entrada = json.dumps({"datos": d, "hipotesis": t["hipotesis"]})
    web = json.loads(w.calcular("aislada", entrada))
    assert web["ok"], web.get("error")
    claves = [v["clave"] for v in web["vistas"]]
    assert {"tronco_seccion", "tronco_x", "tronco_y"} <= set(claves)
    assert all(json.loads(w.esquema("aislada", entrada, k))["ok"] for k in ("tronco_seccion", "tronco_x"))


@pytest.mark.parametrize("tid", ["aislada", "combinada"])
def test_exporta_la_memoria(tid):
    pytest.importorskip("matplotlib")
    pytest.importorskip("docx")
    t = TIPOS[tid]
    pedido = json.dumps({"tipo": tid, "datos": t["defectos"], "hipotesis": t["hipotesis"], "ident": {"Obra": "Galpón Ñandú"}})
    for formato, firma in (("pdf", b"%PDF"), ("docx", b"PK")):
        r = json.loads(w.exportar(formato, pedido))
        assert r["ok"] and base64.b64decode(r["base64"]).startswith(firma)


@pytest.mark.parametrize("tid", ["aislada", "combinada"])
def test_modelo_3d_para_el_visor(tid):
    t = TIPOS[tid]
    r = json.loads(w.escena(tid, json.dumps({"datos": t["defectos"], "hipotesis": t["hipotesis"]})))
    assert r["ok"], r.get("error")
    e = r["escena"]
    assert {c["titulo"] for c in e["caras"]} == {"Base", "Tronco de columna"}
    assert len({c["cuerpo"] for c in e["caras"]}) == (2 if tid == "aislada" else 3)
    z = [p[2] for c in e["caras"] for p in c["poligono"]]
    assert min(z) == pytest.approx(0)  # apoyado en el piso del visor
    for c in e["caras"]:  # la normal apunta hacia afuera del recorrido de los vértices
        a, b, d = (c["poligono"][i] for i in (0, 1, 2))
        u, v = [b[i] - a[i] for i in range(3)], [d[i] - b[i] for i in range(3)]
        cruz = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        assert sum(p * q for p, q in zip(cruz, c["normal"], strict=True)) > 0
    x = [p[0] for c in e["caras"] for p in c["poligono"]]
    armadura = [n for n in e["lineas"] if n["color"] == [163, 73, 31]]
    assert len(armadura) > 10
    assert all(min(x) < p[0] < max(x) and p[2] > 0 for n in armadura for p in (n["a"], n["b"]))


def test_el_modelo_3d_no_carga_matplotlib():
    """En la web el modelo aparece enseguida: matplotlib (12 MB) se baja recién con los esquemas 2D."""
    import os
    import subprocess
    import sys
    codigo = ("import sys, json; sys.modules['matplotlib'] = None\nimport web_api as w\n"
              "t = json.loads(w.catalogos())['tipologias'][0]\n"
              "r = json.loads(w.escena(t['id'], json.dumps({'datos': t['defectos'], 'hipotesis': t['hipotesis']})))\nassert r['ok'], r")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)})
    assert r.returncode == 0, r.stderr
