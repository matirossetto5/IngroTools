"""Paridad de la versión web (`web_api.py`) con el escritorio.

* Sin Qt: cada tipología calcula con sus defectos, en las dos normas cuando corresponde, y la memoria sale idéntica a la
  del ejecutor (`generar_reporte_*`).
* Con PySide6 instalado: los `armar_args()` de cada página de escritorio y los `armar_*` de la web devuelven el mismo
  `Namespace` con los mismos datos (los defectos y varios casos editados)."""

from __future__ import annotations

import json

import pytest

import web_api as w
from gui.ejecutar_cartel import generar_reporte_cartel
from gui.ejecutar_edificio_sprfv import generar_reporte
from gui.ejecutar_edificio_sprfv_2005 import generar_reporte_2005

TIPOS = list(w.TIPOLOGIAS)
CON_2005 = ["edificio_sprfv", "edificio_cr", "cartel", "cubierta_aislada"]


def _calc(tipo: str, **datos) -> dict:
    return json.loads(w.calcular(tipo, json.dumps(datos)))


def test_catalogo_trae_las_ocho_tipologias_y_ciudades():
    c = json.loads(w.catalogos())
    assert [t["id"] for t in c["tipologias"]] == TIPOS
    assert "Córdoba" in c["ciudades"] or len(c["ciudades"]) > 10
    for t in c["tipologias"]:
        claves = {campo["k"] for s in t["secciones"] for campo in s["campos"] if "k" in campo}
        faltan = claves - set(t["defectos"]) - {"area_comp"}
        assert not faltan, (t["id"], faltan)


@pytest.mark.parametrize("tipo", TIPOS)
def test_cada_tipologia_calcula_con_sus_defectos(tipo):
    r = _calc(tipo)
    assert r["ok"], r.get("error")
    assert len(r["tarjetas"]) >= 3
    assert r["memoria_txt"] and "<" in r["memoria_html"]


@pytest.mark.parametrize("tipo", CON_2005)
def test_norma_2005_y_comparacion(tipo):
    r = _calc(tipo, norma="2005")
    assert r["ok"], r.get("error")
    assert r["norma"] == "2005"
    assert r["comparacion_txt"]


@pytest.mark.parametrize("tipo", ["edificio_sprfv", "edificio_cr", "cartel", "cubierta_aislada"])
def test_exposicion_a_solo_en_2005(tipo):
    r = _calc(tipo, exposicion="A")
    assert not r["ok"] and "exposición A" in r["error"]
    assert _calc(tipo, exposicion="A", norma="2005")["ok"]


def test_memoria_igual_a_la_del_ejecutor():
    f = w.Formulario(dict(w.DEFECTOS_CARTEL))
    assert _calc("cartel")["memoria_txt"] == generar_reporte_cartel(w.armar_cartel(f))
    f = w.Formulario(dict(w.DEFECTOS_SPRFV, norma="2005"))
    assert _calc("edificio_sprfv", norma="2005")["memoria_txt"] == generar_reporte_2005(w.armar_sprfv(f))
    f = w.Formulario(dict(w.DEFECTOS_SPRFV))
    assert _calc("edificio_sprfv")["memoria_txt"] == generar_reporte(w.armar_sprfv(f))


def test_memoria_sin_referencias_al_escritorio():
    r = _calc("cartel")
    for html in (r["memoria_html"], r["comparacion_html"]):
        assert "Ver texto original" not in html and "abren la página" not in html
        assert "Descargar texto" in html


def test_error_de_dato_y_campo_vacio():
    r = _calc("silos", diametro="abc")
    assert not r["ok"] and "Diámetro D" in r["error"]
    r = _calc("edificio_sprfv", clasificacion="parcialmente_cerrado")
    assert not r["ok"] and "abertura" in r["error"]
    assert _calc("edificio_sprfv", clasificacion="parcialmente_cerrado", altura_abertura="5")["ok"]


def test_alturas_calculadas_de_la_nave():
    r = _calc("edificio_sprfv", modo_alturas="columna_cumbrera", altura_columna="6", altura_cumbrera="10")
    assert r["ok"]
    assert set(r["derivados"]) == {"altura", "theta"}
    assert float(r["derivados"]["altura"]) == pytest.approx(8.0)


def test_area_efectiva_del_componente():
    r = _calc("edificio_cr", luz_comp="6", ancho_comp="1")
    assert r["derivados"]["area_comp_valor"] == "12"
    assert "ampliado" in r["derivados"]["area_comp"]


def test_unidad_de_presion_en_tarjetas():
    kn = _calc("cartel")["tarjetas"][2]["valor"]
    kg = _calc("cartel", _unidad="kg/m²")["tarjetas"][2]["valor"]
    assert kn.endswith("kN/m²") and kg.endswith("kg/m²")
    assert float(kg.split()[0]) == pytest.approx(float(kn.split()[0]) * 1000 / 9.80665, rel=1e-2)
    assert _calc("cartel")["tarjetas"][2]["valor"].endswith("kN/m²")  # no queda pegada la unidad anterior


