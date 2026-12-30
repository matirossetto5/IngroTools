"""Puente web (`web_api.py`): mismos resultados que el motor de escritorio y formularios coherentes con él."""

from __future__ import annotations

import base64
import json

import pytest
import web_api as w
from ingrocz import entrada

CAT = json.loads(w.catalogos())
TIPOS = {t["id"]: t for t in CAT["tipologias"]}


def _calc(tid: str, datos: dict | None = None, hip: list | None = None) -> dict:
    t = TIPOS[tid]
    return json.loads(w.calcular(tid, json.dumps({"datos": datos or t["defectos"], "hipotesis": t["hipotesis"] if hip is None else hip})))


def test_hay_una_pestaña_por_tipo_de_correa():
    assert list(TIPOS) == ["cubierta", "lateral", "frente_posterior", "entrepiso"]


@pytest.mark.parametrize("tid", list(TIPOS))
def test_todo_campo_tiene_valor_inicial_y_las_condiciones_apuntan_a_campos_reales(tid):
    t = TIPOS[tid]
    claves = {c["k"] for s in t["secciones"] for c in s["campos"] if "k" in c}
    assert claves <= set(t["defectos"])
    for s in t["secciones"]:
        for c in s["campos"]:
            assert set(c.get("si", {})) <= set(t["defectos"])


@pytest.mark.parametrize("tid", list(TIPOS))
def test_web_igual_al_motor_de_escritorio(tid):
    web = _calc(tid)
    esc = entrada.calcular_caso(entrada.caso_por_defecto(tid))
    assert web["ok"] and len(web["tramos"]) == len(esc)
    r = esc["extremo"]
    assert web["tramos"][0]["ratio"] == pytest.approx(r.ratio_max_global, abs=1e-4)
    assert web["verifica"] == r.verifica_global
    assert [v["nombre"] for v in web["tramos"][0]["verificaciones"]] == [v.nombre for v in r.verificaciones_normativas]


def test_entrepiso_tiene_limite_de_flecha_mas_exigente():
    cub, ent = _calc("cubierta"), _calc("entrepiso")
    flecha = lambda r: next(v for v in r["tramos"][0]["verificaciones"] if v["nombre"] == "Flecha admisible")  # noqa: E731
    assert (flecha(ent)["capacidad"], flecha(cub)["capacidad"]) == ("13.3333 mm", "40 mm")       # 4 m / 300 y 6 m / 150


def test_correa_z_es_continua_con_dos_tramos():
    d = dict(TIPOS["cubierta"]["defectos"], tipo="Z")
    r = _calc("cubierta", d)
    assert r["ok"] and [t["clave"] for t in r["tramos"]] == ["con_empalme", "sin_empalme"]


def test_c_continua_con_empalme_y_vanos_intermedios():
    d = dict(TIPOS["cubierta"]["defectos"], condicion_apoyo="continua", n_porticos="4", longitud_solape_m="1.2")
    assert [t["clave"] for t in _calc("cubierta", d)["tramos"]] == ["con_empalme", "sin_empalme"]
    d = dict(TIPOS["cubierta"]["defectos"], condicion_apoyo="continua", n_porticos="4", usar_t_intermedio="1", t_intermedio_mm="2")
    assert [t["clave"] for t in _calc("cubierta", d)["tramos"]] == ["extremo", "intermedio"]


def test_perfil_manual_y_acero_manual():
    d = dict(TIPOS["cubierta"]["defectos"], modo="manual", acero_modo="manual", Fy="25", Fu="40")
    assert _calc("cubierta", d)["ok"]


def test_apoyo_agrega_verificaciones_de_aplastamiento():
    base = len(_calc("cubierta")["tramos"][0]["verificaciones"])
    d = dict(TIPOS["cubierta"]["defectos"], apoyo_incluir="1")
    assert len(_calc("cubierta", d)["tramos"][0]["verificaciones"]) == base + 2


def test_viento_ultimo_cambia_el_resultado():
    a = _calc("cubierta")["tramos"][0]["ratio"]
    b = _calc("cubierta", dict(TIPOS["cubierta"]["defectos"], factor_viento="1.0"))["tramos"][0]["ratio"]
    assert a != b


