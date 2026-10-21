"""Tests del Bloque 2a (Fase 1): C&R de Edificio, paredes y cubiertas
planas/dos aguas/cuatro aguas, h<=20 m (CIRSOC 102-25, Cap. 5, Parte 1).

Los valores esperados se transcribieron directamente del texto extraído
del PDF (Tablas C 5.3-1 a C 5.3-8, págs. Cap.5-142 a 146) y de las
imágenes de las Figuras 5.3-1, 5.3-1A y 5.3-2A (págs. 184, 185, 186 del
PDF), no de memoria. Ver ESTADO_PROYECTO.md, sección 5 y 9.
"""

from __future__ import annotations

import pytest

from viento102.edificio_cr.coeficientes_presion_cr import (
    FormaCubierta,
    ZonaCubierta,
    ZonaPared,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_cuatro_aguas_inclinada,
    gcp_cubierta_dos_aguas_inclinada,
    gcp_pared,
)
from viento102.edificio_cr.ensamblado_cr import (
    PRESION_MINIMA_CR_N_M2,
    aplicar_presion_minima,
    calcular_presion_cr,
)
from viento102.edificio_cr.zonificacion import calcular_a
from viento102.edificio_sprfv.tipos import PlantaEdificio


# --- Paredes (Fig. 5.3-1 / Tabla C 5.3-1) -------------------------------


def test_gcp_pared_zona4_puntos_tabulados_sin_reduccion():
    # theta=90 (pared vertical "pura", sin reducción de Nota 5)
    caso_a1 = gcp_pared(ZonaPared.ZONA_4, area_m2=1.0, theta=90.0)
    assert caso_a1.positivo == pytest.approx(1.0)
    assert caso_a1.negativo == pytest.approx(-1.1)

    caso_a50 = gcp_pared(ZonaPared.ZONA_4, area_m2=50.0, theta=90.0)
    assert caso_a50.positivo == pytest.approx(0.7)
    assert caso_a50.negativo == pytest.approx(-0.8)


def test_gcp_pared_zona5_puntos_tabulados_sin_reduccion():
    caso_a1 = gcp_pared(ZonaPared.ZONA_5, area_m2=1.0, theta=90.0)
    assert caso_a1.negativo == pytest.approx(-1.4)

    caso_a100 = gcp_pared(ZonaPared.ZONA_5, area_m2=100.0, theta=90.0)
    assert caso_a100.negativo == pytest.approx(-0.8)  # saturado, A>50


def test_gcp_pared_reduccion_10_porciento_theta_menor_igual_10():
    # Nota 5, Fig. 5.3-1: reducir 10% cuando theta<=10°.
    sin_reduccion = gcp_pared(ZonaPared.ZONA_4, area_m2=1.0, theta=90.0)
    con_reduccion = gcp_pared(ZonaPared.ZONA_4, area_m2=1.0, theta=7.0)
    assert con_reduccion.positivo == pytest.approx(sin_reduccion.positivo * 0.9)
    assert con_reduccion.negativo == pytest.approx(sin_reduccion.negativo * 0.9)


def test_gcp_pared_interpolacion_log_area():
    # A=1 -> -1,1; A=50 -> -0,8 (zona 4). Punto medio en log10: A=sqrt(50).
    import math

    a_medio = math.sqrt(50.0)
    caso = gcp_pared(ZonaPared.ZONA_4, area_m2=a_medio, theta=90.0)
    assert caso.negativo == pytest.approx((-1.1 + -0.8) / 2)


