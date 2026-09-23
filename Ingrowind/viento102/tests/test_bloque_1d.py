"""Tests del Bloque 1d: presión dinámica qz/qh y Tabla 1.13-1 (CIRSOC
102-25, Art. 1.13), más el factor de altitud Ke (Art. 1.12) que la
fórmula de qz necesita.

Los valores esperados de Kz se tomaron de la Tabla 1.13-1 "Coeficientes
de exposición para la presión dinámica, Kh y Kz" (Cap. 1, pág. 60 del
PDF), transcripta directamente (no reconstruida de memoria).
"""

from __future__ import annotations

import math

import pytest

from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.presion_dinamica import (
    KZ_MAXIMO,
    calcular_kz,
    calcular_presion_dinamica,
    calcular_qh,
    calcular_qz,
)
from viento102.edificio_sprfv.tipos import CategoriaExposicion


# --- Art. 1.13.1, Tabla 1.13-1: coeficiente de exposición Kz ---------------


@pytest.mark.parametrize(
    "z, categoria, esperado",
    [
        (10, CategoriaExposicion.B, 0.71),
        (30, CategoriaExposicion.B, 0.95),
        (100, CategoriaExposicion.B, 1.30),
        (10, CategoriaExposicion.C, 1.00),
        (30, CategoriaExposicion.C, 1.25),
        (150, CategoriaExposicion.C, 1.74),
        (10, CategoriaExposicion.D, 1.19),
        (50, CategoriaExposicion.D, 1.57),
        (150, CategoriaExposicion.D, 1.90),
    ],
)
def test_kz_coincide_con_tabla_1_13_1(z, categoria, esperado):
    assert calcular_kz(z, categoria) == pytest.approx(esperado, abs=0.006)


def test_kz_en_z_menor_a_5m_usa_perfil_truncado():
    """Tabla 1.13-1, fila '0-5': el valor es constante por debajo de
    5 m (Nota 1, Ec. C 1.13-2a)."""
    kz_en_0 = calcular_kz(0.0, CategoriaExposicion.B)
    kz_en_5 = calcular_kz(5.0, CategoriaExposicion.B)
    assert kz_en_0 == pytest.approx(kz_en_5)
    assert kz_en_0 == pytest.approx(0.59, abs=0.006)


def test_kz_tope_2_41_por_encima_de_zg():
    """Nota 1, Ec. C 1.13-2b: Kz = 2,41 constante para zg < z <= 1000 m.
    zg(B) = 1000 m (Tabla 1.9-1), así que z=1000 debe dar el tope."""
    assert calcular_kz(1000.0, CategoriaExposicion.B) == pytest.approx(KZ_MAXIMO)
    # Exposición D: zg = 590 m -> a 700 m ya debe estar en el tope.
    assert calcular_kz(700.0, CategoriaExposicion.D) == pytest.approx(KZ_MAXIMO)


def test_kz_rechaza_altura_mayor_a_1000m():
    with pytest.raises(ValueError):
        calcular_kz(1500.0, CategoriaExposicion.C)


def test_kz_rechaza_altura_negativa():
    with pytest.raises(ValueError):
        calcular_kz(-1.0, CategoriaExposicion.C)


def test_kz_tope_2_41_es_el_de_la_edicion_2025_no_2_01():
    """Verifica explícitamente el cambio respecto de CIRSOC 102-2005
    (tope Kz=2,01) que señala el prompt de arranque."""
    assert KZ_MAXIMO == 2.41
    assert KZ_MAXIMO != 2.01


# --- Art. 1.12, Tabla 1.12-1: factor de altitud Ke --------------------------


@pytest.mark.parametrize(
    "altitud, esperado",
    [
        (0, 1.00),
        (900, 0.90),
        (1800, 0.80),
    ],
)
def test_ke_coincide_con_tabla_1_12_1(altitud, esperado):
    assert calcular_ke(altitud) == pytest.approx(esperado, abs=0.008)


def test_ke_aproximacion_conservadora_es_1():
    assert calcular_ke(1200.0, usar_aproximacion_conservadora=True) == 1.0


def test_ke_bajo_nivel_del_mar_da_mayor_a_1():
    """Comentario Art. 1.12: bajo el nivel del mar Ke > 1 (más denso);
    usar Ke=1 ahí es 'ligeramente no conservador'."""
    assert calcular_ke(-100.0) > 1.0


# --- Art. 1.13.2: presión dinámica qz / qh ----------------------------------


def test_presion_dinamica_formula_1_13_1():
    """Ec. 1.13-1: q = 0,613 * Kz * Kzt * Kd * Ke * V^2."""
    q = calcular_presion_dinamica(kz=1.0, kzt=1.0, kd=0.85, ke=1.0, v=45.0)
    assert q == pytest.approx(0.613 * 1.0 * 1.0 * 0.85 * 1.0 * 45.0**2)


def test_qz_combina_kz_y_formula_correctamente():
    v, kzt, kd, ke = 45.0, 1.0, 0.85, 1.0
    z, categoria = 30.0, CategoriaExposicion.C
    qz = calcular_qz(z, v, kzt, kd, ke, categoria)
    kz_esperado = calcular_kz(z, categoria)
    assert qz == pytest.approx(0.613 * kz_esperado * kzt * kd * ke * v**2)


def test_qh_es_qz_evaluada_en_h():
    """Art. 1.13.2: 'qh = qz evaluada... usando Kz a la altura media de
    cubierta', es decir qh = qz(z=h)."""
    h, v, kzt, kd, ke = 30.0, 45.0, 1.0, 0.85, 1.0
    categoria = CategoriaExposicion.C
    qh = calcular_qh(h, v, kzt, kd, ke, categoria)
    qz_en_h = calcular_qz(h, v, kzt, kd, ke, categoria)
    assert qh == pytest.approx(qz_en_h)