def test_datos_invalidos_dan_mensaje():
    r = _calc("cubierta", dict(TIPOS["cubierta"]["defectos"], separacion_porticos_m="abc"))
    assert not r["ok"] and "Luz entre pórticos" in r["error"]
    assert not _calc("cubierta", hip=[])["ok"]


def test_un_campo_oculto_con_basura_no_impide_calcular():
    """Lo que no se usa no se lee: un perfil manual a medio cargar no molesta con uno de catálogo."""
    d = dict(TIPOS["cubierta"]["defectos"], H_mm="", longitud_solape_m="xx", apoyo_N_cm="")
    assert _calc("cubierta", d)["ok"]


def test_nan_e_infinito_se_rechazan():
    for malo in ("nan", "inf"):
        r = _calc("cubierta", dict(TIPOS["cubierta"]["defectos"], separacion_correas_m=malo))
        assert not r["ok"] and "Separación entre correas" in r["error"]


def test_aprovechamiento_infinito_es_json_valido():
    """`Infinity` no es JSON: el navegador no podía leer la respuesta. Va como null."""
    assert w._ratio(float("inf"), 3) is None and w._ratio(0.5, 3) == 0.5


def test_limite_de_flecha_propio():
    d = dict(TIPOS["cubierta"]["defectos"], denominador_flecha="300")
    flecha = lambda r: next(v for v in r["tramos"][0]["verificaciones"] if v["nombre"] == "Flecha admisible")  # noqa: E731
    assert flecha(_calc("cubierta", d))["capacidad"] == "20 mm" and flecha(_calc("cubierta"))["capacidad"] == "40 mm"


def test_informe_html_y_texto():
    r = _calc("cubierta")
    assert "Análisis de cargas" in r["informe_html"] and "<script" not in r["informe_html"]
    assert "Interacción flexión biaxial" in r["informe_txt"] and "<" not in r["informe_txt"]


@pytest.mark.parametrize("armado", ["simple", "espalda_espalda", "tubo"])
def test_diagramas_conservan_los_extremos_del_motor(armado):
    """Los diagramas de la web (curvas adelgazadas) no pierden el M, V y flecha extremos que resolvió el motor."""
    t = TIPOS["cubierta"]
    datos = {**t["defectos"], "tipo": "C", "armado_tipo": armado, "condicion_apoyo": "continua", "n_porticos": "4"}
    web = _calc("cubierta", datos)
    d = web["diagramas"]
    rep = next(iter(entrada.calcular_caso(w._caso(datos, t["hipotesis"])).values()))
    assert len(d["combinaciones"]) == len(rep.envolvente.resultados)
    assert d["geo"]["n_apoyos"] == 4 and len(d["seccion"]["lineas"]) == (1 if armado == "simple" else 2)
    for c, res in zip(d["combinaciones"], rep.envolvente.resultados):
        f, rv = c["fuerte"], res.resultado
        assert len(f["x"]) <= w.PUNTOS_CURVA * 2
        assert max(f["M"]) == pytest.approx(max(rv.M), abs=1e-4) and min(f["M"]) == pytest.approx(min(rv.M), abs=1e-4)
        assert max(map(abs, f["V"])) == pytest.approx(max(abs(v) for v in rv.V), abs=1e-4)
        assert max(map(abs, f["d"])) == pytest.approx(max(abs(v) for v in rv.v_diag) * 1000, abs=1e-3)
    assert set(d["marcas"]) == {tr["clave"] for tr in web["tramos"]}


@pytest.mark.parametrize("formato, firma", [("pdf", b"%PDF"), ("docx", b"PK")])
def test_exporta_la_memoria(formato, firma):
    pytest.importorskip("matplotlib")
    pytest.importorskip("docx")
    t = TIPOS["cubierta"]
    pedido = {"tipo": "cubierta", "datos": t["defectos"], "hipotesis": t["hipotesis"], "ident": {"Obra": "Galpón Ñandú"}}
    r = json.loads(w.exportar(formato, json.dumps(pedido)))
    assert r["ok"] and base64.b64decode(r["base64"]).startswith(firma)
    pedido["datos"] = {**t["defectos"], "separacion_porticos_m": "abc"}
    r = json.loads(w.exportar(formato, json.dumps(pedido)))
    assert not r["ok"] and r["error"]
