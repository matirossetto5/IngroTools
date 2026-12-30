"""La versión web llama a `ingrohydra.web_api` desde el navegador (Pyodide): debe dar los mismos números que el
cálculo de escritorio y no fallar sin matplotlib."""

import base64
import json

import pytest

from ingrohydra import web_api
from ingrohydra.core import lluvia
from ingrohydra.procedimientos import bajantes, canales, conductales, presion


def _calc(pestana, datos):
    return json.loads(web_api.calcular(pestana, json.dumps(datos)))


def test_catalogos_son_json_y_traen_lo_necesario():
    c = json.loads(web_api.catalogos())
    assert {"manning", "localidades", "rugosidades", "fluidos", "bajantes", "conductales", "presion"} <= set(c)
    assert any(l["nombre"].startswith("Cordoba") or "Córdoba" in l["nombre"] for l in c["localidades"])
    assert c["bajantes"]["factorDefecto"] == 0.33


CANAL_RECT = {
    "tipo": "rectangular", "pendiente": 0.005, "n": 0.016,
    "rectangular": {"base": 0.48, "mismaAltura": True, "altura": 0.10, "pestanaIzq": 0, "pestanaDer": 0, "factorPct": 50},
    "aporte": {"modo": "directa", "area": 304, "nTramos": 1, "intensidad": 200, "coef": 1.0, "localidad": "Personalizado"},
    "identificacion": {"Obra": "Galpón Norte"},
}


def test_canal_rectangular_igual_que_escritorio():
    r = _calc("canales", CANAL_RECT)
    assert r["ok"], r
    esperado = canales.rectangular(0.48, 0.5 * 0.10, 0.005, 0.016, factor=1.0, altura_izq=0.10, altura_der=0.10)
    q_evacuar = lluvia.aporte(200, 304).caudal_m3s
    assert r["resumen"]["verifica"] == (esperado.caudal >= q_evacuar)
    fila_q = next(f for f in r["filas"] if f[0] == "Caudal del canal Q")
    assert float(fila_q[1]) == pytest.approx(esperado.caudal, abs=5e-6)
    assert "Galpón Norte" in r["memoria_txt"]
    assert "<div" in r["memoria_html"] and r["segmentos"]


def test_canal_trapezoidal_circular_y_faldon():
    trap = dict(CANAL_RECT, tipo="trapezoidal",
                trapezoidal={"base": 0.4, "anchoSuperior": 0.6, "altura": 0.15, "factorPct": 50})
    r = _calc("canales", trap)
    assert r["ok"] and "Talud" in r["derivados"]
    circ = dict(CANAL_RECT, tipo="circular", circular={"diametro": 0.2, "llenado": 0.7, "factorPct": 100})
    assert _calc("canales", circ)["ok"]
    faldon = json.loads(json.dumps(CANAL_RECT))
    faldon["aporte"].update({"modo": "faldon", "largo": 20, "ancho": 15, "nTramos": 2})
    r = _calc("canales", faldon)
    assert r["ok"]
    esperado_q = lluvia.aporte(200, 300).caudal_m3s / 2
    assert f"{esperado_q:.4f}" in r["resumen"]["texto"]


def test_bajantes_igual_que_escritorio():
    r = _calc("bajantes", {"factor": 0.33, "rugosidad": 0.25,
                           "tramos": [{"nombre": "B1", "aporteLs": 5}, {"nombre": "", "aporteLs": "12,5"}]})
    assert r["ok"], r
    esperado = bajantes.dimensionar_tramos([("B1", 0.005), ("Bajada 2", 0.0125)])
    assert [f[1] for f in r["tabla"]["filas"]] == [e.nominal for e in esperado]
    assert [f[5] for f in r["tabla"]["filas"]] == ["OK" if e.verifica else "NO" for e in esperado]


