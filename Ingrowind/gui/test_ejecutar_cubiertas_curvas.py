"""Tests del runner de cubiertas curvas (abovedadas y cúpulas), sin UI."""

import argparse

import pytest

from gui.ejecutar_cubiertas_curvas import ErrorEntrada, calcular_resultados_curvas, generar_reporte_curvas


def _args(**kw) -> argparse.Namespace:
    base = dict(modo="abovedada", luz=20.0, flecha=4.0, altura_base=6.0, longitud=None, v=45.0, exposicion="C",
                clasificacion="cerrado", kzt=1.0, altitud=0.0, altura_abertura=None, g=None, categoria_riesgo="II")
    base.update(kw)
    return argparse.Namespace(**base)


def test_abovedada_q_a_altura_media_y_presiones():
    r = calcular_resultados_curvas(_args())
    assert r.h_q == pytest.approx(8.0)                    # 6 + 4/2
    assert r.relacion == pytest.approx(0.2)
    g = r.g
    for fila in r.filas:                                  # p = q·G·Cp ∓ qi·GCpi con qi = q (cerrado)
        assert fila.p_gcpi_pos == pytest.approx(r.q * g * fila.cp - r.q * 0.18)
        assert fila.p_gcpi_neg == pytest.approx(r.q * g * fila.cp + r.q * 0.18)
    grupos = {f.grupo for f in r.filas}
    assert grupos == {"Viento normal a la cumbrera", "Viento paralelo a la cumbrera"}
    zona1 = next(f for f in r.filas if f.zona.startswith("I (barlovento)"))
    assert zona1.cp == pytest.approx(-1.65 + 4.5 * 0.2)


def test_abovedada_longitud_corta_las_franjas_paralelas():
    r = calcular_resultados_curvas(_args(longitud=8.0))
    par = [f for f in r.filas if f.grupo.startswith("Viento paralelo")]
    assert len(par) == 2                                   # B/2 = 10 > 8: no hay zona 3


def test_cupula_q_en_la_parte_superior_y_casos():
    r = calcular_resultados_curvas(_args(modo="cupula", luz=20.0, flecha=4.0, altura_base=0.0))
    assert r.h_q == pytest.approx(4.0)                     # hD + f
    assert r.relacion == pytest.approx(0.2) and r.hd_d == 0.0
    assert {f.grupo for f in r.filas} == {"Caso A — barlovento", "Caso A — sotavento",
                                          "Caso B — barlovento", "Caso B — sotavento"}
    a0 = next(f for f in r.filas if f.grupo == "Caso B — barlovento" and f.zona.startswith("θ = 25°"))
    a_base = next(f for f in r.filas if f.grupo == "Caso B — barlovento" and f.zona.startswith("θ = 0°"))
    assert a0.cp == pytest.approx(a_base.cp)               # Caso B: constante hasta 25°


def test_reporte_contiene_secciones():
    for modo in ("abovedada", "cupula"):
        t = generar_reporte_curvas(_args(modo=modo))
        assert "MEMORIA DE CÁLCULO" in t and "Ec. 2.4-1" in t and "Observaciones" in t


@pytest.mark.parametrize("kw", [
    dict(luz=0.0), dict(flecha=-1.0), dict(altura_base=-2.0), dict(modo="x"), dict(flecha=15.0),           # r = 0,75 > 0,5
    dict(modo="cupula", flecha=0.5),                                                                         # f/D = 0,025
    dict(luz=float("nan")), dict(longitud=-3.0), dict(v=float("nan")), dict(clasificacion="x"),
    dict(clasificacion="parcialmente_cerrado"),                                                              # falta la abertura
])
def test_entradas_invalidas_levantan_error_entrada(kw):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_curvas(_args(**kw))


def test_parcialmente_cerrado_usa_qz_de_la_abertura_en_gcpi_positivo():
    r = calcular_resultados_curvas(_args(clasificacion="parcialmente_cerrado", altura_abertura=3.0))
    f = r.filas[0]
    assert f.p_gcpi_neg == pytest.approx(r.q * r.g * f.cp + r.q * 0.55)
    assert f.p_gcpi_pos != pytest.approx(r.q * r.g * f.cp - r.q * 0.55)   # qi = qz(3 m) ≠ q
