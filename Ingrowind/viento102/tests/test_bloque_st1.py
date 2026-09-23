"""Tests del Bloque ST-1 (Art. 4.5.2 del Cap. 4 y Art. 5.10 del Cap.
5): SPRFV y C&R de silos, tanques y recipientes cilíndricos verticales
aislados, CIRSOC 102-25.

Valores esperados transcriptos de las Figuras 4.5-4/5/6 (texto y
tabla, págs. Cap.4-126 a 128) y de la Fig. 5.10-1 (tabla, pág. 211) y
el texto de los Arts. 5.10.1 a 5.10.7 (págs. 177-179).
"""

from __future__ import annotations

import pytest

from viento102.silos_tanques.cr_silos import (
    GCP_FONDO_ZONA_3,
    GCP_FONDO_ZONAS_1_2,
    CasoSiloAgrupado,
    ZonaCubiertaSiloAgrupada,
    ZonaCubiertaSiloAislada,
    ZonaParedSiloAgrupada,
    calcular_fuerza_empuje_total,
    calcular_presion_cr,
    cp_pared_aislada,
    dimension_b_zona1_techo_aislado,
    gcp_cubierta_agrupada,
    gcp_cubierta_aislada,
    gcp_pared_agrupada,
    gcpi_abierto_arriba,
    zonas_pared_agrupada,
)
from viento102.silos_tanques.espaciamiento import interpolar_espaciamiento_intermedio
from viento102.silos_tanques.sprfv_silos import (
    CF_PARED_AISLADO,
    CP_TECHO_AISLADO,
    BandaTheta,
    ZonaTechoSilo,
    calcular_fuerza_pared_aislada,
    calcular_presion_techo,
    cf_pared_agrupado,
    cp_fondo_aislado,
    cp_techo_agrupado,
    dimension_b_zona1_techo,
)

Z1, Z2 = ZonaTechoSilo.ZONA_1, ZonaTechoSilo.ZONA_2


# --- SPRFV: Art. 4.5.2.1, paredes aisladas ---------------------------------


def test_calcular_fuerza_pared_aislada():
    f = calcular_fuerza_pared_aislada(qz=500.0, g=0.85, area_m2=10.0 * 5.0)
    assert f == pytest.approx(500.0 * 0.85 * CF_PARED_AISLADO * 50.0)


def test_calcular_fuerza_pared_aislada_invalida():
    with pytest.raises(ValueError):
        calcular_fuerza_pared_aislada(qz=0.0, g=0.85, area_m2=10.0)


# --- SPRFV: Art. 4.5.2.2, techos aislados ----------------------------------


def test_cp_techo_aislado_constantes():
    assert CP_TECHO_AISLADO[Z1] == -0.8
    assert CP_TECHO_AISLADO[Z2] == -0.5


def test_dimension_b_zona1_techo_puntos_tabulados():
    assert dimension_b_zona1_techo(h_d=0.25, h=10.0, d=20.0) == pytest.approx(0.2 * 20.0)
    assert dimension_b_zona1_techo(h_d=0.5, h=10.0, d=20.0) == pytest.approx(0.5 * 20.0)
    assert dimension_b_zona1_techo(h_d=1.0, h=10.0, d=20.0) == pytest.approx(0.1 * 10.0 + 0.6 * 20.0)


def test_dimension_b_zona1_techo_interpola_y_extremos():
    b_medio = dimension_b_zona1_techo(h_d=0.375, h=10.0, d=20.0)
    assert b_medio == pytest.approx((0.2 * 20.0 + 0.5 * 20.0) / 2)
    assert dimension_b_zona1_techo(h_d=2.0, h=10.0, d=20.0) == pytest.approx(0.1 * 10.0 + 0.6 * 20.0)


def test_calcular_presion_techo_ecuacion_4_5_4():
    p = calcular_presion_techo(qh=500.0, gcp=CP_TECHO_AISLADO[Z1], gcpi=0.18)
    assert p == pytest.approx(500.0 * (-0.8 - 0.18))


