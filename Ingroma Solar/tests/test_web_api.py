"""Pruebas del puente web (`web_api.py`): mismo motor que el escritorio, entrada y salida en JSON."""

from __future__ import annotations

import json

import pytest

import web_api
from engine.quick import build_quick_quote, find_city


def _defectos() -> dict[str, str]:
    return json.loads(web_api.catalogos())["tipologias"][0]["defectos"]


def _calcular(datos: dict, clima=None) -> dict:
    return json.loads(web_api.calcular("rapida", json.dumps({"datos": datos, "clima": clima})))


def _tmy_pvgis(ciudad: str = "Córdoba", factor: float = 0.7) -> dict:
    """Año típico con el formato de PVGIS (cada mes de un año distinto, como el real), a partir del cielo despejado."""
    base = web_api.clima_despejado(find_city(ciudad).to_site()).data
    filas = [{"time(UTC)": ts.replace(year=2005 + ts.month % 5).strftime("%Y%m%d:%H%M"), "G(h)": r.ghi * factor,
              "Gb(n)": r.dni * factor, "Gd(h)": r.dhi, "T2m": 18.0, "WS10m": 3.0} for ts, r in base.iterrows()]
    return {"inputs": {"location": {"latitude": -31.4}}, "outputs": {"tmy_hourly": filas}}


def test_catalogo_ciudades_y_formulario():
    cat = json.loads(web_api.catalogos())
    assert len(cat["ciudades"]) >= 20 and {"etiqueta", "lat", "lon", "alt"} <= set(cat["ciudades"][0])
    tipo = cat["tipologias"][0]
    claves = {c["k"] for s in tipo["secciones"] for c in s["campos"] if "k" in c}
    assert claves <= set(tipo["defectos"]) and {"ciudad", "consumo_anual", "precio_kwh", "area_techo"} <= claves
    assert tipo["defectos"]["ciudad"] in {c["etiqueta"] for c in cat["ciudades"]}


def test_sin_clima_usa_cielo_despejado_igual_que_el_escritorio():
    r = _calcular(_defectos())
    assert r["ok"] and r["clima"] == {"fuente": "clearsky_fallback", "etiqueta": r["clima"]["etiqueta"], "respaldo": True}
    assert any("sobrestima" in a for a in r["advertencias"])
    d = _defectos()
    cot = build_quick_quote(web_api.clima_despejado(find_city(d["ciudad"]).to_site()), 4800, 90)
    assert [o["paneles"] for o in r["ofertas"]] == [o.n_panels for o in cot.offers]
    assert r["ofertas"][1]["recomendada"] and r["ofertas"][1]["produccion_anual"] == pytest.approx(cot.offers[1].annual_production_kwh)


def test_con_tmy_de_pvgis_produce_menos_y_no_avisa():
    d = _defectos()
    sin, con = _calcular(d), _calcular(d, _tmy_pvgis())
    assert con["ok"] and con["clima"]["fuente"] == "pvgis_tmy" and not con["clima"]["respaldo"]
    assert not any("sobrestima" in a for a in con["advertencias"])
    assert con["ofertas"][1]["produccion_anual"] < sin["ofertas"][1]["produccion_anual"]


def test_tmy_roto_vuelve_al_respaldo_con_aviso():
    r = _calcular(_defectos(), {"outputs": {"tmy_hourly": [{"time(UTC)": "20050101:0000"}]}})
    assert r["ok"] and r["clima"]["respaldo"] and any("PVGIS" in a for a in r["advertencias"])


def test_tres_ofertas_con_propuesta_html_para_el_cliente():
    d = dict(_defectos(), cliente="Juana Pérez <b>", lugar="Casa de campo", empresa="Ingro SRL")
    r = _calcular(d)
    assert [o["nombre"] for o in r["ofertas"]] == ["Ahorro básico", "Recomendada", "Máxima producción"]
    html = r["ofertas"][0]["propuesta_html"]
    assert html.startswith("<!DOCTYPE html>") and "Ingro SRL" in html and "Casa de campo" in html
    assert "Juana Pérez &lt;b&gt;" in html and "Juana Pérez <b>" not in html  # se escapa el texto del usuario


def test_consumo_mensual_completo_manda_y_se_nota_estacional():
    d = dict(_defectos(), **{f"mes_{i + 1}": str(300 + 50 * (i % 3)) for i in range(12)})
    r = _calcular(d)
    assert r["ok"] and r["estacional"] and r["consumo_anual"] == pytest.approx(sum(300 + 50 * (i % 3) for i in range(12)))
    assert len(r["consumo_mensual"]) == 12 and len(r["ofertas"][0]["produccion_mensual"]) == 12


def test_techo_chico_limita_los_paneles():
    r = _calcular(dict(_defectos(), area_techo="10"))
    assert r["ok"] and max(o["paneles"] for o in r["ofertas"]) <= 3 and any(o["limitada_por_techo"] for o in r["ofertas"])


def test_supuestos_editables_y_coma_decimal():
    base = _calcular(_defectos())
    caro = _calcular(dict(_defectos(), costo_wp="1,5"))
    assert caro["ofertas"][1]["inversion_usd"] > base["ofertas"][1]["inversion_usd"]


