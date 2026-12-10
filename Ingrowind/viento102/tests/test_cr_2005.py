"""Tests de C&R de Edificio según CIRSOC 102-2005 (Figs. 5A, 5B y 8, Art. 5.12.4) y su comparación con la 2025.

Los valores de referencia son los vértices de las curvas, leídos de las figuras del PDF 2005 (ampliadas)."""

import argparse

import pytest

from gui.ejecutar_edificio_cr import calcular_resultados_cr
from gui.ejecutar_edificio_cr_2005 import (
    calcular_comparacion_cr,
    calcular_resultados_cr_2005,
    generar_reporte_comparacion_cr,
    generar_reporte_cr_2005,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.edificio_cr.coeficientes_presion_cr import ZonaCubierta as Zc, ZonaPared as Zp
from viento102.edificio_cr_2005 import coeficientes as c
from viento102.edificio_cr_2005.comparador import FilaComparacionCR, comparar_cr
from viento102.edificio_sprfv_2005.constantes import ExposicionA05 as E
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_kz_2005, calcular_qz_2005


# --- Tabla 5, Caso 1 (componentes y revestimientos) -------------------------------------------------------------
@pytest.mark.parametrize("z,exp,esperado", [
    (3, E.A, 0.68), (10, E.A, 0.68), (30, E.A, 0.68), (40, E.A, 0.76), (3, E.B, 0.72), (10, E.B, 0.72), (12.5, E.B, 0.77),
    (20, E.B, 0.88), (3, E.C, 0.87), (10, E.C, 1.00), (3, E.D, 1.05), (150, E.D, 1.89),
])
def test_kz_caso_1_contra_tabla_5(z, exp, esperado):
    assert calcular_kz_2005(z, exp, caso=1) == pytest.approx(esperado, abs=0.006)


def test_kz_caso_1_distinto_del_caso_2_en_a_y_b():
    assert calcular_kz_2005(8, E.A, 1) == pytest.approx(0.68, abs=0.006) and calcular_kz_2005(8, E.A, 2) < 0.45
    assert calcular_kz_2005(8, E.C, 1) == calcular_kz_2005(8, E.C, 2)       # C y D: los dos casos coinciden
    with pytest.raises(ValueError):
        calcular_kz_2005(8, E.C, caso=3)


# --- Figura 5A: paredes ---------------------------------------------------------------------------------------------
def test_pared_vertices_fig_5a():
    g = c.gcp_pared_2005(Zp.ZONA_5, 1.0, 20)
    assert (g.positivo, g.negativo) == (1.0, -1.4)
    g = c.gcp_pared_2005(Zp.ZONA_4, 1.0, 20)
    assert (g.positivo, g.negativo) == (1.0, -1.1)
    for z in Zp:
        g = c.gcp_pared_2005(z, 50.0, 20)
        assert (g.positivo, g.negativo) == (pytest.approx(0.7), pytest.approx(-0.8))


def test_pared_reduccion_10_por_ciento_con_theta_menor_o_igual_10():
    plena, reducida = c.gcp_pared_2005(Zp.ZONA_5, 1.0, 20), c.gcp_pared_2005(Zp.ZONA_5, 1.0, 10)
    assert reducida.positivo == pytest.approx(0.9 * plena.positivo) and reducida.negativo == pytest.approx(0.9 * plena.negativo)


def test_pared_log_lineal_en_el_punto_medio():
    g = c.gcp_pared_2005(Zp.ZONA_5, 50 ** 0.5, 20)          # punto medio en log entre 1 y 50 m²
    assert g.negativo == pytest.approx((-1.4 + -0.8) / 2) and g.positivo == pytest.approx((1.0 + 0.7) / 2)


# --- Figura 5B: cubiertas -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("theta,zona,a1,a10", [
    (5, Zc.ZONA_1, -1.0, -0.9), (5, Zc.ZONA_2, -1.8, -1.1), (5, Zc.ZONA_3, -2.8, -1.1),
    (20, Zc.ZONA_1, -0.9, -0.8), (20, Zc.ZONA_2, -2.1, -1.4), (20, Zc.ZONA_3, -2.1, -1.4),
    (40, Zc.ZONA_1, -1.0, -0.8), (40, Zc.ZONA_2, -1.2, -1.0), (40, Zc.ZONA_3, -1.2, -1.0),
])
def test_cubierta_vertices_fig_5b(theta, zona, a1, a10):
    assert c.gcp_cubierta_2005(theta, zona, 1.0).negativo == pytest.approx(a1)
    assert c.gcp_cubierta_2005(theta, zona, 10.0).negativo == pytest.approx(a10)
    assert c.gcp_cubierta_2005(theta, zona, 500.0).negativo == pytest.approx(a10)       # constante pasado el último vértice
    assert c.gcp_cubierta_2005(theta, zona, 0.2).negativo == pytest.approx(a1)          # y antes del primero