# --- Cubierta plana/dos-cuatro aguas theta<=7° (Fig. 5.3-2A / Tabla C 5.3-2) --


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubierta.ZONA_1_PRIMA, 10.0, -0.9),
        (ZonaCubierta.ZONA_1_PRIMA, 100.0, -0.4),
        (ZonaCubierta.ZONA_1, 1.0, -1.7),
        (ZonaCubierta.ZONA_1, 50.0, -1.0),
        (ZonaCubierta.ZONA_2, 1.0, -2.3),
        (ZonaCubierta.ZONA_2, 50.0, -1.4),
        (ZonaCubierta.ZONA_3, 1.0, -3.2),
        (ZonaCubierta.ZONA_3, 50.0, -1.4),
    ],
)
def test_gcp_cubierta_baja_pendiente_sin_voladizo_negativo(zona, area_m2, esperado):
    caso = gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=False)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_cubierta_baja_pendiente_positivo():
    assert gcp_cubierta_baja_pendiente(ZonaCubierta.ZONA_1, 1.0).positivo == pytest.approx(0.3)
    assert gcp_cubierta_baja_pendiente(ZonaCubierta.ZONA_1, 10.0).positivo == pytest.approx(0.2)


@pytest.mark.parametrize(
    "zona, area_m2, esperado",
    [
        (ZonaCubierta.ZONA_1_PRIMA, 1.0, -1.7),
        (ZonaCubierta.ZONA_1_PRIMA, 10.0, -1.6),
        (ZonaCubierta.ZONA_1_PRIMA, 50.0, -1.0),
        (ZonaCubierta.ZONA_1, 10.0, -1.6),  # Nota 7: zonas 1 y 1' iguales con voladizo
        (ZonaCubierta.ZONA_2, 1.0, -2.3),
        (ZonaCubierta.ZONA_2, 50.0, -1.1),
        (ZonaCubierta.ZONA_3, 1.0, -3.2),
        (ZonaCubierta.ZONA_3, 50.0, -1.1),
    ],
)
def test_gcp_cubierta_baja_pendiente_con_voladizo_negativo(zona, area_m2, esperado):
    caso = gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=True)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_cubierta_baja_pendiente_zona_invalida_sin_voladizo():
    # No aplica para zona inexistente pasada mal (defensivo: todas las
    # zonas del enum están cubiertas, este test documenta que no rompe).
    for zona in ZonaCubierta:
        gcp_cubierta_baja_pendiente(zona, 5.0, con_voladizo=False)


# --- Cubierta a dos aguas, theta>7° (Figs. 5.3-2B/C/D) ------------------


