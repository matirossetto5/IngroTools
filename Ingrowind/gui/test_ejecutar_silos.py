"""Tests del runner de silos y tanques (sin UI)."""

import argparse

import pytest

from gui.ejecutar_silos import ErrorEntrada, calcular_resultados_silo, generar_reporte_silo
from viento102.edificio_sprfv.presion_dinamica import calcular_qz
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.silos_tanques import cr_silos as cr
from viento102.silos_tanques import sprfv_silos as sp


def _args(**kw) -> argparse.Namespace:
    base = dict(diametro=10, altura=15, theta=5, s_d=None, separacion_fondo=None, abierto_arriba=False, gcpi=0.0,
                caso_agrupado="A", area=20.0, v=45, exposicion="C", kzt=1.0, altitud=0, g=None)
    base.update(kw)
    return argparse.Namespace(**base)


def _f(r, seccion, texto):
    return next(f for f in r.filas if f.seccion == seccion and texto in f.elemento)


def test_configuracion_segun_espaciamiento():
    assert calcular_resultados_silo(_args()).configuracion == "aislado"
    assert calcular_resultados_silo(_args(s_d=2.0)).configuracion == "aislado"
    assert calcular_resultados_silo(_args(s_d=1.25)).configuracion == "agrupado"
    assert calcular_resultados_silo(_args(s_d=1.6)).configuracion == "intermedio"


def test_fuerza_de_pared_aislada_usa_qz_en_el_centroide():
    r = calcular_resultados_silo(_args())
    f = _f(r, "SPRFV", "Pared")
    assert f.valor == pytest.approx(r.qz_pared * r.g * 0.63 * 10 * 15)       # Ec. 4.5-1
    assert r.qz_pared < r.qh                                                  # centroide más bajo que H


def test_empuje_total_ec_5_10_7():
    r = calcular_resultados_silo(_args())
    assert _f(r, "Fuerza total", "Empuje").valor == pytest.approx(0.63 * r.qh * 10 * 15)


def test_techo_zonas_y_ancho_b():
    r = calcular_resultados_silo(_args())
    assert _f(r, "SPRFV", "zona 1").coef == -0.8 and _f(r, "SPRFV", "zona 2").coef == -0.5
    assert r.b_zona1 == pytest.approx(0.1 * 15 + 0.6 * 10)                    # H/D ≥ 1: 0,1h + 0,6D
    assert calcular_resultados_silo(_args(theta=15)).b_zona1 is None            # b solo con θ < 10°


def test_presion_de_techo_resta_gcpi():
    r = calcular_resultados_silo(_args(gcpi=0.18))
    assert _f(r, "SPRFV", "zona 1").valor == pytest.approx(r.qh * (-0.8 - 0.18))


def test_abierto_arriba_usa_gcpi_de_la_ec_5_10_5():
    r = calcular_resultados_silo(_args(abierto_arriba=True))
    assert r.gcpi == pytest.approx(cr.gcpi_abierto_arriba(1.5)) and r.gcpi < 0


def test_agrupado_usa_cf_de_la_fig_4_5_6_y_qh():
    r = calcular_resultados_silo(_args(s_d=1.0, altura=20))                  # H/D = 2 -> Cf = 1,1
    f = _f(r, "SPRFV", "agrupado")
    assert f.coef == pytest.approx(1.1) and f.valor == pytest.approx(r.qh * r.g * 1.1 * 10 * 20)
    assert not any(x.elemento.startswith("Pared aislada") for x in r.filas)


def test_intermedio_interpola_cf_en_el_espaciamiento():
    r = calcular_resultados_silo(_args(s_d=1.625, altura=20))                # punto medio entre 1,25D y 2D
    assert _f(r, "SPRFV", "intermedio").coef == pytest.approx((0.63 + 1.1) / 2)
    assert r.avisos and any(x.elemento.startswith("Pared aislada") for x in r.filas)    # C&R: ambos casos


def test_paredes_cr_aisladas_muestran_tabla_y_formula():
    r = calcular_resultados_silo(_args())
    f = _f(r, "C&R paredes", "α = 90°")
    assert f.coef == pytest.approx(cr.cp_pared_aislada(90, 1.5))
    assert "fórmula" in f.detalle and f"{cr.cp_pared_aislada_formula(90, 1.5):+.2f}" in f.detalle


def test_paredes_agrupadas_segun_caso():
    a = len([f for f in calcular_resultados_silo(_args(s_d=1.0, caso_agrupado="A")).filas if f.elemento.startswith("Pared agrupada")])
    b = len([f for f in calcular_resultados_silo(_args(s_d=1.0, caso_agrupado="B")).filas if f.elemento.startswith("Pared agrupada")])
    assert (a, b) == (4, 2)


def test_zona_4_de_cubierta_solo_con_theta_mayor_15():
    assert not any("zona 4" in f.elemento for f in calcular_resultados_silo(_args(theta=10)).filas)
    assert any("zona 4" in f.elemento for f in calcular_resultados_silo(_args(theta=20)).filas)


def test_fondo_separado_del_suelo():
    r = calcular_resultados_silo(_args(separacion_fondo=1.0))                  # C <= H/3 -> interpolado
    assert _f(r, "SPRFV", "Fondo, caso positivo").coef == pytest.approx(0.8 * 1.0 / 5.0)
    assert len([f for f in r.filas if f.seccion == "C&R fondo"]) == 4
    agr = calcular_resultados_silo(_args(s_d=1.0, separacion_fondo=1.0))
    assert not any(f.elemento.startswith("Fondo") and f.seccion == "SPRFV" for f in agr.filas) and agr.avisos


@pytest.mark.parametrize("cambios", [
    dict(altura=50), dict(diametro=50), dict(altura=1), dict(altura=100, diametro=10), dict(theta=35),
    dict(s_d=0), dict(area=0), dict(separacion_fondo=-1),
])
def test_fuera_de_rango_levanta_error(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_silo(_args(**cambios))


def test_reporte():
    t = generar_reporte_silo(_args(separacion_fondo=1.0))
    for x in ("Ec. 4.5-1", "Ec. 5.10-7", "Fig. 5.10-1", "fórmula", "Fig. 5.10-2", "Art. 5.10.5"):
        assert x in t
    numeros = [l.split(".")[0] for l in t.splitlines() if l[:1].isdigit()]
    assert numeros == [str(i) for i in range(1, len(numeros) + 1)]             # secciones numeradas sin saltos
    assert sp.CF_PARED_AISLADO == 0.63



def test_fondo_separado_del_suelo_sube_qh_y_qz():
    # Con el fondo a C del suelo, qh va a C + H y qz a C + H/2 (antes se ignoraba C).
    r = calcular_resultados_silo(_args(separacion_fondo=4.0))
    assert r.qh == pytest.approx(calcular_qz(19.0, 45, 1.0, 0.85, 1.0, CategoriaExposicion.C))
    assert r.qz_pared == pytest.approx(calcular_qz(11.5, 45, 1.0, 0.85, 1.0, CategoriaExposicion.C))
    assert r.qh > calcular_resultados_silo(_args()).qh
