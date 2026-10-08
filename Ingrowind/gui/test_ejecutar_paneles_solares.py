"""Runner de paneles solares (Arts. 4.5.3, 4.5.4 y 4.5.5). Valores esperados recalculados a mano con
las fórmulas del reglamento y los puntos de las figuras transcriptos en el núcleo."""

from __future__ import annotations

import argparse

import pytest

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_paneles_solares import (
    AVISO_ESTATICO,
    calcular_paneles,
    condiciones_terreno,
    generar_reporte_paneles,
    parsear_areas,
)
from viento102.paneles_solares import terreno_inclinacion_fija as tf


def _args(modo, **kw) -> argparse.Namespace:
    base = dict(modo=modo, h=10.0, v=45.0, exposicion="C", kzt=1.0, altitud=0.0, areas=[1.0, 10.0],
                omega=0.0, d0=6.0, d1=None, d2=None, dentro_1_5_lp=True, WL=40.0, WS=20.0, Lp=2.0,
                hpt=0.5, h2=0.6, theta_techo=3.0, forma_cubierta="dos_aguas", con_voladizo=False,
                Lc=3.0, Wg=30.0, S=7.0, Sp=0.03, SL=0.5, ST=10.0, filas=4)
    base.update(kw)
    return argparse.Namespace(**base)


def _fila(r, grupo, area):
    return next(f for f in r.filas if f.grupo == grupo and f.area_m2 == area)


def test_parsear_areas():
    assert parsear_areas("10, 1; 5 5") == [1.0, 5.0, 10.0]
    for malo in ("", "a", "0", "-3"):
        with pytest.raises(ErrorEntrada):
            parsear_areas(malo)


# ------------------------------------------------------------ Art. 4.5.3 (techo inclinado)
def test_techo_inclinado_formula_a_mano():
    # Lb = mín(0,4·√(10·40); 10; 20) = 8 m -> A = 0,064 m² da An = 1 -> (GCrn)nom zona 1 = 1,5.
    r = calcular_paneles(_args("techo_inclinado", areas=[0.064], omega=0.0))
    f = _fila(r, "Zona 1", 0.064).valores
    assert f["an"] == pytest.approx(1.0) and f["nom"] == pytest.approx(1.5)
    gp, gc = min(1.2, 0.9 + 0.5 / 10), 0.8
    assert f["gcrn_pos"] == pytest.approx(gp * gc * 1.5)
    assert f["gcrn_neg"] == pytest.approx(-gp * gc * 1.5 * 1.5)          # γE = 1,5, panel expuesto
    assert f["p_neg"] == pytest.approx(r.qh * f["gcrn_neg"])


def test_techo_inclinado_sin_exposicion_no_aplica_gamma_e():
    r = calcular_paneles(_args("techo_inclinado", areas=[0.064], dentro_1_5_lp=False))
    f = _fila(r, "Zona 1", 0.064).valores
    assert f["gcrn_neg"] == pytest.approx(-f["gcrn_pos"])


def test_techo_inclinado_panel_cerca_del_borde_no_es_expuesto():
    r = calcular_paneles(_args("techo_inclinado", areas=[0.064], d0=4.0))     # d0 ≤ 0,5·h
    f = _fila(r, "Zona 1", 0.064).valores
    assert f["gcrn_neg"] == pytest.approx(-f["gcrn_pos"])


def test_techo_inclinado_las_tres_zonas_y_el_peso_de_la_zona_3():
    r = calcular_paneles(_args("techo_inclinado"))
    assert [f.grupo for f in r.filas if f.area_m2 == 1.0] == ["Zona 1", "Zona 2", "Zona 3"]
    assert _fila(r, "Zona 3", 1.0).valores["nom"] > _fila(r, "Zona 1", 1.0).valores["nom"]


def test_techo_inclinado_interpola_en_omega():
    a = calcular_paneles(_args("techo_inclinado", omega=5.0))
    b = calcular_paneles(_args("techo_inclinado", omega=15.0))
    m = calcular_paneles(_args("techo_inclinado", omega=10.0))
    na, nb, nm = (_fila(x, "Zona 2", 1.0).valores["nom"] for x in (a, b, m))
    assert nm == pytest.approx((na + nb) / 2)


