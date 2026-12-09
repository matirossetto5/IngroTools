"""Tests del Bloque 1b: factor topográfico Kzt (CIRSOC 102-25, Art. 1.8,
Figura 1.8-1).

Los valores esperados de K1, K2 y K3 se tomaron de la tabla
"Multiplicadores topográficos" (primer bloque de la Figura 1.8-1, página
37 del PDF), verificada reproduciéndola con la fórmula y los parámetros
(gamma, mu, K1/(H/Lh)) de la segunda tabla "Parámetros para aumento de la
velocidad sobre colinas y escarpas" (página 38). Se confirmó que esa
tabla genérica coincide exactamente con el cálculo a Exposición C (ver
nota de interpretación normativa en topografia.py), por eso los tests de
K1 fijan Exposición C.
"""

from __future__ import annotations

import math

import pytest

from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.edificio_sprfv.topografia import (
    DatosTopograficos,
    FormaTopografica,
    PosicionCresta,
    calcular_k1,
    calcular_k2,
    calcular_k3,
    calcular_kzt,
    cumple_condiciones_efectos_topograficos,
)


def _datos(forma, H, Lh, x=0.0, posicion=PosicionCresta.BARLOVENTO, z=0.0, zona_valida=True):
    return DatosTopograficos(
        forma=forma,
        ubicado_en_zona_valida=zona_valida,
        H=H,
        Lh=Lh,
        x=x,
        posicion=posicion,
        z=z,
    )


# --- K1: tabla "Multiplicadores topográficos", columna K1 -----------------


@pytest.mark.parametrize(
    "forma, h_lh, esperado",
    [
        (FormaTopografica.LOMA_BIDIMENSIONAL, 0.20, 0.29),
        (FormaTopografica.ESCARPA_BIDIMENSIONAL, 0.20, 0.17),
        (FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA, 0.20, 0.21),
        (FormaTopografica.LOMA_BIDIMENSIONAL, 0.30, 0.43),
        (FormaTopografica.ESCARPA_BIDIMENSIONAL, 0.30, 0.26),
        (FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA, 0.30, 0.32),
        (FormaTopografica.LOMA_BIDIMENSIONAL, 0.50, 0.72),
        (FormaTopografica.ESCARPA_BIDIMENSIONAL, 0.50, 0.43),
        (FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA, 0.50, 0.53),
    ],
)
def test_k1_coincide_con_tabla_generica_a_exposicion_c(forma, h_lh, esperado):
    datos = _datos(forma, H=h_lh, Lh=1.0)  # H/Lh = h_lh con Lh=1
    k1 = calcular_k1(datos, CategoriaExposicion.C)
    assert k1 == pytest.approx(esperado, abs=0.006)


def test_k1_depende_de_la_exposicion_a_diferencia_de_la_tabla_generica():
    """Verifica explícitamente la discrepancia documentada: K1 difiere
    entre B, C y D para el mismo H/Lh (Figura 1.8-1, segunda tabla)."""
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=0.30, Lh=1.0)
    k1_b = calcular_k1(datos, CategoriaExposicion.B)
    k1_c = calcular_k1(datos, CategoriaExposicion.C)
    k1_d = calcular_k1(datos, CategoriaExposicion.D)
    assert k1_b == pytest.approx(1.30 * 0.30)
    assert k1_c == pytest.approx(1.45 * 0.30)
    assert k1_d == pytest.approx(1.55 * 0.30)
    assert k1_b < k1_c < k1_d


# --- K2: tabla "Multiplicadores topográficos", columna K2 ------------------