@pytest.mark.parametrize("theta,a1,a10", [(5, 0.3, 0.2), (20, 0.5, 0.3), (40, 0.9, 0.8)])
def test_cubierta_positivo_comun_a_las_tres_zonas(theta, a1, a10):
    for z in (Zc.ZONA_1, Zc.ZONA_2, Zc.ZONA_3):
        assert c.gcp_cubierta_2005(theta, z, 1.0).positivo == pytest.approx(a1)
        assert c.gcp_cubierta_2005(theta, z, 10.0).positivo == pytest.approx(a10)


def test_limites_de_rango_de_theta():
    assert c.rango_theta(10) == "0-10" and c.rango_theta(10.01) == "10-30"
    assert c.rango_theta(30) == "10-30" and c.rango_theta(30.01) == "30-45" and c.rango_theta(45) == "30-45"
    with pytest.raises(ValueError):
        c.rango_theta(46)


def test_zona_1_prima_no_existe_en_2005():
    with pytest.raises(ValueError):
        c.gcp_cubierta_2005(5, Zc.ZONA_1_PRIMA, 5)


@pytest.mark.parametrize("theta,zona,a1,a10,a50", [
    (5, Zc.ZONA_1, -1.7, -1.6, -1.1), (5, Zc.ZONA_2, -1.7, -1.6, -1.1), (5, Zc.ZONA_3, -2.8, -0.8, -0.8),
    (20, Zc.ZONA_2, -2.2, -2.2, -2.2), (20, Zc.ZONA_3, -3.7, -2.5, -2.5),
    (40, Zc.ZONA_2, -2.0, -1.8, -1.8), (40, Zc.ZONA_3, -2.0, -1.8, -1.8),
])
def test_alero_vertices(theta, zona, a1, a10, a50):
    for area, esperado in ((1.0, a1), (10.0, a10), (50.0, a50)):
        g = c.gcp_alero_2005(theta, zona, area)
        assert g.negativo == pytest.approx(esperado) and g.positivo == 0.0


def test_alero_zona_1_solo_con_theta_bajo():
    assert Zc.ZONA_1 in c.zonas_alero(5) and Zc.ZONA_1 not in c.zonas_alero(20)
    with pytest.raises(ValueError):
        c.gcp_alero_2005(20, Zc.ZONA_1, 5)


def test_parapeto_trata_zona_3_como_2():
    assert c.zona_con_parapeto_2005(Zc.ZONA_3, 1.0, 5) == Zc.ZONA_2
    assert c.zona_con_parapeto_2005(Zc.ZONA_3, 0.9, 5) == Zc.ZONA_3
    assert c.zona_con_parapeto_2005(Zc.ZONA_3, 1.5, 15) == Zc.ZONA_3


