"""Tests del Bloque CA-2 (Art. 2.4.3, Cap. 2): SPRFV de cubierta
aislada, CIRSOC 102-25.

Los valores esperados se transcribieron de las Figuras 2.4-4, 2.4-5,
2.4-6 y 2.4-7 (imagen renderizada del PDF, págs. Cap.2-90 a 93, 250
dpi), celda por celda.
"""

from __future__ import annotations

import pytest

from viento102.cubierta_aislada.coeficientes_presion_sprfv_ca import (
    BandaDistanciaParalelo,
    DireccionGamma,
    banda_distancia_paralela,
    cn_dos_aguas,
    cn_dos_aguas_diedro_negativo,
    cn_paralelo_generatriz,
    cn_vertiente_unica,
    presion_de_cn,
)

G0, G180 = DireccionGamma.GAMMA_0, DireccionGamma.GAMMA_180


# --- Fig. 2.4-4: vertiente única -------------------------------------------


def test_cn_vertiente_unica_theta_0_gamma_0_sin_bloqueo():
    casos = cn_vertiente_unica(theta=0.0, gamma=G0)
    assert (casos.caso_a.cnw, casos.caso_a.cnl) == (1.2, 0.3)
    assert (casos.caso_b.cnw, casos.caso_b.cnl) == (-1.1, -0.1)


def test_cn_vertiente_unica_theta_menor_7_5_usa_fila_0_plateau():
    # theta=3 (<7.5) debe dar exactamente lo mismo que theta=0 (Nota 3: plateau, no interpolar).
    casos_3 = cn_vertiente_unica(theta=3.0, gamma=G0)
    casos_0 = cn_vertiente_unica(theta=0.0, gamma=G0)
    assert casos_3 == casos_0


def test_cn_vertiente_unica_theta_45_gamma_180_con_bloqueo():
    casos = cn_vertiente_unica(theta=45.0, gamma=G180, bloqueo=True)
    assert (casos.caso_a.cnw, casos.caso_a.cnl) == (0.8, -0.9)
    assert (casos.caso_b.cnw, casos.caso_b.cnl) == (2.1, 0.4)


def test_cn_vertiente_unica_interpola_linealmente_entre_7_5_y_45():
    # Punto medio entre theta=7.5 (-0.6,-1.0) y theta=15 (-0.9,-1.3), gamma=0, sin bloqueo, Caso A.
    casos = cn_vertiente_unica(theta=11.25, gamma=G0)
    assert casos.caso_a.cnw == pytest.approx((-0.6 + -0.9) / 2)
    assert casos.caso_a.cnl == pytest.approx((-1.0 + -1.3) / 2)


def test_cn_vertiente_unica_gamma_invalido():
    with pytest.raises(ValueError):
        cn_vertiente_unica(theta=10.0, gamma=DireccionGamma.GAMMA_90)


def test_cn_vertiente_unica_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        cn_vertiente_unica(theta=50.0, gamma=G0)


# --- Fig. 2.4-5: dos aguas --------------------------------------------------


def test_cn_dos_aguas_punto_tabulado():
    casos = cn_dos_aguas(theta=30.0)
    assert (casos.caso_a.cnw, casos.caso_a.cnl) == (1.3, 0.3)
    assert (casos.caso_b.cnw, casos.caso_b.cnl) == (-0.1, -0.9)


def test_cn_dos_aguas_con_bloqueo():
    casos = cn_dos_aguas(theta=7.5, bloqueo=True)
    assert (casos.caso_a.cnw, casos.caso_a.cnl) == (-1.6, -1.0)
    assert (casos.caso_b.cnw, casos.caso_b.cnl) == (-0.9, -1.7)


def test_cn_dos_aguas_theta_menor_7_5_delega_en_vertiente_unica_0():
    casos = cn_dos_aguas(theta=2.0)
    casos_vu = cn_vertiente_unica(theta=0.0, gamma=G0)
    assert casos == casos_vu


# --- Fig. 2.4-6: dos aguas con diedro negativo ------------------------------


def test_cn_dos_aguas_diedro_negativo_punto_tabulado():
    casos = cn_dos_aguas_diedro_negativo(theta=22.5)
    assert (casos.caso_a.cnw, casos.caso_a.cnl) == pytest.approx((-1.1, -0.1))
    assert (casos.caso_b.cnw, casos.caso_b.cnl) == pytest.approx((-0.1, 0.8))


def test_cn_dos_aguas_diedro_negativo_theta_menor_7_5_delega():
    casos = cn_dos_aguas_diedro_negativo(theta=1.0, bloqueo=True)
    casos_vu = cn_vertiente_unica(theta=0.0, gamma=G0, bloqueo=True)
    assert casos == casos_vu


# --- Fig. 2.4-7: viento paralelo a la generatriz ---------------------------


def test_banda_distancia_paralela():
    assert banda_distancia_paralela(x=1.0, h=2.0) == BandaDistanciaParalelo.X_MENOR_IGUAL_H
    assert banda_distancia_paralela(x=3.0, h=2.0) == BandaDistanciaParalelo.H_A_2H
    assert banda_distancia_paralela(x=5.0, h=2.0) == BandaDistanciaParalelo.MAYOR_2H


def test_cn_paralelo_generatriz_puntos_tabulados():
    casos = cn_paralelo_generatriz(BandaDistanciaParalelo.X_MENOR_IGUAL_H)
    assert (casos.caso_a, casos.caso_b) == (-0.8, 0.8)

    casos_con = cn_paralelo_generatriz(BandaDistanciaParalelo.H_A_2H, bloqueo=True)
    assert (casos_con.caso_a, casos_con.caso_b) == (-0.9, 0.5)

    casos_lejos = cn_paralelo_generatriz(BandaDistanciaParalelo.MAYOR_2H, bloqueo=True)
    assert (casos_lejos.caso_a, casos_lejos.caso_b) == (-0.6, 0.3)


def test_banda_distancia_paralela_valores_invalidos():
    with pytest.raises(ValueError):
        banda_distancia_paralela(x=-1.0, h=2.0)
    with pytest.raises(ValueError):
        banda_distancia_paralela(x=1.0, h=0.0)


# --- Ensamblado: Ec. (2.4-3) -------------------------------------------------


def test_presion_de_cn_ecuacion_2_4_3():
    casos = cn_vertiente_unica(theta=0.0, gamma=G0)  # caso_a.cnw = 1.2
    p = presion_de_cn(qh=500.0, g=0.85, cn=casos.caso_a.cnw)
    assert p == pytest.approx(500.0 * 0.85 * 1.2)


def test_presion_de_cn_qh_invalido():
    with pytest.raises(ValueError):
        presion_de_cn(qh=0.0, g=0.85, cn=1.2)