def test_conductales_igual_que_escritorio():
    tramos = [{"nombre": "T1", "longitud": 10, "ancho": 5, "largo": 4, "diametro": "", "pendiente": 0.01, "n": 0.009,
               "cantidad": 1, "cotaProyecto": 0.0, "cotaInicial": -0.8},
              {"nombre": "T2", "longitud": 12, "ancho": 6, "largo": 5, "diametro": 200, "pendiente": 0.01, "n": 0.009,
               "cantidad": 1, "cotaProyecto": 0.0, "cotaInicial": ""}]
    r = _calc("conductales", {"intensidad": 200, "tramos": tramos})
    assert r["ok"], r
    esperado = conductales.calcular_red([
        conductales.TramoConductal("T1", 10, 5, 4, None, 0.01, 0.009, 1, 0.0, -0.8),
        conductales.TramoConductal("T2", 12, 6, 5, 200, 0.01, 0.009, 1, 0.0, None)], 200)
    assert [float(f[2]) for f in r["tabla"]["filas"]] == [e.diametro_mm for e in esperado]
    assert [float(f[9]) for f in r["tabla"]["filas"]] == pytest.approx([round(e.tapada, 2) for e in esperado])
    assert "Metros de caño: 22.0 m" in r["resumen"]["texto"]


def test_conductales_sin_cota_inicial_da_error_claro():
    r = _calc("conductales", {"intensidad": 200, "tramos": [
        {"nombre": "T1", "longitud": 10, "ancho": 5, "largo": 4, "pendiente": 0.01, "n": 0.009, "cantidad": 1}]})
    assert not r["ok"] and "cota inicial" in r["error"]


def test_presion_automatico_y_fijo_igual_que_escritorio():
    base = {"fluido": "Agua", "material": "PVC", "caudalLs": 50, "longitud": 100, "sumaK": 0, "velocidadMax": 2}
    r = _calc("presion", dict(base, diametro="auto"))
    esperado = presion.seleccionar_diametro(50, 100, "PVC", "Agua", 0, 2, None)
    assert r["ok"] and f"{esperado.diametro * 1000:g}" == r["filas"][1][1]
    r2 = _calc("presion", dict(base, diametro="200"))
    e2 = presion.calcular_tramo(50, 200, 100, "PVC", "Agua", 0)
    assert float(next(f for f in r2["filas"] if f[0] == "Pérdida total H")[1]) == pytest.approx(e2.perdida_total, abs=5e-4)


def test_presion_sin_solucion():
    r = _calc("presion", {"fluido": "Agua", "material": "PVC", "caudalLs": 5000, "longitud": 100, "velocidadMax": 0.1,
                          "diametro": "auto"})
    assert not r["ok"] and "Ningún diámetro" in r["error"]


def test_errores_de_datos_no_rompen():
    assert not _calc("canales", dict(CANAL_RECT, pendiente=""))["ok"]
    assert not _calc("bajantes", {"factor": 0.33, "rugosidad": 0.25, "tramos": []})["ok"]
    assert not _calc("inexistente", {})["ok"]


def test_memoria_completa_junta_varias_pestanas():
    a = _calc("canales", CANAL_RECT)
    b = _calc("bajantes", {"factor": 0.33, "rugosidad": 0.25, "tramos": [{"nombre": "B1", "aporteLs": 5}]})
    r = json.loads(web_api.memoria(json.dumps({
        "identificacion": {"Obra": "X"},
        "memorias": [["Canal", a["segmentos"]], ["Bajantes", b["segmentos"]]]})))
    txt = r["memoria_txt"].upper()
    assert r["ok"] and "CANAL" in txt and "BAJANTES" in txt
    assert not json.loads(web_api.memoria(json.dumps({"memorias": []})))["ok"]