# --- Figura 8: h > 20 m ---------------------------------------------------------------------------------------------
def test_fig_8_vertices():
    assert c.gcp_cubierta_h20_2005(Zc.ZONA_3, 1.0).negativo == pytest.approx(-3.2)
    assert c.gcp_cubierta_h20_2005(Zc.ZONA_3, 50.0).negativo == pytest.approx(-2.3)
    assert c.gcp_cubierta_h20_2005(Zc.ZONA_2, 1.0).negativo == pytest.approx(-2.3)
    assert c.gcp_cubierta_h20_2005(Zc.ZONA_2, 50.0).negativo == pytest.approx(-1.6)
    assert c.gcp_cubierta_h20_2005(Zc.ZONA_1, 50.0).negativo == pytest.approx(-0.9)
    # paredes: planas hasta 2 m² (a diferencia de las demás figuras, que quiebran en 1 m²)
    assert c.gcp_pared_h20_2005(Zp.ZONA_5, 1.0).negativo == pytest.approx(-1.8)
    assert c.gcp_pared_h20_2005(Zp.ZONA_5, 2.0).negativo == pytest.approx(-1.8)
    assert c.gcp_pared_h20_2005(Zp.ZONA_5, 50.0).negativo == pytest.approx(-1.0)
    assert c.gcp_pared_h20_2005(Zp.ZONA_4, 2.0).negativo == pytest.approx(-0.9)
    assert c.gcp_pared_h20_2005(Zp.ZONA_4, 50.0).negativo == pytest.approx(-0.7)
    assert c.gcp_pared_h20_2005(Zp.ZONA_4, 1.5).positivo == pytest.approx(0.9)
    assert c.gcp_pared_h20_2005(Zp.ZONA_4, 50.0).positivo == pytest.approx(0.6)


def test_distancia_a():
    assert c.distancia_a_2005(20, 8) == 2.0                    # 10 % de 20 m (0,4h = 3,2)
    assert c.distancia_a_2005(20, 3) == pytest.approx(1.2)     # 0,4h
    assert c.distancia_a_2005(5, 3) == 1.0                     # piso de 1 m
    assert c.distancia_a_2005(100, 40, parte=2) == 10.0        # Fig. 8: sin el término 0,4h
    assert c.distancia_a_2005(5, 40, parte=2) == 1.0


def test_presion_minima_2005_es_0_50():
    assert c.aplicar_presion_minima_2005(300) == 500 and c.aplicar_presion_minima_2005(-300) == -500
    assert c.aplicar_presion_minima_2005(-900) == -900 and c.aplicar_presion_minima_2005(0) == 500