def test_punto_de_miles():
    """«4.800» kWh son cuatro mil ochocientos; un costo de «1.25» US$/Wp sigue siendo decimal."""
    r = _calcular(dict(_defectos(), consumo_anual="4.800", costo_wp="1.25"))
    assert r["consumo_anual"] == pytest.approx(4800)
    o = r["ofertas"][1]
    assert o["inversion_usd"] / (o["kwp"] * 1000) == pytest.approx(1.25)


def test_avisos_para_quien_cotiza_no_van_en_la_propuesta():
    """Un consumo raro se avisa en pantalla (antes la web no lo mostraba) pero no en el documento del cliente."""
    r = _calcular(dict(_defectos(), consumo_anual="300"))
    raro = [a for a in r["advertencias"] if "consumo" in a.lower()]
    assert raro and all(a not in o["propuesta_html"] for a in raro for o in r["ofertas"])


def test_meses_incompletos_se_avisan():
    r = _calcular(dict(_defectos(), consumo_anual="4800", mes_1="500", mes_2="450"))
    assert r["ok"] and not r["estacional"] and r["consumo_anual"] == pytest.approx(4800)
    assert any("2 de los 12 meses" in a for a in r["advertencias"])


@pytest.mark.parametrize("cambio,mensaje", [
    ({"ciudad": "Atlantis"}, "ciudad"), ({"consumo_anual": ""}, "consumo"), ({"precio_kwh": "0"}, "precio"),
    ({"precio_kwh": "x"}, "no es un número"), ({"consumo_anual": "nan"}, "no es un número"),
    ({"consumo_anual": "4500 kWh"}, "no es un número"),
    ({"anios": "1000"}, "Vida útil considerada: tiene que estar entre 1 y 40"),
    ({"panel_wp": "0"}, "entre 50 y 1.000"), ({"costo_wp": "-1"}, "entre 0,1 y 10"),
])
def test_errores_claros(cambio, mensaje):
    r = _calcular(dict(_defectos(), **cambio))
    assert not r["ok"] and mensaje in r["error"]


def test_archivos_de_clima_unicos_y_legibles():
    cat = json.loads(web_api.catalogos())
    archivos = [c["clima"] for c in cat["ciudades"]]
    assert len(set(archivos)) == len(archivos) and all(a.startswith("clima/") and a.endswith(".json") for a in archivos)
    assert web_api.archivo_clima("Río Gallegos, Santa Cruz") == "clima/rio-gallegos-santa-cruz.json"


def test_ubicacion_propia_por_coordenadas():
    cat = json.loads(web_api.catalogos())
    opciones = [o[0] for c in cat["tipologias"][0]["secciones"][0]["campos"] if c.get("k") == "ciudad" for o in c["opciones"]]
    assert opciones[-1] == web_api.COORDENADAS
    base = dict(_defectos(), ciudad=web_api.COORDENADAS)
    assert "latitud" in _calcular(base)["error"]
    assert "-90 a 90" in _calcular(dict(base, lat="-120", lon="-64"))["error"]
    r = _calcular(dict(base, lat="-31,42", lon="-64.19", alt="400"), _tmy_pvgis())
    assert r["ok"] and r["ciudad"] == "-31.4200, -64.1900" and r["clima"]["fuente"] == "pvgis_tmy"
    assert "-31.4200, -64.1900" in r["ofertas"][1]["propuesta_html"]


def test_graficos_del_escritorio_en_svg():
    """Consumo vs. generación y flujo de fondos por oferta; clima y recorrido solar (mismos SVG que el escritorio)."""
    r = _calcular(_defectos(), _tmy_pvgis())
    assert r["ok"]
    titulos = [g["titulo"] for g in r["graficos_clima"]]
    assert {"Irradiación mensual", "Temperatura", "Recorrido solar", "GHI por mes y hora"} <= set(titulos)
    for o in r["ofertas"]:
        assert [g["titulo"] for g in o["graficos"]] == ["Consumo y generación por mes", "Flujo de fondos"]
    assert all(g["svg"].startswith("<svg") for o in r["ofertas"] for g in o["graficos"])


@pytest.mark.parametrize("formato, firma", [("pdf", b"%PDF"), ("docx", b"PK")])
def test_exporta_la_propuesta(formato, firma):
    pytest.importorskip("matplotlib")
    pytest.importorskip("docx")
    import base64
    d = dict(_defectos(), cliente="Juana Pérez", lugar="Casa de campo", empresa="Ingro SRL")
    r = json.loads(web_api.exportar(formato, json.dumps({"datos": d, "clima": None, "oferta": "Ahorro básico"})))
    assert r["ok"] and base64.b64decode(r["base64"]).startswith(firma)
    r = json.loads(web_api.exportar(formato, json.dumps({"datos": d, "clima": None, "oferta": "No existe"})))
    assert not r["ok"] and "opción" in r["error"]


def test_la_propuesta_exportada_dice_lo_mismo_que_la_html():
    from engine.reports.quick_common import propuesta
    entrada = {"datos": dict(_defectos(), cliente="Juana Pérez"), "clima": None}
    oferta = web_api._cotizar(entrada)[0].offers[1]
    html = json.loads(web_api.calcular("rapida", json.dumps(entrada)))["ofertas"][1]["propuesta_html"]
    m = propuesta(web_api._propuesta(entrada, oferta))
    assert m.clase == "Propuesta de energía solar" and m.proyecto.comitente == "Juana Pérez"
    for b in m.bloques:
        for fila in b.filas[1:]:
            assert all(celda.partition(" (≈")[0] in html for celda in fila), fila