def test_cada_pestana_trae_sus_esquemas_del_escritorio():
    """Los mismos dibujos de `ui/widgets/diagrama.py`, como SVG (`reporte/esquemas_svg.py`)."""
    casos = {
        "canales": (CANAL_RECT, ["Sección del canal", "Captación: techo → canaleta"]),
        "bajantes": ({"factor": 0.33, "rugosidad": 0.25, "tramos": [{"nombre": "B1", "aporteLs": 5},
                                                                   {"nombre": "B2", "aporteLs": 40}]},
                     ["Bajantes y sección crítica (flujo anular)"]),
        "conductales": ({"intensidad": 200, "tramos": [
            {"nombre": "T1", "longitud": 10, "ancho": 5, "largo": 4, "diametro": "", "pendiente": 0.01, "n": 0.009,
             "cantidad": 1, "cotaProyecto": 0.0, "cotaInicial": -0.8},
            {"nombre": "T2", "longitud": 12, "ancho": 6, "largo": 5, "diametro": 200, "pendiente": 0.01, "n": 0.009,
             "cantidad": 2, "cotaProyecto": 0.0, "cotaInicial": ""}]}, ["Perfil longitudinal de la red"]),
        "presion": ({"fluido": "Agua", "material": "PVC", "caudalLs": 50, "longitud": 100, "sumaK": 3,
                     "velocidadMax": 2, "diametro": "auto"}, ["Líneas de energía y piezométrica"]),
    }
    for pestana, (datos, titulos) in casos.items():
        r = _calc(pestana, datos)
        assert r["ok"], (pestana, r)
        assert [e["titulo"] for e in r["esquemas"]] == titulos
        assert all(e["svg"].startswith("<svg") and e["svg"].endswith("</svg>") for e in r["esquemas"])
    for tipo, extra in (("trapezoidal", {"trapezoidal": {"base": 0.4, "anchoSuperior": 0.6, "altura": 0.15,
                                                          "factorPct": 50}}),
                        ("circular", {"circular": {"diametro": 0.2, "llenado": 0.7, "factorPct": 100}})):
        r = _calc("canales", dict(CANAL_RECT, tipo=tipo, **extra))
        assert f"Sección {tipo}" in r["esquemas"][0]["svg"]


# ------------------------------------------------------------------ entradas imposibles y datos entre pestañas
@pytest.mark.parametrize("valor", ["nan", "inf", "-inf", "1e999", "abc", ""])
def test_un_numero_invalido_da_un_error_claro_con_el_nombre_del_campo(valor):
    r = _calc("presion", {"fluido": "Agua", "material": "PVC", "caudalLs": valor, "longitud": 100, "velocidadMax": 2})
    assert not r["ok"] and "Caudal Q" in r["error"]


def test_una_cantidad_de_tramos_absurda_se_rechaza_sin_colgarse():
    aporte = {"modo": "faldon", "largo": 20, "ancho": 10, "nTramos": 10 ** 9, "intensidad": 200, "coef": 1}
    base = {"tipo": "circular", "pendiente": 0.005, "n": 0.009, "circular": {"diametro": 0.2, "llenado": 0.75, "factorPct": 100}}
    r = _calc("canales", {**base, "aporte": aporte})
    assert not r["ok"] and "200" in r["error"]
    r = _calc("canales", {**base, "aporte": {**aporte, "nTramos": 4}})
    assert r["porBajada"]["cantidad"] == 4 and r["porBajada"]["ls"] == pytest.approx(200 * 200 / 3600 / 4, abs=1e-3)


def test_presion_inversa_y_precios_de_conductales():
    r = _calc("presion", {"modo": "caudal", "cargaDisponible": 5, "diametro": 63, "fluido": "Agua", "material": "PVC",
                          "longitud": 80, "sumaK": 2, "velocidadMax": 3})
    assert r["ok"] and float(next(f for f in r["filas"] if f[0] == "Pérdida total H")[1]) == pytest.approx(5, abs=1e-3)
    tramo = {"nombre": "T1", "longitud": 10, "ancho": 5, "largo": 4, "diametro": 160, "pendiente": 0.01, "n": 0.009,
             "cantidad": 2, "cotaProyecto": 0, "cotaInicial": -0.8}
    r = _calc("conductales", {"intensidad": 200, "tramos": [tramo], "precios": {"160": "1000", "200": ""}})
    assert "20.0 m" in r["resumen"]["texto"] and "$ 20.000" in r["resumen"]["texto"]


def test_exporta_la_memoria_con_los_esquemas():
    pytest.importorskip("matplotlib")
    pytest.importorskip("docx")
    import io

    from PIL import Image
    png = io.BytesIO()
    Image.new("RGB", (60, 30), "white").save(png, "PNG")
    imagen = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
    r = _calc("canales", CANAL_RECT)
    pedido = {"identificacion": {"Obra": "Galpón Ñandú"}, "memorias": [["Canal", r["segmentos"]]],
              "figuras": {"Canal": [["Sección del canal", imagen]]}}
    for formato, firma in (("pdf", b"%PDF"), ("docx", b"PK")):
        s = json.loads(web_api.exportar(formato, json.dumps(pedido)))
        assert s["ok"] and base64.b64decode(s["base64"]).startswith(firma)
    assert not json.loads(web_api.exportar("pdf", "{}"))["ok"]
