"""Memorias de cálculo: contenido, marcado matemático y paso por el motor común (pantalla, texto y Word)."""

import pytest

from ingro_brand import memoria as motor
from ingrohydra.core import lluvia
from ingrohydra.procedimientos import bajantes, canales, conductales
from ingrohydra.reporte import comun, mathmarkup as mk, memoria, memoria_bajantes, memoria_conductales


def _canal():
    res = canales.rectangular(0.48, 0.07, 0.005, 0.016, factor=0.5)
    return memoria.memoria_segmentos(res, aporte=lluvia.aporte(200, 304), n_tramos=2)


def _bajantes():
    return memoria_bajantes.memoria_bajantes_segmentos(bajantes.dimensionar_tramos([("Fachada norte", 0.01), ("2", 0.02)]))


def _conductales(precios=None):
    tramo = conductales.TramoConductal("1d", 7.5, 15, 12.948, diametro_mm=160, pendiente=0.01, n=0.009, cota_inicial=-0.2)
    return memoria_conductales.memoria_conductales_segmentos(conductales.calcular_red([tramo], 100), 100, precios)


def _texto(nombre, segmentos, identificacion=None):
    return motor.a_texto(comun.memoria_de(nombre, segmentos, identificacion))


@pytest.mark.parametrize("nombre, segmentos, esperado", [
    ("Canal", _canal, "VERIFICA"), ("Bajantes", _bajantes, "Fachada norte"), ("Conductales", _conductales, "Cómputo por diámetro")])
def test_memoria_se_arma_sin_marcado_pendiente(nombre, segmentos, esperado):
    segs = segmentos()
    for tag, texto in segs:
        if tag in memoria.MATH_TAGS:
            plano = mk.to_plain(texto)
            assert "\\frac" not in plano and "{" not in plano
    assert esperado in _texto(nombre, segs)


def test_los_resumenes_son_tablas_y_no_cortan_el_nombre_del_tramo():
    tablas = [filas for tag, filas in _bajantes() if tag == "tabla"]
    assert tablas[0][0][0] == "Tramo" and tablas[0][1][0] == "Fachada norte"


def test_el_presupuesto_sale_solo_con_precios_cargados():
    assert "$" not in _texto("Conductales", _conductales())
    con = _texto("Conductales", _conductales({160: 168.0}))
    assert "Cómputo y presupuesto" in con and "1260" in con          # 7,5 m × 168 $/m


def test_los_datos_de_la_obra_encabezan_el_texto_y_la_pantalla():
    m = comun.memoria_de("Canal", _canal(), {"Obra": "Nave 2", "Comitente": "ACME"})
    assert "Nave 2" in motor.a_texto(m)[:300] and "Nave 2" in motor.a_html(m)[:900]
    assert "Comitente" not in _texto("Canal", _canal())              # sin datos cargados no se listan filas vacías


def test_word_lleva_subindices_y_separa_las_memorias(tmp_path):
    docx = pytest.importorskip("docx")
    ruta = tmp_path / "m.docx"
    motor.exportar_docx(comun.memoria_completa([("Canal", _canal()), ("Bajantes", _bajantes())]), str(ruta))
    doc = docx.Document(str(ruta))
    assert any(r.font.subscript and r.text for p in doc.paragraphs for r in p.runs)
    titulos = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert "Canal rectangular" in titulos and "Bajantes pluviales" in titulos