@pytest.mark.parametrize(
    "x_lh, esperado_sotavento, esperado_otros",
    [
        (0.50, 0.88, 0.67),
        (1.00, 0.75, 0.33),
        (2.00, 0.50, 0.00),
    ],
)
def test_k2_escarpa_sotavento_vs_todos_los_otros_casos(x_lh, esperado_sotavento, esperado_otros):
    # Columna "Escarpa bidim." (mu_sotavento = 4,0)
    datos_escarpa = _datos(
        FormaTopografica.ESCARPA_BIDIMENSIONAL, H=0.3, Lh=1.0, x=x_lh, posicion=PosicionCresta.SOTAVENTO
    )
    assert calcular_k2(datos_escarpa) == pytest.approx(esperado_sotavento, abs=0.006)

    # Columna "Todos los otros casos" (mu = 1,5): barlovento en cualquier
    # forma, o sotavento en loma/colina.
    datos_otros = _datos(
        FormaTopografica.LOMA_BIDIMENSIONAL, H=0.3, Lh=1.0, x=x_lh, posicion=PosicionCresta.BARLOVENTO
    )
    assert calcular_k2(datos_otros) == pytest.approx(esperado_otros, abs=0.006)


def test_k2_nunca_negativo():
    datos = _datos(
        FormaTopografica.LOMA_BIDIMENSIONAL, H=0.3, Lh=1.0, x=10.0, posicion=PosicionCresta.BARLOVENTO
    )
    assert calcular_k2(datos) == 0.0


# --- K3: tabla "Multiplicadores topográficos", columna K3 ------------------


@pytest.mark.parametrize(
    "z_lh, loma, escarpa, colina",
    [
        (0.10, 0.74, 0.78, 0.67),
        (0.50, 0.22, 0.29, 0.14),
    ],
)
def test_k3_por_forma(z_lh, loma, escarpa, colina):
    d_loma = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=0.3, Lh=1.0, z=z_lh)
    d_escarpa = _datos(FormaTopografica.ESCARPA_BIDIMENSIONAL, H=0.3, Lh=1.0, z=z_lh)
    d_colina = _datos(
        FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA, H=0.3, Lh=1.0, z=z_lh
    )
    assert calcular_k3(d_loma) == pytest.approx(loma, abs=0.006)
    assert calcular_k3(d_escarpa) == pytest.approx(escarpa, abs=0.006)
    assert calcular_k3(d_colina) == pytest.approx(colina, abs=0.006)


# --- Art. 1.8.1: condiciones de aplicación ---------------------------------


def test_no_cumple_por_ubicacion_fuera_de_zona_valida():
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=30, Lh=100, zona_valida=False)
    assert not cumple_condiciones_efectos_topograficos(datos, CategoriaExposicion.C)


def test_no_cumple_por_h_sobre_lh_menor_a_0_2():
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=10, Lh=100)  # H/Lh = 0,10
    assert not cumple_condiciones_efectos_topograficos(datos, CategoriaExposicion.C)


def test_altura_minima_20m_para_exposicion_b():
    """Art. 1.8.1, condición 3: H >= 20 m para Exposición B."""
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=15, Lh=50)  # H/Lh=0,30, H=15<20
    assert not cumple_condiciones_efectos_topograficos(datos, CategoriaExposicion.B)
    datos_ok = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=20, Lh=66.7)
    assert cumple_condiciones_efectos_topograficos(datos_ok, CategoriaExposicion.B)


def test_altura_minima_5m_para_exposicion_c_y_d():
    """Art. 1.8.1, condición 3: H >= 5 m para Exposición C y D."""
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=4, Lh=15)  # H/Lh=0,267, H=4<5
    assert not cumple_condiciones_efectos_topograficos(datos, CategoriaExposicion.C)
    assert not cumple_condiciones_efectos_topograficos(datos, CategoriaExposicion.D)
    datos_ok = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=5, Lh=20)
    assert cumple_condiciones_efectos_topograficos(datos_ok, CategoriaExposicion.C)
    assert cumple_condiciones_efectos_topograficos(datos_ok, CategoriaExposicion.D)


# --- Kzt: ensamblado final --------------------------------------------------


def test_kzt_es_1_si_no_hay_datos_topograficos():
    assert calcular_kzt(None, CategoriaExposicion.C) == 1.0


def test_kzt_es_1_si_no_cumple_condiciones_art_1_8_1():
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=10, Lh=100)  # H/Lh=0,10 < 0,2
    assert calcular_kzt(datos, CategoriaExposicion.C) == 1.0


