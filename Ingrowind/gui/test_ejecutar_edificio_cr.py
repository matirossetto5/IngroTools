"""Runner de C&R de Edificio (Parte 1): la orquestación sobre el núcleo viento102.edificio_cr.
Los valores esperados se recalculan a mano de las tablas del reglamento (Figs. 5.3-1/5.3-2x)."""

from __future__ import annotations

import argparse

import pytest

from gui.ejecutar_edificio_cr import (
    calcular_cr,
    generar_reporte_cr,
    parsear_areas,
)
from gui.ejecutar_edificio_sprfv import ErrorEntrada


def _args(**kw) -> argparse.Namespace:
    base = dict(cumbrera=40.0, normal_cumbrera=20.0, altura=8.0, theta=15.0, v=45.0,
                exposicion="C", clasificacion="cerrado", kzt=1.0, altitud=0.0,
                forma_cubierta="dos_aguas", con_voladizo=False, areas=[1.0, 10.0, 50.0])
    base.update(kw)
    return argparse.Namespace(**base)


def _fila(r, elemento, area):
    return next(f for f in r.filas if f.elemento == elemento and f.area_m2 == area)


def test_parsear_areas():
    assert parsear_areas("10, 1; 5  5") == [1.0, 5.0, 10.0]
    for malo in ("", "a", "0", "-2"):
        with pytest.raises(ErrorEntrada):
            parsear_areas(malo)


def test_pared_zona_4_area_1_con_formula_a_mano():
    r = calcular_cr(_args())
    fila = _fila(r, "Pared — zona 4", 1.0)
    assert (fila.gcp.positivo, fila.gcp.negativo) == (1.0, -1.1)         # Fig. 5.3-1, θ > 10°
    assert fila.p_positiva_n_m2 == pytest.approx(r.qh * (1.0 + 0.18))     # Ec. 5.3-1, GCpi = −0,18
    assert fila.p_negativa_n_m2 == pytest.approx(r.qh * (-1.1 - 0.18))


def test_pared_reduce_10_por_ciento_con_theta_menor_a_10():
    r = calcular_cr(_args(theta=5.0))
    fila = _fila(r, "Pared — zona 4", 1.0)
    assert fila.gcp.positivo == pytest.approx(0.9) and fila.gcp.negativo == pytest.approx(-0.99)
    assert "−10 %" in fila.fuente


def test_qh_coincide_con_el_del_sprfv():
    from gui.ejecutar_edificio_sprfv import calcular_resultados
    r = calcular_cr(_args())
    sprfv = calcular_resultados(argparse.Namespace(
        cumbrera=40.0, normal_cumbrera=20.0, altura=8.0, theta=15.0, v=45.0, exposicion="C",
        clasificacion="cerrado", kzt=1.0, altitud=0.0, altura_abertura=None, g=None))
    assert r.qh == pytest.approx(sprfv.qh)


@pytest.mark.parametrize("forma,theta,fuente,zonas", [
    ("dos_aguas", 0.0, "Fig. 5.3-2A", ["1'", "1", "2", "3"]),
    ("dos_aguas", 7.0, "Fig. 5.3-2A", ["1'", "1", "2", "3"]),
    ("dos_aguas", 15.0, "Fig. 5.3-2B", ["1", "2", "3"]),
    ("dos_aguas", 25.0, "Fig. 5.3-2C", ["1", "2", "3"]),
    ("dos_aguas", 40.0, "Fig. 5.3-2D", ["1", "2", "3"]),
    ("cuatro_aguas", 15.0, "Fig. 5.3-2E", ["1", "2", "3"]),
    ("cuatro_aguas", 35.0, "interpolado", ["1", "2", "3"]),
    ("cuatro_aguas", 45.0, "Fig. 5.3-2G", ["1", "2", "3"]),
    ("vertiente_unica", 2.0, "Fig. 5.3-2A", ["1'", "1", "2", "3"]),
    ("vertiente_unica", 8.0, "Fig. 5.3-5A", ["1", "2", "2'", "3", "3'"]),
    ("vertiente_unica", 20.0, "Fig. 5.3-5B", ["1", "2", "3"]),
])
def test_figura_y_zonas_de_cubierta_segun_forma_y_pendiente(forma, theta, fuente, zonas):
    r = calcular_cr(_args(forma_cubierta=forma, theta=theta))
    assert fuente in r.fuente_cubierta
    cubierta = [f.elemento.removeprefix("Cubierta — zona ") for f in r.filas
                if f.elemento.startswith("Cubierta") and f.area_m2 == 1.0]
    assert cubierta == zonas


def test_cubierta_baja_pendiente_zona_3_area_1():
    r = calcular_cr(_args(theta=5.0))
    f = _fila(r, "Cubierta — zona 3", 1.0)
    assert (f.gcp.positivo, f.gcp.negativo) == (0.3, -3.2)              # Tabla C 5.3-2
    assert f.p_negativa_n_m2 == pytest.approx(r.qh * (-3.2 - 0.18))


def test_voladizo_cambia_los_valores_de_la_zona_2():
    sin = _fila(calcular_cr(_args(theta=5.0)), "Cubierta — zona 2", 50.0)
    con = _fila(calcular_cr(_args(theta=5.0, con_voladizo=True)), "Cubierta — zona 2", 50.0)
    assert sin.gcp.negativo == pytest.approx(-1.4) and con.gcp.negativo == pytest.approx(-1.1)
    assert "voladizo" in calcular_cr(_args(theta=5.0, con_voladizo=True)).fuente_cubierta


def test_piso_de_800_n_m2_del_art_5_2_2():
    # V baja -> qh chico: toda presión calculada queda por debajo del mínimo y se recorta a ±800.
    r = calcular_cr(_args(v=10.0))
    assert r.qh < 100
    for f in r.filas:
        assert f.p_positiva_n_m2 == 800.0 and f.p_negativa_n_m2 == -800.0


def test_cerramiento_parcialmente_cerrado_usa_gcpi_0_55():
    r = calcular_cr(_args(clasificacion="parcialmente_cerrado"))
    f = _fila(r, "Pared — zona 4", 1.0)
    assert f.p_positiva_n_m2 == pytest.approx(r.qh * (1.0 + 0.55))
    assert r.gcpi.positivo == 0.55


def test_edificio_abierto_gcpi_cero():
    r = calcular_cr(_args(clasificacion="abierto"))
    assert _fila(r, "Pared — zona 4", 1.0).p_positiva_n_m2 == pytest.approx(r.qh * 1.0)


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(altura=25.0), "Parte 2"),
    (dict(theta=50.0), "45°"),
    (dict(forma_cubierta="vertiente_unica", theta=35.0), "30°"),
    (dict(exposicion="Z"), "exposición"),
    (dict(clasificacion="x"), "cerramiento"),
    (dict(forma_cubierta="x"), "cubierta"),
    (dict(areas=[]), "área"),
    (dict(areas=[0.0]), "área"),
    (dict(cumbrera=-1.0), "planta"),
])
def test_datos_invalidos_levantan_error_entrada(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_cr(_args(**cambio))


def test_reporte_tiene_citas_y_todas_las_zonas():
    texto = generar_reporte_cr(calcular_cr(_args()))
    for esperado in ("MEMORIA DE CÁLCULO", "[Art. 1.13.2, Ec. 1.13-1]", "[Fig. 5.3-1]",
                     "Pared — zona 5", "Cubierta — zona 3", "Art. 5.2.2", "Ec. 5.3-1"):
        assert esperado in texto
