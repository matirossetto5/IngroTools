"""Tests del runner de C&R de edificio (sin UI)."""

import argparse
import math

import pytest

from gui.ejecutar_edificio_cr import (
    AREAS_TABLA_M2,
    ErrorEntrada,
    calcular_resultados_cr,
    generar_reporte_cr,
)


def _args(**kw) -> argparse.Namespace:
    base = dict(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, forma="dos_aguas", area=2.0,
                voladizo=False, zona_1_prima=False, v=45, exposicion="C", clasificacion="cerrado",
                kzt=1.0, altitud=0)
    base.update(kw)
    return argparse.Namespace(**base)


def _fila(r, elemento, zona):
    return next(f for f in r.filas if f.elemento == elemento and f.zona == zona)


def test_pared_zona_4_a_1m2_con_gcp_de_tabla():
    # Fig. 5.3-1 / Tabla C 5.3-1, A = 1 m², θ > 10°: GCp = +1,0 / −1,1 (sin reducción del 10%).
    r = calcular_resultados_cr(_args(area=1.0))
    f = _fila(r, "Pared", "Zona 4")
    assert (f.gcp_positivo, f.gcp_negativo) == (1.0, -1.1)
    assert f.p_positiva == pytest.approx(r.qh * (1.0 + 0.18))     # Ec. 5.3-1 con −GCpi
    assert f.p_negativa == pytest.approx(r.qh * (-1.1 - 0.18))    # y +GCpi


def test_pared_se_reduce_10_por_ciento_con_theta_bajo():
    r = calcular_resultados_cr(_args(area=1.0, theta=5))
    f = _fila(r, "Pared", "Zona 4")
    assert f.gcp_positivo == pytest.approx(0.9) and f.gcp_negativo == pytest.approx(-0.99)


def test_piso_de_presion_minima_art_5_2_2():
    r = calcular_resultados_cr(_args(area=100.0))
    f = _fila(r, "Cubierta", "Zona 1")
    assert f.p_positiva < 800 <= f.p_positiva_dis == 800
    assert all(abs(x.p_positiva_dis) >= 800 and abs(x.p_negativa_dis) >= 800 for x in r.filas + r.tabla_areas)


def test_area_mayor_reduce_la_succion():
    r = calcular_resultados_cr(_args())
    zona3 = [f for f in r.tabla_areas if f.elemento == "Cubierta" and f.zona == "Zona 3"]
    succion = [abs(f.p_negativa) for f in zona3]
    assert [f.area_m2 for f in zona3] == list(AREAS_TABLA_M2)
    assert succion == sorted(succion, reverse=True)


def test_baja_pendiente_usa_fig_5_3_2a_y_zona_1_prima_opcional():
    r = calcular_resultados_cr(_args(theta=3))
    assert "5.3-2A" in r.figura_cubierta
    assert not any(f.zona == "Zona 1'" for f in r.filas)
    r2 = calcular_resultados_cr(_args(theta=3, zona_1_prima=True, area=20.0))
    assert any(f.zona == "Zona 1'" for f in r2.filas)


def test_voladizo_cambia_la_succion_de_zona_2():
    sin = _fila(calcular_resultados_cr(_args(theta=3, area=50.0)), "Cubierta", "Zona 2")
    con = _fila(calcular_resultados_cr(_args(theta=3, area=50.0, voladizo=True)), "Cubierta", "Zona 2")
    assert (sin.gcp_negativo, con.gcp_negativo) == (-1.4, -1.1)


@pytest.mark.parametrize("theta", [10, 25, 40])
def test_cuatro_aguas_inclinada(theta):
    r = calcular_resultados_cr(_args(theta=theta, forma="cuatro_aguas"))
    assert len([f for f in r.filas if f.elemento == "Cubierta"]) == 3


def test_parcialmente_cerrado_aumenta_presiones():
    cer = _fila(calcular_resultados_cr(_args()), "Pared", "Zona 4")
    par = _fila(calcular_resultados_cr(_args(clasificacion="parcialmente_cerrado")), "Pared", "Zona 4")
    assert abs(par.p_negativa) > abs(cer.p_negativa) and par.p_positiva > cer.p_positiva


def test_distancia_a():
    # menor dimensión 20 m: min(10% = 2,0; 0,4h = 3,2) = 2,0 m (piso: máx(4% = 0,8; 1) = 1)
    assert calcular_resultados_cr(_args()).a == pytest.approx(2.0)


@pytest.mark.parametrize("cambios", [
    dict(altura=25), dict(theta=50), dict(area=0), dict(forma="x"), dict(cumbrera=-1), dict(clasificacion="x"),
])
def test_entradas_invalidas_levantan_error_entrada(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cr(_args(**cambios))


def test_h_mayor_20_sugiere_parte_2():
    with pytest.raises(ErrorEntrada) as exc:
        calcular_resultados_cr(_args(altura=30))
    assert "Parte 2" in (exc.value.sugerencia or "")


def test_reporte_contiene_secciones_y_citas():
    texto = generar_reporte_cr(_args())
    for fragmento in ("MEMORIA DE CÁLCULO", "Ec. 5.3-1", "Art. 5.2.2", "Fig. 5.3-1", "Fig. 5.3-2B"):
        assert fragmento in texto
    assert not math.isnan(calcular_resultados_cr(_args()).qh)