def test_kzt_formula_1_8_1_en_la_cresta():
    """En la cresta (x=0, z=0): K2=K3=1, Kzt = (1+K1)^2 (Ec. 1.8-1)."""
    datos = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=30, Lh=100, x=0.0, z=0.0)  # H/Lh=0,30
    k1_esperado = 1.45 * 0.30  # Exposición C
    kzt = calcular_kzt(datos, CategoriaExposicion.C)
    assert kzt == pytest.approx((1 + k1_esperado) ** 2, rel=1e-6)


def test_nota_2_tope_h_sobre_lh_en_0_5_para_k1():
    """Nota 2 de la Figura 1.8-1: para H/Lh > 0,5 se adopta H/Lh = 0,5
    para K1."""
    datos_limite = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=50, Lh=100)  # H/Lh=0,50
    datos_excedido = _datos(FormaTopografica.LOMA_BIDIMENSIONAL, H=80, Lh=100)  # H/Lh=0,80
    k1_limite = calcular_k1(datos_limite, CategoriaExposicion.C)
    k1_excedido = calcular_k1(datos_excedido, CategoriaExposicion.C)
    assert k1_limite == pytest.approx(k1_excedido)
    assert k1_excedido == pytest.approx(1.45 * 0.5)


def test_nota_2_sustituye_lh_por_2h_en_k2_y_k3_cuando_h_sobre_lh_excede_0_5():
    datos = _datos(
        FormaTopografica.LOMA_BIDIMENSIONAL, H=80, Lh=100, x=40.0, z=20.0
    )  # H/Lh = 0,80 -> Lh_efectivo = 2*80 = 160
    k2 = calcular_k2(datos)
    k3 = calcular_k3(datos)
    assert k2 == pytest.approx(1 - 40.0 / (1.5 * 160.0))
    assert k3 == pytest.approx(math.exp(-3.0 * 20.0 / 160.0))


# --- evaluar_kzt: detalle para el asistente de la interfaz --------------------------------------------
def test_evaluar_kzt_coincide_con_calcular_kzt_y_detalla_los_factores():
    from viento102.edificio_sprfv.topografia import evaluar_kzt
    datos = DatosTopograficos(FormaTopografica.LOMA_BIDIMENSIONAL, True, H=30.0, Lh=100.0, x=20.0,
                              posicion=PosicionCresta.BARLOVENTO, z=8.0)
    ev = evaluar_kzt(datos, CategoriaExposicion.C)
    assert ev.aplica and ev.motivos == ()
    assert ev.kzt == pytest.approx(calcular_kzt(datos, CategoriaExposicion.C))
    assert ev.kzt == pytest.approx((1 + ev.k1 * ev.k2 * ev.k3) ** 2)
    assert ev.h_sobre_lh == pytest.approx(0.3) and ev.lh_efectivo == 100.0


def test_evaluar_kzt_condiciones_que_fallan_dan_kzt_1():
    from viento102.edificio_sprfv.topografia import evaluar_kzt
    datos = DatosTopograficos(FormaTopografica.ESCARPA_BIDIMENSIONAL, False, H=10.0, Lh=100.0, x=0.0,
                              posicion=PosicionCresta.BARLOVENTO, z=5.0)
    ev = evaluar_kzt(datos, CategoriaExposicion.B)
    assert not ev.aplica and len(ev.motivos) == 3 and ev.kzt == 1.0       # cond. 1, 2 (H/Lh = 0,1) y 3 (H < 20 m en B)
    assert ev.k1 > 0                                                      # los factores se informan igual


def test_evaluar_kzt_nota_2_y_fuera_de_influencia():
    from viento102.edificio_sprfv.topografia import evaluar_kzt
    datos = DatosTopograficos(FormaTopografica.LOMA_BIDIMENSIONAL, True, H=40.0, Lh=40.0, x=500.0,
                              posicion=PosicionCresta.SOTAVENTO, z=0.0)
    ev = evaluar_kzt(datos, CategoriaExposicion.C)
    assert ev.h_sobre_lh == 0.5 and ev.lh_efectivo == 80.0
    assert ev.k2 == 0.0 and ev.kzt == 1.0
    assert any("Nota 2" in n for n in ev.notas) and any("K2 = 0" in n for n in ev.notas)
