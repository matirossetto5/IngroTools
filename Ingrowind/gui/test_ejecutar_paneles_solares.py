"""Tests del runner de paneles solares (sin UI)."""

import argparse

import pytest

from gui.ejecutar_paneles_solares import (
    MODOS,
    ErrorEntrada,
    calcular_resultados_paneles,
    condiciones_fallidas,
    generar_reporte_paneles,
)
from viento102.paneles_solares import techo_bajo_perfil as tb
from viento102.paneles_solares import terreno_inclinacion_fija as tf

_VIENTO = dict(v=45, exposicion="C", kzt=1.0, altitud=0)


def _techo(**kw) -> argparse.Namespace:
    base = dict(modo="techo_inclinado", area=2.0, altura=10, omega=10, theta_techo=3, altura_panel_h2=0.8, cuerda=2.0,
                h1=0.5, parapeto=0.5, wl=40, ws=20, d0=3, d1=None, d2=None, cerca_del_borde=True, forma="dos_aguas",
                voladizo=False, zona_1_prima=False, **_VIENTO)
    base.update(kw)
    return argparse.Namespace(**base)


def _terreno(**kw) -> argparse.Namespace:
    base = dict(modo="terreno", area=2.0, lc=2.5, wg=30, omega=25, h_conjunto=1.5, s_filas=6, sp=0.02, s_l=0.3, s_t=6,
                numero_filas=5, frecuencia=None, altura=None, **_VIENTO)
    base.update(kw)
    return argparse.Namespace(**base)


# ------------------------------------------------------------------ Art. 4.5.3
def test_techo_inclinado_aplica_ec_4_5_6_y_4_5_5():
    r = calcular_resultados_paneles(_techo())
    an = tb.area_viento_normalizada(2.0, 10, 40, 20)
    nom = tb.gcrn_nom(tb.ZonaPanelTecho.ZONA_2, an, 10)
    z2 = next(f for f in r.filas if f.zona == "Zona 2")
    gp, gc = 0.9 + 0.5 / 10, 0.8
    assert z2.coef_positivo == pytest.approx(gp * gc * nom)
    assert z2.p_negativa == pytest.approx(-r.qh * gp * gc * nom)         # no expuesto: γE = 1


def test_gamma_e_solo_levantamiento_y_solo_si_cumple_los_dos_criterios():
    # d0 > 0,5h y d1/d2 indefinidos (fila simple) -> expuesto; además cerca del borde -> γE = 1,5
    exp = calcular_resultados_paneles(_techo(d0=6))
    assert exp.expuesto and exp.factores["γE (levantamiento)"] == 1.5
    z = exp.filas[0]
    assert abs(z.coef_negativo) == pytest.approx(1.5 * z.coef_positivo)
    lejos = calcular_resultados_paneles(_techo(d0=6, cerca_del_borde=False))
    assert not lejos.expuesto and any("1,5·Lp" in x for x in lejos.avisos)