# --- SPRFV: Art. 4.5.2.3, fondos aislados ----------------------------------


def test_cp_fondo_aislado_pleno_por_encima_de_h_3():
    assert cp_fondo_aislado(c=5.0, h=10.0, cp_pleno=0.8) == pytest.approx(0.8)  # C=5 > h/3=3.33


def test_cp_fondo_aislado_interpola_bajo_h_3():
    # C=h/6 -> mitad de camino a h/3 -> mitad del valor pleno
    assert cp_fondo_aislado(c=10.0 / 6, h=10.0, cp_pleno=-0.6) == pytest.approx(-0.3)


def test_cp_fondo_aislado_c_cero():
    assert cp_fondo_aislado(c=0.0, h=10.0, cp_pleno=0.8) == pytest.approx(0.0)


# --- SPRFV: Art. 4.5.2.4, agrupados ----------------------------------------


def test_cf_pared_agrupado_puntos_tabulados():
    assert cf_pared_agrupado(1.0) == pytest.approx(1.3)
    assert cf_pared_agrupado(2.0) == pytest.approx(1.1)
    assert cf_pared_agrupado(4.0) == pytest.approx(1.0)


def test_cf_pared_agrupado_plateau_y_extrapolacion():
    assert cf_pared_agrupado(0.3) == pytest.approx(1.3)
    assert cf_pared_agrupado(8.0) == pytest.approx(1.0)


def test_cp_techo_agrupado_menor_10_puntos_y_extremos():
    assert cp_techo_agrupado(BandaTheta.MENOR_10, Z1, h_d=0.5) == pytest.approx(-0.9)
    assert cp_techo_agrupado(BandaTheta.MENOR_10, Z1, h_d=1.0) == pytest.approx(-1.3)
    assert cp_techo_agrupado(BandaTheta.MENOR_10, Z2, h_d=0.2) == pytest.approx(-0.5)


def test_cp_techo_agrupado_10_a_30_constante():
    assert cp_techo_agrupado(BandaTheta.ENTRE_10_Y_30, Z1) == pytest.approx(-1.0)
    assert cp_techo_agrupado(BandaTheta.ENTRE_10_Y_30, Z2) == pytest.approx(-0.6)


def test_cp_techo_agrupado_menor_10_requiere_h_d():
    with pytest.raises(ValueError):
        cp_techo_agrupado(BandaTheta.MENOR_10, Z1)


# --- C&R: Art. 5.10.2 / Fig. 5.10-1, paredes aisladas (tabla) --------------


@pytest.mark.parametrize(
    "alpha, h_d, esperado",
    [
        (0.0, 1.0, 0.7),
        (90.0, 1.0, -1.2),
        (90.0, 4.0, -1.7),
        (180.0, 0.25, -0.3),
        (60.0, 3.0, -1.0),
    ],
)
def test_cp_pared_aislada_puntos_tabulados(alpha, h_d, esperado):
    assert cp_pared_aislada(alpha, h_d) == pytest.approx(esperado)


def test_cp_pared_aislada_simetria_mas_de_180():
    # alpha=270 debe reflejar a alpha=90 (360-270=90).
    assert cp_pared_aislada(270.0, 1.0) == pytest.approx(cp_pared_aislada(90.0, 1.0))
    assert cp_pared_aislada(300.0, 1.0) == pytest.approx(cp_pared_aislada(60.0, 1.0))


def test_cp_pared_aislada_interpola_en_h_d():
    medio = cp_pared_aislada(60.0, 1.5)  # entre H/D=1 (-0.8) y H/D=2 (-0.9)
    assert medio == pytest.approx((-0.8 + -0.9) / 2)


def test_cp_pared_aislada_h_d_fuera_de_rango():
    with pytest.raises(ValueError):
        cp_pared_aislada(0.0, 0.1)
    with pytest.raises(ValueError):
        cp_pared_aislada(0.0, 5.0)


