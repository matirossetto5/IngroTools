"""Tests del Bloque 2c: C&R de Edificio, Parte 4 (accesorios, Arts. 5.6
a 5.8), CIRSOC 102-25.

A diferencia de las Partes 1-3, esta Parte no aporta coeficientes de
presión propios: los tests verifican el ensamblado de las expresiones
(5.6-1), (5.7-1) y la división por área del Art. 5.8, reutilizando GCp
ya verificados de los bloques anteriores como entrada.
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import ZonaCubierta, ZonaPared, gcp_pared
from viento102.edificio_cr.parte4_accesorios import (
    calcular_gcp_voladizo,
    calcular_presion_cubierta_equipo_sobre_techo,
    calcular_presion_pared_equipo_sobre_techo,
    calcular_presion_parapeto,
    calcular_presion_voladizo,
)


# --- Art. 5.6: Parapetos -------------------------------------------------


def test_calcular_presion_parapeto_caso_a():
    # Caso A: presión + de pared a barlovento, presión - de zona de
    # cubierta (borde/esquina) a sotavento.
    qp = 1600.0
    gcp_barlovento = gcp_pared(ZonaPared.ZONA_4, area_m2=1.0, theta=90.0).positivo  # 1,0
    gcp_sotavento_cubierta = -1.4  # succión de zona de cubierta, valor de ejemplo
    gcpi = 0.18
    resultado = calcular_presion_parapeto(qp, gcp_barlovento, gcp_sotavento_cubierta, gcpi)
    assert resultado.barlovento == pytest.approx(qp * (gcp_barlovento - gcpi))
    assert resultado.sotavento == pytest.approx(qp * (gcp_sotavento_cubierta - gcpi))
    assert resultado.neta == pytest.approx(resultado.barlovento - resultado.sotavento)


def test_calcular_presion_parapeto_neta_es_suma_de_efectos():
    # barlovento empuja hacia sotavento (+), sotavento succiona también
    # hacia sotavento (-): la neta debe ser mayor en magnitud que cada
    # una por separado.
    qp = 1000.0
    resultado = calcular_presion_parapeto(qp, gcp_barlovento=0.9, gcp_sotavento=-1.1, gcpi=0.0)
    assert resultado.barlovento == pytest.approx(900.0)
    assert resultado.sotavento == pytest.approx(-1100.0)
    assert resultado.neta == pytest.approx(2000.0)


def test_calcular_presion_parapeto_gcpi_se_resta_en_ambas_caras():
    qp = 1000.0
    con_gcpi = calcular_presion_parapeto(qp, gcp_barlovento=0.9, gcp_sotavento=-1.1, gcpi=0.5)
    assert con_gcpi.barlovento == pytest.approx(1000.0 * (0.9 - 0.5))
    assert con_gcpi.sotavento == pytest.approx(1000.0 * (-1.1 - 0.5))


# --- Art. 5.7: Voladizos de cubierta --------------------------------------


def test_calcular_gcp_voladizo_resta_el_positivo_de_pared():
    gcp_superior = -1.4  # ejemplo: zona 1 de cubierta a dos aguas
    gcp_inferior = gcp_pared(ZonaPared.ZONA_4, area_m2=1.0, theta=90.0).positivo  # 1,0
    assert calcular_gcp_voladizo(gcp_superior, gcp_inferior) == pytest.approx(-2.4)


def test_calcular_presion_voladizo_gcpi_cero_por_defecto():
    qh = 1200.0
    gcp_total = -2.5
    assert calcular_presion_voladizo(qh, gcp_total) == pytest.approx(qh * gcp_total)


def test_calcular_presion_voladizo_con_gcpi_explicito():
    qh = 1200.0
    gcp_total = -2.5
    gcpi = 0.18
    assert calcular_presion_voladizo(qh, gcp_total, gcpi) == pytest.approx(qh * (gcp_total - gcpi))


def test_calcular_gcp_voladizo_ejemplo_reglamento_zona_3_cuatro_aguas():
    # Ejemplo textual del comentario C 5.3 (Bloque 2a): zona 3 de
    # cubierta a cuatro aguas 27°, GCp=-2,0 (A=0,9m2); GCp de pared
    # zona 4 = +1,0 (A=0,9m2) -> GCp de sustentación total = -3,0
    # (reproducido literalmente del reglamento).
    gcp_total = calcular_gcp_voladizo(gcp_superficie_superior=-2.0, gcp_superficie_inferior_pared=1.0)
    assert gcp_total == pytest.approx(-3.0)


# --- Art. 5.8: Equipamiento sobre techos ----------------------------------


def test_calcular_presion_pared_equipo_sobre_techo():
    assert calcular_presion_pared_equipo_sobre_techo(fuerza_lateral_n=4500.0, area_pared_m2=3.0) == pytest.approx(
        1500.0
    )


def test_calcular_presion_pared_equipo_rechaza_area_no_positiva():
    with pytest.raises(ValueError):
        calcular_presion_pared_equipo_sobre_techo(1000.0, 0.0)


def test_calcular_presion_cubierta_equipo_sobre_techo():
    assert calcular_presion_cubierta_equipo_sobre_techo(
        fuerza_vertical_n=6000.0, area_proyectada_m2=4.0
    ) == pytest.approx(1500.0)


def test_calcular_presion_cubierta_equipo_rechaza_area_no_positiva():
    with pytest.raises(ValueError):
        calcular_presion_cubierta_equipo_sobre_techo(1000.0, -1.0)