def test_techo_inclinado_avisos_de_campo_de_aplicacion():
    r = calcular_paneles(_args("techo_inclinado", Lp=2.5, h2=1.4))
    assert any("2,10" in a for a in r.avisos) and any("1,25" in a for a in r.avisos)
    assert calcular_paneles(_args("techo_inclinado")).avisos == ()


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(omega=40.0), "35°"), (dict(theta_techo=10.0), "7°"), (dict(Lp=0.0), "Lp"),
    (dict(d0=None), "d0"), (dict(h=0.0), "altura"), (dict(exposicion="Z"), "exposición"),
    (dict(areas=[]), "área"),
])
def test_techo_inclinado_errores(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_paneles(_args("techo_inclinado", **cambio))


# --------------------------------------------------------------- Art. 4.5.4 (paralelo)
def test_techo_paralelo_formula_a_mano():
    r = calcular_paneles(_args("techo_paralelo", omega=1.0, h2=0.2, areas=[1.0, 10.0]))
    f = _fila(r, "Cubierta — zona 1", 1.0).valores                     # Fig. 5.3-2A: GCp (+0,3; −1,7)
    assert (f["gcp_pos"], f["gcp_neg"]) == (0.3, -1.7) and f["ga"] == pytest.approx(0.8)
    assert f["p_pos"] == pytest.approx(r.qh * 0.3 * 1.0 * 0.8)
    assert f["p_neg"] == pytest.approx(r.qh * -1.7 * 1.5 * 0.8)         # E = 1,5 (expuesto)
    assert _fila(r, "Cubierta — zona 1", 10.0).valores["ga"] == pytest.approx(0.4)


def test_techo_paralelo_umbral_de_exposicion_es_1_25_m():
    expuesto = calcular_paneles(_args("techo_paralelo", omega=1.0, h2=0.2, d1=2.0))
    no = calcular_paneles(_args("techo_paralelo", omega=1.0, h2=0.2, d1=1.0, d2=1.0))
    assert _fila(expuesto, "Cubierta — zona 1", 1.0).valores["e_neg"] == 1.5
    assert _fila(no, "Cubierta — zona 1", 1.0).valores["e_neg"] == 1.0


def test_techo_paralelo_usa_la_figura_segun_forma_y_pendiente():
    r = calcular_paneles(_args("techo_paralelo", omega=1.0, h2=0.2, theta_techo=15.0))
    assert "5.3-2B" in r.parametros[0][0]
    assert [f.grupo for f in r.filas if f.area_m2 == 1.0] == [
        "Cubierta — zona 1", "Cubierta — zona 2", "Cubierta — zona 3"]


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(h=25.0), "Parte 2"), (dict(h2=0.5), "0,25"), (dict(omega=5.0), "paralelo"),
    (dict(theta_techo=50.0), "45°"), (dict(forma_cubierta="x"), "cubierta"),
])
def test_techo_paralelo_errores(cambio, mensaje):
    base = dict(omega=1.0, h2=0.2)
    base.update(cambio)
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_paneles(_args("techo_paralelo", **base))


# ------------------------------------------------------------------ Art. 4.5.5 (terreno)
def test_terreno_formula_a_mano_y_zonas():
    r = calcular_paneles(_args("terreno", h=1.8, omega=10.0, areas=[1.0, 10.0]))
    z2 = _fila(r, "Zona 2", 1.0).valores
    assert z2["gcgn"] == pytest.approx(3.75)                  # punto medio entre 2,5 (0-5°) y 5,0 (15°+)
    assert z2["fn"] == pytest.approx(r.qh * 3.75 * 1.0 / 1000)
    assert z2["mc"] == pytest.approx(r.qh * z2["gcgm"] * 1.0 * 3.0 / 1000)
    assert z2["fh_min"] == pytest.approx(0.1 * z2["fn"])
    assert [f.grupo for f in r.filas if f.area_m2 == 1.0] == ["Zona 1", "Zona 2"]
    assert any("dp = mín(4·Lc; 9 m) = 9.00 m" in t for t, _ in r.parametros)


def test_terreno_siempre_avisa_que_es_solo_estatico():
    r = calcular_paneles(_args("terreno", h=1.8, omega=10.0))
    assert AVISO_ESTATICO in r.avisos and "SUBESTIMADOS" in generar_reporte_paneles(r)


def test_terreno_zona_2_en_todo_el_conjunto_por_compacidad_o_kzt():
    compacto = calcular_paneles(_args("terreno", h=1.8, omega=10.0, S=13.0))     # Lc/S = 0,23
    assert {f.grupo for f in compacto.filas} == {"Zona 2"}
    assert any("Art. 4.5.5.2" in c for _, c in compacto.parametros)
    topo = calcular_paneles(_args("terreno", h=1.8, omega=10.0, kzt=1.2))
    assert {f.grupo for f in topo.filas} == {"Zona 2"}


def test_terreno_condiciones_coinciden_con_es_aplicable():
    lims = tf.LimitesAplicabilidadPanelTerreno(lc=3.0, wg=30.0, omega=10.0, h=1.8, s=7.0, sp=0.03,
                                               s_l=0.5, s_t=10.0, numero_filas=4)
    assert all(ok for _, ok in condiciones_terreno(lims)) and tf.es_aplicable(lims)
    import dataclasses
    for campo, malo in (("lc", 5.0), ("wg", 10.0), ("omega", 70.0), ("h", 0.5), ("s", 2.0),
                        ("sp", 0.1), ("s_l", 2.0), ("s_t", 30.0), ("numero_filas", 2)):
        l2 = dataclasses.replace(lims, **{campo: malo})
        assert tf.es_aplicable(l2) == all(ok for _, ok in condiciones_terreno(l2)), campo


def test_terreno_fuera_del_art_4_5_5_1_se_rechaza_con_la_condicion_que_falla():
    with pytest.raises(ErrorEntrada, match="Al menos 3 filas"):
        calcular_paneles(_args("terreno", h=1.8, omega=10.0, filas=2))
    with pytest.raises(ErrorEntrada, match="Wg/Lc"):
        calcular_paneles(_args("terreno", h=1.8, omega=10.0, Wg=10.0))


def test_modo_invalido():
    with pytest.raises(ErrorEntrada, match="Modalidad"):
        calcular_paneles(_args("x"))


@pytest.mark.parametrize("modo,extra,citas", [
    ("techo_inclinado", {}, ("Ec. 4.5-5", "Fig. 4.5-7", "Zona 3")),
    ("techo_paralelo", dict(omega=1.0, h2=0.2), ("Ec. 4.5-7", "Fig. 4.5-8", "Cubierta — zona 2")),
    ("terreno", dict(h=1.8, omega=10.0), ("Ecs. 4.5-8", "✔", "Fig. 4.5-10")),
])
def test_reportes(modo, extra, citas):
    texto = generar_reporte_paneles(calcular_paneles(_args(modo, **extra)))
    assert "MEMORIA DE CÁLCULO" in texto
    for c in citas:
        assert c in texto