# ---------------------------------------------------------------------------- paridad con las páginas Qt

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="paridad con el escritorio: requiere PySide6",
                                exc_type=ImportError)

# (página, clave web, función que arma, ediciones de prueba en formato web)
CASOS = [
    ("ui.pages.edificio_sprfv_page:EdificioSprfvPage", "edificio_sprfv", w.armar_sprfv, [
        {}, {"norma": "2005", "ciudad": "Córdoba", "v": "43"}, {"metodo_g": "flexible", "n1": "1.2", "beta": "2"},
        {"metodo_g": "flexible", "origen_n1": "portico_acero"},
        {"clasificacion": "parcialmente_cerrado", "altura_abertura": "6", "kzt_paralela": "1.1"},
        {"modo_alturas": "columna_cumbrera", "altura_columna": "6", "altura_cumbrera": "10"}]),
    ("ui.pages.edificio_cr_page:EdificioCrPage", "edificio_cr", w.armar_cr, [
        {}, {"forma": "abovedada", "r_flecha": "0.25"}, {"forma": "cupula", "z_domo": "12", "theta": "30"},
        {"elevado": "1"}, {"altura": "25", "z_punto": "20", "norma": "2005", "proc_alternativo": "1"},
        {"forma": "diente_sierra", "modulo_sierra": "BCD"}]),
    ("ui.pages.cartel_page:CartelPage", "cartel", w.armar_cartel, [
        {}, {"norma": "2005", "tipo": "abierto", "solidez": "0.4", "elementos": "circulares", "diametro": "0.1"},
        {"tipo": "torre_cuadrada", "diagonal": "1"}, {"norma": "2005", "v_2005": "50"}]),
    ("ui.pages.cubierta_aislada_page:CubiertaAisladaPage", "cubierta_aislada", w.armar_ca, [
        {}, {"forma": "dos_aguas_diedro_negativo", "bloqueo": "1", "norma": "2005", "zeta": "0.5", "alero_alto": "1"}]),
    ("ui.pages.cubiertas_curvas_page:CubiertasCurvasPage", "cubiertas_curvas", w.armar_curvas, [
        {}, {"modo": "cupula"}, {"longitud": "50", "clasificacion": "parcialmente_abierto", "altura_abertura": "4"}]),
    ("ui.pages.silos_page:SilosPage", "silos", w.armar_silos, [
        {}, {"s_d": "1.1", "caso_agrupado": "B", "abierto_arriba": "1", "gcpi": "0.18"}]),
    ("ui.pages.paneles_solares_page:PanelesSolaresPage", "paneles_solares", w.armar_paneles, [
        {}, {"modo": "techo_paralelo", "forma": "cuatro_aguas", "voladizo": "1"}, {"modo": "terreno", "frecuencia": "3"}]),
    ("ui.pages.otras_estructuras_page:OtrasEstructurasPage", "otras_estructuras", w.armar_oe, [
        {}, {"modo": "parapeto", "zona_pared": "5"}, {"modo": "alero", "hc_he": "0.5"}]),
]


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _poner_en_pagina(pagina, tipo: str, datos: dict) -> None:
    """Carga en la página Qt los datos en formato web (claves de combos → índice por dato o por etiqueta)."""
    for clave, valor in datos.items():
        widget = pagina._campos[clave]
        if isinstance(widget, QtWidgets.QComboBox):
            i = widget.findData(valor)
            if i < 0:
                etiquetas = _etiquetas_web(tipo, clave)
                i = widget.findText(etiquetas.get(valor, valor))
            assert i >= 0, (clave, valor)
            widget.setCurrentIndex(i)
        else:
            pagina.poner(clave, valor)


def _etiquetas_web(tipo: str, clave: str) -> dict:
    for s in w.TIPOLOGIAS[tipo]["spec"]:
        for c in s["campos"]:
            if c.get("k") == clave and c["tipo"] == "combo":
                return {v: e for v, e in c["opciones"]}
    return {}


@pytest.mark.parametrize("ruta,tipo,armar,ediciones", CASOS, ids=[c[1] for c in CASOS])
def test_armar_args_igual_al_escritorio(app, ruta, tipo, armar, ediciones):
    import importlib

    modulo, clase = ruta.split(":")
    norma = {"2025": "CIRSOC 102-25", "2005": "CIRSOC 102-2005"}
    for edicion in ediciones:
        pagina = getattr(importlib.import_module(modulo), clase)()
        defectos = dict(w.TIPOLOGIAS[tipo]["defectos"])
        for datos in (defectos, edicion):  # primero los defectos y después, en orden, lo editado
            _poner_en_pagina(pagina, tipo, {k: (norma[v] if k == "norma" else v) for k, v in datos.items()
                                            if k in pagina._campos})
        if tipo == "edificio_sprfv":
            pagina._sincronizar_alturas()
        f = w.Formulario({**defectos, **edicion})
        if tipo == "edificio_sprfv":
            w._alturas_sprfv(f)
        esperado, obtenido = vars(pagina.armar_args()), vars(armar(f))
        assert obtenido == esperado, (tipo, edicion)