@pytest.mark.parametrize("cambios", [
    dict(theta_techo=10), dict(altura_panel_h2=2), dict(cuerda=3), dict(omega=40), dict(h1=1.0), dict(wl=10, ws=20),
    dict(area=0), dict(altura=0),
])
def test_techo_inclinado_fuera_de_campo_de_aplicacion(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_paneles(_techo(**cambios))


# ------------------------------------------------------------------ Art. 4.5.4
def test_techo_paralelo_aplica_gamma_a_y_e():
    a = _techo(modo="techo_paralelo", omega=1, altura_panel_h2=0.15, theta_techo=15, d0=6)
    r = calcular_resultados_paneles(a)
    assert r.expuesto and r.factores["γa"] == pytest.approx(0.8 - 0.4 * 0.30103, abs=1e-3)       # log-lineal 1→10 m², A = 2
    f = r.filas[0]
    assert f.p_negativa == pytest.approx(r.qh * f.coef_negativo * 1.5 * r.factores["γa"])         # E = 1,5 solo en levantamiento
    assert f.p_positiva == pytest.approx(r.qh * f.coef_positivo * 1.0 * r.factores["γa"])
    assert len(r.filas) == 3


@pytest.mark.parametrize("cambios", [dict(omega=5), dict(altura_panel_h2=0.5), dict(altura=30), dict(theta_techo=50)])
def test_techo_paralelo_fuera_de_campo_de_aplicacion(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_paneles(_techo(**{"modo": "techo_paralelo", "omega": 1, "altura_panel_h2": 0.15, **cambios}))


# ------------------------------------------------------------------ Art. 4.5.5
def test_terreno_fuerza_y_momento_estaticos():
    r = calcular_resultados_paneles(_terreno())
    z2 = next(f for f in r.filas_terreno if f.zona == "Zona 2")
    assert z2.fn_n == pytest.approx(r.qh * tf.gcgn_estatico(tf.ZonaPanelTerreno.ZONA_2, 2.0, 25) * 2.0)
    assert z2.mc_nm == pytest.approx(r.qh * tf.gcgm_estatico(tf.ZonaPanelTerreno.ZONA_2, 2.0, 25) * 2.0 * 2.5)
    assert z2.fh_min_n == pytest.approx(0.1 * z2.fn_n)                                              # Art. 4.5.5.3
    assert r.dp == 9.0 and any("ESTÁTICO" in x for x in r.avisos)


def test_terreno_zona_2_en_todo_y_frecuencia_reducida():
    r = calcular_resultados_paneles(_terreno(s_filas=11, s_t=11, frecuencia=3.0))                  # Lc/S = 0,227
    assert r.zona_2_en_todo and r.ns == pytest.approx(3.0 * 2.5 / 45)
    assert not calcular_resultados_paneles(_terreno()).zona_2_en_todo


@pytest.mark.parametrize("cambios,fragmento", [
    (dict(lc=5.0), "Lc"), (dict(wg=10), "Wg/Lc"), (dict(omega=70), "ω"), (dict(h_conjunto=3.0), "h/Lc"),
    (dict(s_filas=3), "Lc/S"), (dict(sp=0.1), "Sp"), (dict(s_l=1.0), "SL"), (dict(s_t=20), "ST"),
    (dict(numero_filas=2), "3 filas"),
])
def test_terreno_cada_condicion_del_art_4_5_5_1_se_detecta(cambios, fragmento):
    with pytest.raises(ErrorEntrada) as exc:
        calcular_resultados_paneles(_terreno(**cambios))
    assert fragmento in str(exc.value)


def test_condiciones_fallidas_coincide_con_es_aplicable():
    ok = tf.LimitesAplicabilidadPanelTerreno(2.5, 30, 25, 1.5, 6, 0.02, 0.3, 6, 5)
    assert tf.es_aplicable(ok) and condiciones_fallidas(ok) == []
    malo = tf.LimitesAplicabilidadPanelTerreno(2.5, 30, 25, 1.5, 6, 0.02, 0.3, 6, 2)
    assert not tf.es_aplicable(malo) and condiciones_fallidas(malo)


def test_modo_invalido_y_reporte_de_cada_modo():
    with pytest.raises(ErrorEntrada):
        calcular_resultados_paneles(_techo(modo="x"))
    assert set(MODOS) == {"techo_inclinado", "techo_paralelo", "terreno"}
    assert "Ec. 4.5-5" in generar_reporte_paneles(_techo())
    assert "Ec. 4.5-7" in generar_reporte_paneles(_techo(modo="techo_paralelo", omega=1, altura_panel_h2=0.15))
    assert "Ec. 4.5-8" in generar_reporte_paneles(_terreno(frecuencia=3.0))


def test_gamma_c_avisa_la_posible_errata_de_unidades():
    """El valor sigue siendo el impreso en el reglamento (0,8); el aviso dice cuánto daría con Lp en pies (ASCE 7)."""
    r = calcular_resultados_paneles(_techo(cuerda=2.0))
    assert r.factores["γc"] == 0.8
    aviso = next(a for a in r.avisos if "γc" in a)
    assert "0.99" in aviso or "0,99" in aviso
    assert not any("ASCE 7" in a for a in calcular_resultados_paneles(_techo(cuerda=1.0)).avisos)


def test_avisa_si_el_panel_esta_demasiado_cerca_del_borde():
    aviso = lambda **k: any("no son aplicables" in a for a in calcular_resultados_paneles(_techo(**k)).avisos)  # noqa: E731
    assert not aviso(d0=1.25)
    assert aviso(d0=1.0)
    assert aviso(d0=1.5, parapeto=0.0) and not aviso(d0=1.6, parapeto=0.0)      # 2·(0,8 − 0) = 1,60 m
