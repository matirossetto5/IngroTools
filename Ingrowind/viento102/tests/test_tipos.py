"""Tests de validación de ``PlantaEdificio`` / ``GeometriaEdificio``
(``viento102/edificio_sprfv/tipos.py``).

En particular, cubre el tope superior de theta agregado tras el
análisis de bugs de la sesión: antes solo se validaba theta >= 0, sin
techo -- un typo como theta=150 (en vez de 15) pasaba sin error y
producía un reporte "válido" con Cp de la rama de alta pendiente
saturada (Fig. 2.4-1, Cp=0,01*theta acotado a 0,8 para theta>80°),
sin ningún aviso de que el ángulo no corresponde a una cubierta real.
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.tipos import GeometriaEdificio, PlantaEdificio


def test_planta_edificio_rechaza_dimensiones_no_positivas():
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=0.0, dimension_normal_cumbrera=20.0, h=8.0, theta=15.0)
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=-5.0, h=8.0, theta=15.0)
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=0.0, theta=15.0)


def test_planta_edificio_rechaza_theta_negativo():
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=-1.0)


def test_planta_edificio_rechaza_theta_mayor_o_igual_90():
    """theta >= 90° no corresponde a una cubierta a dos aguas (Art. 1.3) --
    caso típico de error de tipeo (p. ej. 150 en vez de 15)."""
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=90.0)
    with pytest.raises(ValueError):
        PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=150.0)


def test_planta_edificio_acepta_theta_justo_debajo_de_90():
    planta = PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=89.9)
    assert planta.theta == pytest.approx(89.9)


def test_geometria_edificio_rechaza_theta_mayor_o_igual_90():
    with pytest.raises(ValueError):
        GeometriaEdificio(B=20.0, L=40.0, h=8.0, theta=90.0)
