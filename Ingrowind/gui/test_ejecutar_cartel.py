"""Tests del runner de carteles libres llenos (sin UI)."""

import argparse

import pytest

from gui.ejecutar_cartel import ErrorEntrada, calcular_resultados_cartel, generar_reporte_cartel


def _args(**kw) -> argparse.Namespace:
    base = dict(ancho=12, alto=3, altura=8, v=45, exposicion="C", kzt=1.0, altitud=0, g=None,
                solidez=None, espesor=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_fuerza_es_qh_g_cf_area():
    r = calcular_resultados_cartel(_args())
    assert r.fuerza_ab_n == pytest.approx(r.qh * r.g * r.cf_diseno * 36.0)
    assert (r.s_h, r.b_s) == (pytest.approx(3 / 8), 4.0)
    assert r.excentricidad_m == pytest.approx(2.4)


def test_cf_en_nodo_de_la_tabla():
    # s/h = 0,5 y B/s = 2 -> 1,70 (fila 0,5, columna 2,0 de la Fig. 4.4-1)
    r = calcular_resultados_cartel(_args(ancho=4, alto=2, altura=4))
    assert r.cf_tabla == pytest.approx(1.70)


def test_caso_c_solo_si_b_s_mayor_igual_2():
    assert calcular_resultados_cartel(_args(ancho=4)).caso_c == []        # B/s = 1,33
    r = calcular_resultados_cartel(_args(ancho=12))
    assert r.caso_c_obligatorio and [f.region for f in r.caso_c] == ["0-s", "s-2s", "2s-3s", "3s-10s"]
    assert sum(f.area_m2 for f in r.caso_c) == pytest.approx(r.area_m2)    # las franjas cubren todo el cartel


def test_caso_c_tabla_alta_y_franjas_finas():
    r = calcular_resultados_cartel(_args(ancho=60))                        # B/s = 20
    assert [f.region for f in r.caso_c][-1] == ">10s"
    assert sum(f.area_m2 for f in r.caso_c) == pytest.approx(180.0)


def test_caso_c_no_definido_entre_10_y_13():
    r = calcular_resultados_cartel(_args(ancho=36))                        # B/s = 12
    assert r.caso_c == [] and "no definido" in r.caso_c_nota
    assert r.fuerza_ab_n > 0                                              # A/B igual se calcula


def test_nota_3_reduce_caso_c_con_s_h_mayor_08():
    r = calcular_resultados_cartel(_args(ancho=25, alto=7.5, altura=8))    # s/h = 0,9375
    assert r.factor_nota_3 == pytest.approx(1.8 - 7.5 / 8)
    base = calcular_resultados_cartel(_args(ancho=25, alto=3, altura=8))
    assert base.factor_nota_3 == 1.0


def test_porosidad_y_caras_cerradas_reducen_cf():
    base = calcular_resultados_cartel(_args())
    poro = calcular_resultados_cartel(_args(solidez=0.8))
    assert poro.factor_porosidad == pytest.approx(1 - 0.2 ** 1.5) and poro.cf_diseno < base.cf_tabla
    caras = calcular_resultados_cartel(_args(espesor=0.6))                  # Rmin = 0,2 ; Rmax = 0,05
    assert caras.factor_caras == pytest.approx(1 - 0.133 * 0.2)
    assert caras.excentricidad_alternativa and caras.excentricidad_m == pytest.approx((0.2 - 0.25 * 0.05) * 12)


def test_caras_cerradas_fuera_de_rango_avisa_y_no_reduce():
    r = calcular_resultados_cartel(_args(espesor=5.0))                      # Rmin = 1,67
    assert r.factor_caras == 1.0 and not r.excentricidad_alternativa and len(r.avisos) == 2


@pytest.mark.parametrize("cambios", [
    dict(alto=10, altura=8), dict(ancho=0), dict(exposicion="Z"), dict(solidez=0.5), dict(espesor=-1),
])
def test_entradas_invalidas(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cartel(_args(**cambios))


def test_reporte():
    t = generar_reporte_cartel(_args())
    for x in ("Ec. 4.4-1", "Caso A", "Caso B", "Caso C", "Art. 4.4.2", "Fig. 4.4-1"):
        assert x in t


@pytest.mark.parametrize("ancho", [12.5, 17.5])
def test_caso_c_cubre_todo_el_ancho_con_b_s_no_entero(ancho):
    # B/s = 2,5 y 3,5: la última franja cae en una celda sombreada; antes se descartaba y ese tramo quedaba sin carga.
    r = calcular_resultados_cartel(_args(ancho=ancho, alto=5, altura=10))
    assert r.caso_c[-1].x_hasta_m == pytest.approx(ancho)
    assert sum(f.x_hasta_m - f.x_desde_m for f in r.caso_c) == pytest.approx(ancho)
    assert any("celda sombreada" in a for a in r.avisos)


def test_caso_c_franja_parcial_usa_cf_de_la_columna_siguiente():
    r = calcular_resultados_cartel(_args(ancho=12.5, alto=5, altura=10))
    assert r.caso_c[-1].region == "2s-3s"
    assert r.caso_c[-1].cf == pytest.approx(1.15)       # Fig. 4.4-1, B/s = 3, franja 2s-3s
