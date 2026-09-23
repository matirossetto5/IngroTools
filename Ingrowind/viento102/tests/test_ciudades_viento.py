"""Tests de la tabla de velocidades básicas por ciudad (Figura 1.5-1D,
CIRSOC 102-25, pág. 41 del PDF). Valores verificados renderizando la
página a 300 dpi (ver docstring de ``ciudades_viento.py``).
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo


def test_buenos_aires_categoria_ii():
    """Fila 'BUENOS AIRES' de la Figura 1.5-1D: columna II = 55,1 m/s."""
    assert v_por_ciudad("Buenos Aires", CategoriaRiesgo.II) == pytest.approx(55.1)


def test_comodoro_rivadavia_es_la_mas_ventosa():
    """Comodoro Rivadavia tiene los 3 valores más altos de toda la tabla
    (77,1 / 82,7 / 88,7 m/s) -- caso de referencia fácil de verificar a
    ojo contra la imagen de la página."""
    assert v_por_ciudad("Comodoro Rivadavia", CategoriaRiesgo.I) == pytest.approx(77.1)
    assert v_por_ciudad("Comodoro Rivadavia", CategoriaRiesgo.II) == pytest.approx(82.7)
    assert v_por_ciudad("Comodoro Rivadavia", CategoriaRiesgo.III) == pytest.approx(88.7)


def test_san_salvador_de_jujuy_es_la_menos_ventosa():
    """San Salvador de Jujuy tiene el valor mínimo de la tabla en
    Categoría I: 38,8 m/s."""
    assert v_por_ciudad("San Salvador de Jujuy", CategoriaRiesgo.I) == pytest.approx(38.8)


def test_categorias_iii_y_iv_comparten_columna():
    """La Figura 1.5-1D trae una sola columna 'III y IV' -- ambas
    categorías deben devolver el mismo valor (consistente con
    ``velocidad_basica.figura_mapa_viento``, que también las combina en
    la Figura 1.5-1B)."""
    assert v_por_ciudad("Rosario", CategoriaRiesgo.III) == v_por_ciudad("Rosario", CategoriaRiesgo.IV)


def test_mendoza_categoria_i():
    """Fila 'MENDOZA': columna I = 44,6 m/s (mínimo de la tabla salvo Salta y Jujuy)."""
    assert v_por_ciudad("Mendoza", CategoriaRiesgo.I) == pytest.approx(44.6)


def test_ciudad_desconocida_levanta_keyerror():
    with pytest.raises(KeyError):
        v_por_ciudad("Villa Imaginaria", CategoriaRiesgo.II)


def test_ciudades_disponibles_incluye_29_localidades():
    """La Figura 1.5-1D lista 29 filas (capitales de provincia + Comodoro
    Rivadavia, Mar del Plata, Rawson, Ushuaia y Viedma)."""
    assert len(ciudades_disponibles()) == 29
    assert "Córdoba" in ciudades_disponibles()