# --- Pipeline -------------------------------------------------------------------------------------------------------
def _args(**kw):
    base = dict(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, v=45, exposicion="C", clasificacion="cerrado",
                kzt=1.0, altitud=0, area=5, forma="dos_aguas", categoria_riesgo=None, altura_abertura=None, voladizo=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_pipeline_parte_1_a_mano():
    r = calcular_resultados_cr_2005(_args())
    qh = calcular_qz_2005(8, 45, 1.0, 0.85, 1.0, E.C, caso=1)
    assert r.norma == "2005" and r.importancia == 1.0 and r.parte == 1 and r.qh == pytest.approx(qh)
    z4 = next(f for f in r.filas if (f.elemento, f.zona) == ("Pared", "Zona 4"))
    g = c.gcp_pared_2005(Zp.ZONA_4, 5, 15)
    assert z4.p_positiva == pytest.approx(qh * (g.positivo + 0.18))          # p = qh·[(GCp) − (GCpi)], GCpi = −0,18
    assert z4.p_negativa == pytest.approx(qh * (g.negativo - 0.18))
    assert len(r.tabla_areas) == 7 * len(r.filas)


def test_pipeline_aplica_el_piso_de_500():
    r = calcular_resultados_cr_2005(_args(v=20))
    assert all(abs(f.p_positiva_dis) >= 500 and abs(f.p_negativa_dis) >= 500 for f in r.filas)


def test_pipeline_alero_solo_si_se_pide():
    assert not any(f.elemento == "Alero" for f in calcular_resultados_cr_2005(_args()).filas)
    filas = calcular_resultados_cr_2005(_args(voladizo=True)).filas
    assert {f.zona for f in filas if f.elemento == "Alero"} == {"Zona 2", "Zona 3"}     # θ = 15°: sin zona 1


def test_pipeline_importancia_y_exposicion_a():
    base = calcular_resultados_cr_2005(_args()).qh
    assert calcular_resultados_cr_2005(_args(categoria_riesgo="III")).qh == pytest.approx(1.15 * base)
    a = calcular_resultados_cr_2005(_args(exposicion="A"))                  # Caso 1: z no baja de 30 m → Kz = 0,68
    assert a.qh == pytest.approx(0.613 * 0.676 * 0.85 * 45 ** 2, rel=0.01)


def test_pipeline_parte_2_h_mayor_20():
    r = calcular_resultados_cr_2005(_args(altura=30, theta=5))
    assert r.parte == 2 and r.figura_cubierta == "Fig. 8"
    qh = calcular_qz_2005(30, 45, 1.0, 0.85, 1.0, E.C, caso=1)
    z3 = next(f for f in r.filas if (f.elemento, f.zona) == ("Cubierta", "Zona 3"))
    assert z3.gcp_negativo == pytest.approx(-2.83, abs=0.01)                  # log-lineal a 5 m² entre 1 y 50 m²
    assert z3.p_negativa == pytest.approx(qh * z3.gcp_negativo - qh * 0.18)
    z5 = next(f for f in r.filas if (f.elemento, f.zona) == ("Pared", "Zona 5"))
    assert z5.q == pytest.approx(qh)                                           # sin z del punto: qz(h) = qh


def test_pipeline_parte_2_otras_pendientes_usan_fig_5b():
    r = calcular_resultados_cr_2005(_args(altura=30, theta=20))
    assert "Fig. 5B" in r.figura_cubierta and "Nota 6" in r.figura_cubierta


@pytest.mark.parametrize("kw,fragmento", [
    (dict(forma="cupula"), "no está disponible"), (dict(theta=50), "45°"), (dict(forma="cuatro_aguas", theta=35), "cuatro aguas"),
    (dict(area=0), "mayor que cero"), (dict(kzt=9), "Kzt"), (dict(exposicion="E"), "inválida"),
])
def test_pipeline_errores(kw, fragmento):
    with pytest.raises(ErrorEntrada, match=fragmento):
        calcular_resultados_cr_2005(_args(**kw))


def test_reportes():
    assert "CIRSOC 102-2005" in generar_reporte_cr_2005(_args()) and "Fig. 5A" in generar_reporte_cr_2005(_args())
    assert "COMPARACIÓN C&R" in generar_reporte_comparacion_cr(_args(voladizo=True))


# --- Comparación ----------------------------------------------------------------------------------------------------
def test_comparacion_paredes_iguales_y_cubierta_distinta_con_theta_bajo():
    r05, r25, filas = calcular_comparacion_cr(_args(theta=5))
    por = {(f.elemento, f.zona): f for f in filas}
    pared = por[("Pared", "Zona 4")]
    assert pared.gcp_neg_2005 == pytest.approx(pared.gcp_neg_2025)            # paredes idénticas en ambas ediciones
    cub = por[("Cubierta", "Zona 3")]
    assert cub.gcp_neg_2005 == pytest.approx(-1.61, abs=0.01) and cub.gcp_neg_2025 < cub.gcp_neg_2005   # 2025 más exigente
    assert cub.variacion_neg_pct > 0
    assert cub.p_pos_2005 == 500 and cub.p_pos_2025 == 800                    # pisos distintos


def test_comparacion_marca_filas_exclusivas():
    _, _, filas = calcular_comparacion_cr(_args(voladizo=True))
    alero = [f for f in filas if f.elemento == "Alero"]
    assert alero and all(f.p_neg_2025 is None and f.variacion_neg_pct is None for f in alero)


def test_comparacion_exposicion_a_contra_b():
    _, r25, _ = calcular_comparacion_cr(_args(exposicion="A"))
    assert r25.exposicion.value == "B" and any("exposición A" in x for x in r25.avisos)


def test_variacion_signos():
    f = FilaComparacionCR("X", "1", 0, 0, 0, 0, None, -1000.0, None, -1250.0)
    assert f.variacion_neg_pct == pytest.approx(25.0)                          # más succión en la 2025 = «+»
    assert FilaComparacionCR("X", "1", 0, 0, 0, 0, None, -100.0, None, 100.0).variacion_neg_pct == pytest.approx(200.0)
    assert comparar_cr([], []) == []
    assert calcular_resultados_cr(argparse.Namespace(**{**vars(_args()), "exposicion": "C"})).parte == 1


# --- Otras formas de cubierta: Figs. 5C, 6, 7A y 7B ------------------------------------------------------------------
from viento102.edificio_cr_2005 import otras_formas as of  # noqa: E402


@pytest.mark.parametrize("theta,zona,a1,a10", [
    (20, "1", -1.6, -1.4), (20, "2", -2.2, -1.7), (20, "3", -2.7, -1.7),
    (40, "1", -2.0, -1.1), (40, "2", -2.5, -1.7), (40, "3", -2.6, -1.7),
])
def test_fig_6_vertices(theta, zona, a1, a10):
    assert of.gcp_forma_2005("dos_aguas_multiple", theta, zona, 1.0).negativo == pytest.approx(a1)
    assert of.gcp_forma_2005("dos_aguas_multiple", theta, zona, 10.0).negativo == pytest.approx(a10)
    assert of.gcp_forma_2005("dos_aguas_multiple", 20, "1", 1.0).positivo == pytest.approx(0.6)
    assert of.gcp_forma_2005("dos_aguas_multiple", 40, "1", 10.0).positivo == pytest.approx(0.8)


@pytest.mark.parametrize("theta,zona,a1,a10", [
    (7, "1", -1.1, -1.1), (7, "2", -1.3, -1.2), (7, "2'", -1.6, -1.5), (7, "3", -1.8, -1.2), (7, "3'", -2.6, -1.6),
    (20, "1", -1.3, -1.1), (20, "2", -1.6, -1.2), (20, "3", -2.9, -2.0),
])
def test_fig_7a_vertices(theta, zona, a1, a10):
    assert of.gcp_forma_2005("vertiente_unica", theta, zona, 1.0).negativo == pytest.approx(a1)
    assert of.gcp_forma_2005("vertiente_unica", theta, zona, 10.0).negativo == pytest.approx(a10)


def test_fig_7a_zonas_y_theta_bajo():
    assert of.zonas_forma("vertiente_unica", 7)[0] == ["1", "2", "2'", "3", "3'"]
    assert of.zonas_forma("vertiente_unica", 20)[0] == ["1", "2", "3"]
    assert of.gcp_forma_2005("vertiente_unica", 2, "3", 1.0) == c.gcp_cubierta_2005(2, Zc.ZONA_3, 1.0)       # Nota 5: Fig. 5B
    with pytest.raises(ValueError):
        of.gcp_forma_2005("vertiente_unica", 20, "3'", 1.0)
    with pytest.raises(ValueError):
        of.zonas_forma("vertiente_unica", 35)


def test_fig_7b_diente_de_sierra():
    g = lambda z, ar, a=True: of.gcp_forma_2005("diente_sierra", 20, z, ar, a)  # noqa: E731
    assert g("3", 1.0).negativo == pytest.approx(-4.1) and g("3", 10.0).negativo == pytest.approx(-3.7)
    assert g("3", 50.0).negativo == pytest.approx(-2.1)
    assert g("3", 1.0, False).negativo == pytest.approx(-2.6) and g("3", 50.0, False).negativo == pytest.approx(-1.9)
    assert g("2", 1.0).negativo == pytest.approx(-3.2) and g("2", 50.0).negativo == pytest.approx(-1.6)
    assert g("1", 1.0).negativo == pytest.approx(-2.2) and g("1", 50.0).negativo == pytest.approx(-1.1)
    assert (g("1", 1.0).positivo, g("2", 1.0).positivo, g("3", 1.0).positivo) == (0.7, 1.1, 0.8)
    assert g("1", 50.0).positivo == pytest.approx(0.4) and g("2", 10.0).positivo == pytest.approx(0.8)
    assert of.gcp_forma_2005("diente_sierra", 8, "3", 1.0) == c.gcp_cubierta_2005(8, Zc.ZONA_3, 1.0)       # Nota 5


def test_fig_5c_interseccion_y_franja_b():
    g = of.gcp_escalonada_interseccion_2005("3", 1.0, 5)
    assert g.negativo == pytest.approx(c.gcp_cubierta_2005(5, Zc.ZONA_2, 1.0).negativo)             # zona 3 como 2
    assert of.gcp_escalonada_interseccion_2005("2", 1.0, 5).negativo == pytest.approx(c.gcp_cubierta_2005(5, Zc.ZONA_1, 1.0).negativo)
    assert g.positivo == pytest.approx(c.gcp_pared_2005(Zp.ZONA_4, 1.0, 5).positivo)
    assert of.ancho_franja_b(10) == 15 and of.ancho_franja_b(25) == 30
    with pytest.raises(ValueError):
        of.ancho_franja_b(2)


def test_pipeline_otras_formas():
    for forma, theta, n in (("vertiente_unica", 7, 5), ("vertiente_unica", 20, 3), ("dos_aguas_multiple", 20, 3),
                            ("diente_sierra", 20, 3), ("escalonada", 5, 5)):
        r = calcular_resultados_cr_2005(_args(forma=forma, theta=theta, modulo_menor_dim=10, escalon_h1=4))
        assert len([f for f in r.filas if f.elemento == "Cubierta"]) == n, forma
    r = calcular_resultados_cr_2005(_args(forma="escalonada", theta=5, escalon_h1=10))
    assert any("b = min(1,5·h1, 30 m) = 15 m" in x for x in r.avisos)
    m = calcular_resultados_cr_2005(_args(forma="diente_sierra", theta=20, modulo_menor_dim=100, altura=8))
    assert m.a == pytest.approx(c.distancia_a_2005(100, 8))
    s_a = calcular_resultados_cr_2005(_args(forma="diente_sierra", theta=20, modulo_sierra="A"))
    s_b = calcular_resultados_cr_2005(_args(forma="diente_sierra", theta=20, modulo_sierra="BCD"))
    z3 = lambda r: next(f for f in r.filas if f.zona == "Zona 3").gcp_negativo  # noqa: E731
    assert z3(s_a) < z3(s_b)


@pytest.mark.parametrize("kw,frag", [(dict(forma="escalonada", theta=15), "fuera del rango"), (dict(forma="vertiente_unica", theta=35), "fuera del rango"),
                                     (dict(forma="vertiente_unica", altura=30), "h > 20"), (dict(forma="escalonada", theta=5, escalon_h1=2), "h1"),
                                     (dict(forma="abovedada"), "no está disponible")])
def test_pipeline_otras_formas_errores(kw, frag):
    with pytest.raises(ErrorEntrada, match=frag):
        calcular_resultados_cr_2005(_args(**kw))


def test_procedimiento_alternativo_20_a_30():
    base = dict(altura=25, cumbrera=40, normal_cumbrera=30, theta=15)
    r = calcular_resultados_cr_2005(_args(proc_alternativo=True, **base))
    assert r.parte == 1 and any("Art. 5.12.4.3" in x for x in r.avisos) and "Fig. 5B" in r.figura_cubierta
    assert calcular_resultados_cr_2005(_args(**base)).parte == 2
    r_vu = calcular_resultados_cr_2005(_args(proc_alternativo=True, forma="vertiente_unica", **{**base, "theta": 7}))
    assert len([f for f in r_vu.filas if f.elemento == "Cubierta"]) == 5
    for kw, frag in ((dict(altura=35), "20 m < h < 30"), (dict(altura=25, normal_cumbrera=20), "altura/ancho"), (dict(altura=10), "20 m < h < 30")):
        with pytest.raises(ErrorEntrada, match=frag):
            calcular_resultados_cr_2005(_args(proc_alternativo=True, **kw))