# --- C&R: Art. 5.10.3, presión interna abiertos arriba ---------------------


def test_gcpi_abierto_arriba_h_d_1():
    assert gcpi_abierto_arriba(1.0) == pytest.approx(-0.9)  # log10(1)=0


def test_gcpi_abierto_arriba_h_d_4():
    import math

    assert gcpi_abierto_arriba(4.0) == pytest.approx(-0.9 - 0.35 * math.log10(4.0))


# --- C&R: Art. 5.10.5, fondos -----------------------------------------------


def test_gcp_fondo_constantes():
    assert GCP_FONDO_ZONA_3 == (1.2, -0.9)
    assert GCP_FONDO_ZONAS_1_2 == (0.8, 0.6)


# --- C&R: ensamblado y fuerza total de empuje ------------------------------


def test_calcular_presion_cr_ecuacion_5_10_1():
    p = calcular_presion_cr(qh=500.0, gcp=0.7, gcpi=-0.9)
    assert p == pytest.approx(500.0 * (0.7 - (-0.9)))


def test_calcular_fuerza_empuje_total_ecuacion_5_10_7():
    fe = calcular_fuerza_empuje_total(qh=500.0, d=10.0, h=8.0)
    assert fe == pytest.approx(0.63 * 500.0 * 10.0 * 8.0)


def test_calcular_fuerza_empuje_total_invalido():
    with pytest.raises(ValueError):
        calcular_fuerza_empuje_total(qh=0.0, d=10.0, h=8.0)


# --- C&R: Art. 5.10.4 / Fig. 5.10-2, cubiertas AISLADAS --------------------


def test_gcp_cubierta_aislada_puntos_tabulados_area_baja():
    caso = gcp_cubierta_aislada(ZonaCubiertaSiloAislada.ZONA_1, area_m2=5.0, theta=5.0)
    assert caso.negativo == pytest.approx(-0.80)
    assert caso.positivo == pytest.approx(0.30)  # theta<10 -> Línea A

    caso2 = gcp_cubierta_aislada(ZonaCubiertaSiloAislada.ZONA_3, area_m2=1.0, theta=20.0)
    assert caso2.negativo == pytest.approx(-1.20)
    assert caso2.positivo == pytest.approx(0.50)  # theta>=10 -> Línea B


def test_gcp_cubierta_aislada_puntos_tabulados_area_100():
    caso = gcp_cubierta_aislada(ZonaCubiertaSiloAislada.ZONA_4, area_m2=100.0, theta=5.0)
    assert caso.negativo == pytest.approx(-1.15)
    assert caso.positivo == pytest.approx(0.20)


def test_gcp_cubierta_aislada_interpola_log_area():
    # area=10*sqrt(10) está a mitad de camino en log10 entre 10 y 100.
    import math

    area_medio = 10.0 * math.sqrt(10.0)
    caso = gcp_cubierta_aislada(ZonaCubiertaSiloAislada.ZONA_2, area_m2=area_medio, theta=5.0)
    assert caso.negativo == pytest.approx((-0.50 + -0.40) / 2)


def test_gcp_cubierta_aislada_invalido():
    with pytest.raises(ValueError):
        gcp_cubierta_aislada(ZonaCubiertaSiloAislada.ZONA_1, area_m2=0.0, theta=5.0)


def test_dimension_b_zona1_techo_aislado_reusa_sprfv():
    assert dimension_b_zona1_techo_aislado(h_d=0.25, h=10.0, d=20.0) == pytest.approx(
        dimension_b_zona1_techo(h_d=0.25, h=10.0, d=20.0)
    )


# --- C&R: Art. 5.10.6 / Fig. 5.10-3, cubiertas AGRUPADAS -------------------


