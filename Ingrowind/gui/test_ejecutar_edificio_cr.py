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
    dict(theta=50), dict(area=0), dict(forma="x"), dict(cumbrera=-1), dict(clasificacion="x"),
])
def test_entradas_invalidas_levantan_error_entrada(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cr(_args(**cambios))


def test_reporte_contiene_secciones_y_citas():
    texto = generar_reporte_cr(_args())
    for fragmento in ("MEMORIA DE CÁLCULO", "Ec. 5.3-1", "Art. 5.2.2", "Fig. 5.3-1", "Fig. 5.3-2B"):
        assert fragmento in texto
    assert not math.isnan(calcular_resultados_cr(_args()).qh)


# ======================================================================== formas de cubierta restantes (Parte 1)
from viento102.edificio_cr import coeficientes_presion_cr as c5  # noqa: E402
from viento102.edificio_cr import parte2_h_mayor_20m as p2  # noqa: E402
from viento102.edificio_sprfv.presion_dinamica import calcular_qz  # noqa: E402


def _cub(r, zona):
    return next(f for f in r.filas if f.elemento == "Cubierta" and f.zona == zona)


def test_escalonada_usa_los_valores_de_la_fig_5_3_2a_y_exige_theta_bajo():
    r = calcular_resultados_cr(_args(forma="escalonada", theta=3))
    assert "5.3-3" in r.figura_cubierta
    assert _cub(r, "Zona 2").gcp_negativo == pytest.approx(c5.gcp_cubierta_baja_pendiente(c5.ZonaCubierta.ZONA_2, 2.0).negativo)
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cr(_args(forma="escalonada", theta=15))


@pytest.mark.parametrize("theta,figura", [(5, "θ ≤ 10°"), (20, "10°<θ≤30°"), (40, "30°<θ≤45°")])
def test_dos_aguas_multiple_por_tramo_de_theta(theta, figura):
    r = calcular_resultados_cr(_args(forma="dos_aguas_multiple", theta=theta))
    assert "5.3-4" in r.figura_cubierta and figura in r.figura_cubierta
    assert len([f for f in r.filas if f.elemento == "Cubierta"]) == 3
    assert r.a == pytest.approx(2.0)                                  # menor dimensión 20 m: 10% = 2,0 m


def test_dos_aguas_multiple_usa_la_dimension_del_modulo_para_a():
    r = calcular_resultados_cr(_args(forma="dos_aguas_multiple", modulo_menor_dim=10.0))
    assert r.a == pytest.approx(1.0)                                  # 10% de 10 m = 1,0 m (piso de 1 m)


def test_vertiente_unica_zonas_primadas_solo_entre_3_y_10_grados():
    assert [f.zona for f in calcular_resultados_cr(_args(forma="vertiente_unica", theta=8)).filas
            if f.elemento == "Cubierta"] == ["Zona 1", "Zona 2", "Zona 2'", "Zona 3", "Zona 3'"]
    assert len([f for f in calcular_resultados_cr(_args(forma="vertiente_unica", theta=20)).filas
                if f.elemento == "Cubierta"]) == 3
    bajo = calcular_resultados_cr(_args(forma="vertiente_unica", theta=2))
    assert "Fig. 5.3-2A" in bajo.figura_cubierta                      # Nota 5: θ ≤ 3° -> Fig. 5.3-2A
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cr(_args(forma="vertiente_unica", theta=35))


def test_diente_de_sierra_distingue_el_modulo_en_la_zona_3():
    a = _cub(calcular_resultados_cr(_args(forma="diente_sierra", modulo_sierra="A")), "Zona 3").gcp_negativo
    bcd = _cub(calcular_resultados_cr(_args(forma="diente_sierra", modulo_sierra="BCD")), "Zona 3").gcp_negativo
    assert a < bcd < 0                                                # el módulo A (barlovento) succiona más
    assert _cub(calcular_resultados_cr(_args(forma="diente_sierra", modulo_sierra="A")), "Zona 1").gcp_negativo == \
        _cub(calcular_resultados_cr(_args(forma="diente_sierra", modulo_sierra="BCD")), "Zona 1").gcp_negativo


def test_cupula_usa_q_a_la_altura_total_del_domo_y_no_depende_del_area():
    r = calcular_resultados_cr(_args(forma="cupula", theta=45, z_domo=14.0))
    f = _cub(r, "Cúpula, θ = 45°")
    qd = calcular_qz(14.0, 45, 1.0, r.kd, r.ke, r.exposicion)
    assert f.q == pytest.approx(qd) and qd > r.qh
    assert (f.gcp_positivo, f.gcp_negativo) == (0.9, -0.9)            # Fig. 5.3-7: 0°-60° -> +0,9
    assert f.p_negativa == pytest.approx(qd * (-0.9 - 0.18))
    assert r.tabla_areas == []
    assert calcular_resultados_cr(_args(forma="cupula", theta=75, z_domo=14.0)).filas[-1].gcp_positivo == 0.5
    for malo in (dict(z_domo=None), dict(theta=95, z_domo=14.0)):
        with pytest.raises(ErrorEntrada):
            calcular_resultados_cr(_args(forma="cupula", **{"theta": 45, **malo}))


def test_abovedada_segun_r():
    alto = calcular_resultados_cr(_args(forma="abovedada", r_flecha=0.3))
    assert [f.zona for f in alto.filas if f.elemento == "Cubierta"] == ["Zona 1", "Zona 2"]
    assert _cub(alto, "Zona 1").gcp_negativo == pytest.approx(-1.0)   # Fig. 5.3-8: r = 0,3 -> −1,0
    bajo = calcular_resultados_cr(_args(forma="abovedada", r_flecha=0.05))
    assert len([f for f in bajo.filas if f.elemento == "Cubierta"]) == 3 and "5.3-2A" in bajo.figura_cubierta
    for r in (0.0, 0.7):
        with pytest.raises(ErrorEntrada):
            calcular_resultados_cr(_args(forma="abovedada", r_flecha=r))


def test_superficie_inferior_de_edificio_elevado():
    r = calcular_resultados_cr(_args(theta=3, hb=1.5, ancho_pared=10.0, area=2.0))
    assert [f.zona for f in r.inferior] == ["Zona 1'", "Zona 1", "Zona 2", "Zona 3", "Zona 4+"]
    assert r.a_b == pytest.approx(min(0.4 * 1.5, 10.0))
    z4 = r.inferior[-1]
    assert z4.gcp_positivo == pytest.approx(c5.gcp_superficie_inferior_elevado_zona_4_mas(2.0, 3)) and z4.gcp_negativo == 0.0
    assert "Fig. 5.3-1A" in generar_reporte_cr(_args(theta=3, hb=1.5, ancho_pared=10.0))
    with pytest.raises(ErrorEntrada):
        calcular_resultados_cr(_args(theta=3, hb=0.4, ancho_pared=10.0))          # hB < 0,60 m: no aplica
    assert calcular_resultados_cr(_args()).inferior == []


# ======================================================================== Parte 2: h > 20 m (Art. 5.4)
def _alto(**kw):
    return _args(**{"altura": 40, "theta": 3, "z_punto": 30.0, **kw})


def test_parte_2_ec_5_4_1_con_qz_en_pared_y_qh_en_el_resto():
    r = calcular_resultados_cr(_alto())
    assert r.parte == 2 and r.figura_cubierta == "Fig. 5.4-1"
    z4 = next(f for f in r.filas if f.elemento == "Pared" and f.zona == "Zona 4")
    qz = calcular_qz(30.0, 45, 1.0, r.kd, r.ke, r.exposicion)
    assert qz < r.qh and z4.q == pytest.approx(qz)
    assert z4.p_positiva == pytest.approx(qz * z4.gcp_positivo - r.qh * (-0.18))     # Nota 4: GCp(+) con qz
    assert z4.p_negativa == pytest.approx(r.qh * z4.gcp_negativo - r.qh * 0.18)      # GCp(−) con qh
    techo = next(f for f in r.filas if f.elemento == "Cubierta" and f.zona == "Zona 3")
    assert techo.gcp_positivo == 0.0 and techo.p_negativa == pytest.approx(r.qh * techo.gcp_negativo - r.qh * 0.18)
    assert r.a == pytest.approx(2.0) and len(r.tabla_areas) == 35


def test_parte_2_combina_gcpi_en_la_envolvente_no_en_la_combinacion_que_alivia():
    """La función del núcleo `calcular_presion_h_mayor_20` empareja GCp(+) con +GCpi y GCp(−) con −GCpi (lo que alivia).
    El runner usa la envolvente: GCp(+) con −GCpi y GCp(−) con +GCpi."""
    r = calcular_resultados_cr(_alto(z_punto=40.0))
    z = next(f for f in r.filas if f.elemento == "Pared" and f.zona == "Zona 5")
    nucleo = p2.calcular_presion_h_mayor_20(p2.PresionesDinamicasH20(q=r.qh, qi_negativo=r.qh, qi_positivo=r.qh),
                                            c5.CasosCpCR(z.gcp_positivo, z.gcp_negativo), 0.18, -0.18)
    assert z.p_positiva > nucleo.positivo and z.p_negativa < nucleo.negativo            # el runner es más desfavorable
    assert z.p_positiva - nucleo.positivo == pytest.approx(2 * r.qh * 0.18)
    assert nucleo.negativo - z.p_negativa == pytest.approx(2 * r.qh * 0.18)


def test_parte_2_qi_positivo_con_la_abertura_en_parcialmente_cerrado():
    sin = calcular_resultados_cr(_alto(clasificacion="parcialmente_cerrado"))
    assert any("conservador" in x for x in sin.avisos)
    con = calcular_resultados_cr(_alto(clasificacion="parcialmente_cerrado", altura_abertura=10.0))
    assert not any("conservador" in x for x in con.avisos)
    # abertura baja -> qz menor que qh -> la succión (que usa qi positivo) es menor en magnitud
    f_sin = next(f for f in sin.filas if f.zona == "Zona 3" and f.elemento == "Cubierta")
    f_con = next(f for f in con.filas if f.zona == "Zona 3" and f.elemento == "Cubierta")
    assert abs(f_con.p_negativa) < abs(f_sin.p_negativa)


def test_parte_2_parapeto_de_1_m_trata_la_zona_3_como_zona_2():
    sin = next(f for f in calcular_resultados_cr(_alto()).filas if f.zona == "Zona 3" and f.elemento == "Cubierta")
    con = next(f for f in calcular_resultados_cr(_alto(parapeto=1.0)).filas if f.zona == "Zona 3" and f.elemento == "Cubierta")
    assert con.gcp_negativo == pytest.approx(p2.gcp_cubierta_pared_h_mayor_20(c5.ZonaCubierta.ZONA_2, 2.0).negativo)
    assert con.gcp_negativo > sin.gcp_negativo


def test_parte_2_con_theta_mayor_7_usa_las_figuras_de_5_3_2():
    r = calcular_resultados_cr(_alto(theta=15))
    assert r.parte == 2 and "5.3-2B" in r.figura_cubierta
    assert len([f for f in r.filas if f.elemento == "Cubierta"]) == 3


def test_parte_2_rechaza_las_formas_no_disponibles():
    with pytest.raises(ErrorEntrada) as exc:
        calcular_resultados_cr(_alto(forma="vertiente_unica", theta=10))
    assert "Parte 2" in str(exc.value)


def test_reporte_de_la_parte_2_cita_la_ec_5_4_1():
    t = generar_reporte_cr(_alto(clasificacion="parcialmente_cerrado", altura_abertura=25.0))
    for x in ("Parte 2", "Ec. 5.4-1", "Fig. 5.4-1", "qz(pared a barlovento)", "qi (GCpi +)"):
        assert x in t
    numeros = [int(l.split(".")[0]) for l in t.splitlines() if l[:1].isdigit()]
    assert numeros == list(range(1, len(numeros) + 1))