@pytest.mark.parametrize(
    "theta, zona, area_m2, esperado",
    [
        # 7<theta<=20 (Tabla C 5.3-3)
        (15.0, ZonaCubierta.ZONA_1, 2.0, -2.0),
        (15.0, ZonaCubierta.ZONA_1, 30.0, -0.5),
        (15.0, ZonaCubierta.ZONA_2, 1.0, -2.7),
        (15.0, ZonaCubierta.ZONA_2, 20.0, -1.0),
        (15.0, ZonaCubierta.ZONA_3, 1.0, -3.6),
        (15.0, ZonaCubierta.ZONA_3, 10.0, -1.8),
        # 20<theta<=27 (Tabla C 5.3-4)
        (25.0, ZonaCubierta.ZONA_1, 1.0, -1.5),
        (25.0, ZonaCubierta.ZONA_1, 20.0, -0.8),
        (25.0, ZonaCubierta.ZONA_2, 1.0, -2.5),
        (25.0, ZonaCubierta.ZONA_2, 10.0, -1.2),
        (25.0, ZonaCubierta.ZONA_3, 1.0, -3.0),
        (25.0, ZonaCubierta.ZONA_3, 10.0, -1.4),
        # 27<theta<=45 (Tabla C 5.3-5)
        (40.0, ZonaCubierta.ZONA_1, 1.0, -1.8),
        (40.0, ZonaCubierta.ZONA_1, 10.0, -0.8),
        (40.0, ZonaCubierta.ZONA_2, 1.0, -2.0),
        (40.0, ZonaCubierta.ZONA_2, 20.0, -1.0),
        (40.0, ZonaCubierta.ZONA_3, 1.0, -2.5),
        (40.0, ZonaCubierta.ZONA_3, 20.0, -1.0),
    ],
)
def test_gcp_dos_aguas_inclinada_negativo(theta, zona, area_m2, esperado):
    caso = gcp_cubierta_dos_aguas_inclinada(theta, zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


@pytest.mark.parametrize(
    "theta, area_m2, esperado",
    [
        (15.0, 1.0, 0.6),
        (15.0, 20.0, 0.3),
        (25.0, 1.0, 0.6),
        (25.0, 20.0, 0.3),
        (40.0, 1.0, 0.9),
        (40.0, 20.0, 0.5),
    ],
)
def test_gcp_dos_aguas_inclinada_positivo(theta, area_m2, esperado):
    caso = gcp_cubierta_dos_aguas_inclinada(theta, ZonaCubierta.ZONA_1, area_m2)
    assert caso.positivo == pytest.approx(esperado)


def test_gcp_dos_aguas_inclinada_rechaza_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_inclinada(5.0, ZonaCubierta.ZONA_1, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_inclinada(50.0, ZonaCubierta.ZONA_1, 1.0)


def test_gcp_dos_aguas_inclinada_zona_1_prima_no_existe():
    with pytest.raises(ValueError):
        gcp_cubierta_dos_aguas_inclinada(15.0, ZonaCubierta.ZONA_1_PRIMA, 1.0)


# --- Cubierta a cuatro aguas, theta>7° (Figs. 5.3-2E/F/G) ---------------


@pytest.mark.parametrize(
    "theta, zona, area_m2, esperado",
    [
        # 7<theta<=20 (Tabla C 5.3-6)
        (15.0, ZonaCubierta.ZONA_1, 2.0, -1.8),
        (15.0, ZonaCubierta.ZONA_1, 20.0, -0.8),
        (15.0, ZonaCubierta.ZONA_2, 1.0, -2.4),
        (15.0, ZonaCubierta.ZONA_2, 20.0, -1.3),
        (15.0, ZonaCubierta.ZONA_3, 1.0, -2.6),
        (15.0, ZonaCubierta.ZONA_3, 20.0, -1.4),
        # 20<theta<=27 (Tabla C 5.3-7): zonas 2 y 3 comparten valor.
        (25.0, ZonaCubierta.ZONA_1, 1.0, -1.4),
        (25.0, ZonaCubierta.ZONA_1, 20.0, -0.8),
        (25.0, ZonaCubierta.ZONA_2, 1.0, -2.0),
        (25.0, ZonaCubierta.ZONA_2, 20.0, -1.0),
        (25.0, ZonaCubierta.ZONA_3, 1.0, -2.0),
        (25.0, ZonaCubierta.ZONA_3, 20.0, -1.0),
        # theta=45 exacto (Tabla C 5.3-8)
        (45.0, ZonaCubierta.ZONA_1, 1.0, -1.5),
        (45.0, ZonaCubierta.ZONA_1, 20.0, -0.7),
        (45.0, ZonaCubierta.ZONA_2, 1.0, -1.8),
        (45.0, ZonaCubierta.ZONA_2, 20.0, -0.8),
        (45.0, ZonaCubierta.ZONA_3, 1.0, -2.4),
        (45.0, ZonaCubierta.ZONA_3, 20.0, -1.0),
    ],
)
def test_gcp_cuatro_aguas_inclinada_negativo(theta, zona, area_m2, esperado):
    caso = gcp_cubierta_cuatro_aguas_inclinada(theta, zona, area_m2)
    assert caso.negativo == pytest.approx(esperado)


def test_gcp_cuatro_aguas_interpolacion_27_a_45():
    # theta=36 (punto medio 27-45): promedio de los valores evaluados en
    # F (27°) y G (45°), Zona 1, A=1: F=-1,4 ; G=-1,5 -> medio=-1,45.
    caso = gcp_cubierta_cuatro_aguas_inclinada(36.0, ZonaCubierta.ZONA_1, 1.0)
    assert caso.negativo == pytest.approx((-1.4 + -1.5) / 2)


def test_gcp_cuatro_aguas_inclinada_rechaza_theta_fuera_de_rango():
    with pytest.raises(ValueError):
        gcp_cubierta_cuatro_aguas_inclinada(5.0, ZonaCubierta.ZONA_1, 1.0)
    with pytest.raises(ValueError):
        gcp_cubierta_cuatro_aguas_inclinada(50.0, ZonaCubierta.ZONA_1, 1.0)


# --- Zonificación: distancia de borde 'a' (Fig. 5.3-1) ------------------


def test_calcular_a_caso_tipico():
    # Edificio 20x30 m, h=6 m: menor dim=20.
    # 10%*20=2,0 ; 0,4*6=2,4 -> min=2,0. Piso: max(4%*20,1)=0,8->1,0. a=2,0.
    planta = PlantaEdificio(dimension_cumbrera=30.0, dimension_normal_cumbrera=20.0, h=6.0, theta=20.0)
    assert calcular_a(planta) == pytest.approx(2.0)


def test_calcular_a_gobernada_por_piso_minimo():
    # Edificio muy chico: menor dim=4 m, h=3 m.
    # 10%*4=0,4 ; 0,4*3=1,2 -> min=0,4. Piso: max(4%*4,1)=1,0. a=1,0 (piso gobierna).
    planta = PlantaEdificio(dimension_cumbrera=10.0, dimension_normal_cumbrera=4.0, h=3.0, theta=10.0)
    assert calcular_a(planta) == pytest.approx(1.0)


def test_calcular_a_excepcion_acota_a_0_8h_y_nunca_lo_agranda():
    # menor dim=100 m (>90), theta=5 (<=7), h=8: base = max(min(10; 3,2); piso 4,0) = 4,0.
    # Tope 0,8h = 6,4 -> no actúa: a = 4,0 (igual que con theta=10°).
    planta = PlantaEdificio(dimension_cumbrera=150.0, dimension_normal_cumbrera=100.0, h=8.0, theta=5.0)
    assert calcular_a(planta) == pytest.approx(4.0)


def test_calcular_a_excepcion_actua_cuando_el_piso_supera_0_8h():
    # menor dim=100 m, h=4: piso 4% = 4,0 > 0,8h = 3,2 -> a = 3,2 (con theta>7 queda 4,0).
    chica = PlantaEdificio(dimension_cumbrera=150.0, dimension_normal_cumbrera=100.0, h=4.0, theta=5.0)
    assert calcular_a(chica) == pytest.approx(3.2)
    empinada = PlantaEdificio(dimension_cumbrera=150.0, dimension_normal_cumbrera=100.0, h=4.0, theta=10.0)
    assert calcular_a(empinada) == pytest.approx(4.0)


def test_calcular_a_sin_excepcion_si_theta_mayor_a_7():
    # Mismo edificio grande pero theta>7: no aplica la excepción, usa 0,4h.
    # 10%*100=10,0 ; 0,4*8=3,2 -> min=3,2. Piso: max(4%*100,1)=4,0 (piso gobierna).
    planta = PlantaEdificio(dimension_cumbrera=150.0, dimension_normal_cumbrera=100.0, h=8.0, theta=10.0)
    assert calcular_a(planta) == pytest.approx(4.0)


# --- Ensamblado (Ec. 5.3-1) y presión mínima (Art. 5.2.2) ---------------


def test_calcular_presion_cr():
    # qh=1200 N/m2, GCp=-1,4 (zona 3), GCpi=+0,18 (cerrado)
    p = calcular_presion_cr(qh=1200.0, gcp=-1.4, gcpi=0.18)
    assert p == pytest.approx(1200.0 * (-1.4 - 0.18))


def test_presion_minima_no_afecta_valor_ya_por_encima_del_piso():
    assert aplicar_presion_minima(-1500.0) == pytest.approx(-1500.0)
    assert aplicar_presion_minima(1000.0) == pytest.approx(1000.0)


def test_presion_minima_recorta_preservando_signo():
    assert aplicar_presion_minima(-300.0) == pytest.approx(-PRESION_MINIMA_CR_N_M2)
    assert aplicar_presion_minima(300.0) == pytest.approx(PRESION_MINIMA_CR_N_M2)


def test_presion_minima_caso_degenerado_cero():
    assert aplicar_presion_minima(0.0) == pytest.approx(PRESION_MINIMA_CR_N_M2)