def test_gcp_cubierta_agrupada_puntos_tabulados():
    caso1 = gcp_cubierta_agrupada(ZonaCubiertaSiloAgrupada.ZONA_1, area_m2=5.0, theta=5.0)
    assert caso1.negativo == pytest.approx(-1.30)
    assert caso1.positivo == pytest.approx(0.30)

    caso3a = gcp_cubierta_agrupada(ZonaCubiertaSiloAgrupada.ZONA_3A, area_m2=100.0, theta=20.0)
    assert caso3a.negativo == pytest.approx(-2.10)
    assert caso3a.positivo == pytest.approx(0.45)


def test_gcp_cubierta_agrupada_zonas_3b_y_4_comparten_curva():
    c3b = gcp_cubierta_agrupada(ZonaCubiertaSiloAgrupada.ZONA_3B, area_m2=50.0, theta=5.0)
    c4 = gcp_cubierta_agrupada(ZonaCubiertaSiloAgrupada.ZONA_4, area_m2=50.0, theta=5.0)
    assert c3b.negativo == pytest.approx(c4.negativo)


def test_gcp_cubierta_agrupada_invalido():
    with pytest.raises(ValueError):
        gcp_cubierta_agrupada(ZonaCubiertaSiloAgrupada.ZONA_2, area_m2=-1.0, theta=5.0)


# --- C&R: Art. 5.10.6 / Fig. 5.10-4, paredes AGRUPADAS ---------------------


def test_gcp_pared_agrupada_puntos_tabulados_area_baja():
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_5A, area_m2=5.0) == pytest.approx(1.20)
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_5B, area_m2=5.0) == pytest.approx(-1.20)
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_8, area_m2=5.0) == pytest.approx(-1.60)
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_9, area_m2=5.0) == pytest.approx(-2.50)


def test_gcp_pared_agrupada_puntos_tabulados_area_100():
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_5A, area_m2=100.0) == pytest.approx(1.00)
    assert gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_9, area_m2=100.0) == pytest.approx(-2.00)


def test_gcp_pared_agrupada_invalido():
    with pytest.raises(ValueError):
        gcp_pared_agrupada(ZonaParedSiloAgrupada.ZONA_5A, area_m2=0.0)


def test_zonas_pared_agrupada_caso_a_y_b():
    zonas_a = zonas_pared_agrupada(CasoSiloAgrupado.CASO_A)
    assert ZonaParedSiloAgrupada.ZONA_9 in zonas_a
    assert ZonaParedSiloAgrupada.ZONA_8 in zonas_a

    zonas_b = zonas_pared_agrupada(CasoSiloAgrupado.CASO_B)
    assert zonas_b == (ZonaParedSiloAgrupada.ZONA_5A, ZonaParedSiloAgrupada.ZONA_5B)


# --- Espaciamiento intermedio (nota común Art. 4.5.2 / Art. 5.10) ---------


def test_interpolar_espaciamiento_intermedio_saturaciones():
    assert interpolar_espaciamiento_intermedio(valor_aislado=-0.65, valor_agrupado=-1.05, s=1.0 * 10.0, d=10.0) == pytest.approx(-1.05)
    assert interpolar_espaciamiento_intermedio(valor_aislado=-0.65, valor_agrupado=-1.05, s=3.0 * 10.0, d=10.0) == pytest.approx(-0.65)


def test_interpolar_espaciamiento_intermedio_medio():
    # d=10 -> agrupado en s=12,5, aislado en s=20; s=16,25 es la mitad exacta.
    medio = interpolar_espaciamiento_intermedio(valor_aislado=-0.65, valor_agrupado=-1.05, s=16.25, d=10.0)
    assert medio == pytest.approx((-0.65 + -1.05) / 2)


def test_interpolar_espaciamiento_intermedio_invalido():
    with pytest.raises(ValueError):
        interpolar_espaciamiento_intermedio(valor_aislado=-0.65, valor_agrupado=-1.05, s=0.0, d=10.0)
