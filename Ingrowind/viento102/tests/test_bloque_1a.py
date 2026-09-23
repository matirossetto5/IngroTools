"""Tests del Bloque 1a: velocidad básica + mapa de riesgo + direccionalidad
+ exposición (CIRSOC 102-25, Arts. 1.5-1.7, 1.14 y Tablas 1.6-1, 1.9-1).

Cada caso cita el artículo/tabla del reglamento contra el que se verificó,
tal como lo pide el prompt de arranque (requisito no negociable 4).
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.constantes_terreno import obtener_constantes_exposicion
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.exposicion import clasificar_exposicion
from viento102.edificio_sprfv.tipos import CategoriaExposicion, CategoriaRiesgo
from viento102.edificio_sprfv.velocidad_basica import (
    figura_mapa_viento,
    validar_velocidad_basica,
)


# --- Art. 1.5.1: mapa de velocidad según Categoría de Riesgo ---------------


def test_figura_mapa_viento_categoria_ii_es_1_5_1a():
    """Art. 1.5.1, texto reglamentario: 'Para Categoría de Riesgo II usar
    la Figura 1.5-1A'."""
    assert figura_mapa_viento(CategoriaRiesgo.II) == "Figura 1.5-1A"


def test_figura_mapa_viento_categoria_i_es_1_5_1c():
    """Art. 1.5.1: 'Para Categoría de Riesgo I usar la Figura 1.5-1C'."""
    assert figura_mapa_viento(CategoriaRiesgo.I) == "Figura 1.5-1C"


def test_figura_mapa_viento_categorias_iii_y_iv_comparten_1_5_1b():
    """Art. 1.5.1: 'Para Categoría de Riesgo III y IV usar la Figura
    1.5-1B'. Se verifica que III y IV mapeen a la misma figura (a
    diferencia de CIRSOC 102-2005, donde el Factor de Importancia sí
    distinguía I/II/III/IV en el cálculo)."""
    assert figura_mapa_viento(CategoriaRiesgo.III) == "Figura 1.5-1B"
    assert figura_mapa_viento(CategoriaRiesgo.IV) == "Figura 1.5-1B"


def test_validar_velocidad_basica_acepta_valor_positivo():
    assert validar_velocidad_basica(45.0, CategoriaRiesgo.II) == 45.0


def test_validar_velocidad_basica_rechaza_valor_no_positivo():
    with pytest.raises(ValueError, match="Figura 1.5-1A"):
        validar_velocidad_basica(0.0, CategoriaRiesgo.II)


# --- Art. 1.6, Tabla 1.6-1: factor de direccionalidad Kd -------------------


def test_kd_edificio_sprfv_es_0_85():
    """Tabla 1.6-1, fila 'Edificios - Sistema principal resistente a la
    fuerza de viento' -> Kd = 0,85."""
    assert obtener_kd_edificio() == 0.85


# --- Art. 1.7.3 + Tabla 1.9-1: categorías de exposición --------------------


@pytest.mark.parametrize(
    "categoria, alpha, zg, c, l_bar, zmin",
    [
        (CategoriaExposicion.B, 7.5, 1000.0, 0.30, 98.0, 9.2),
        (CategoriaExposicion.C, 9.8, 750.0, 0.20, 152.0, 4.6),
        (CategoriaExposicion.D, 11.5, 590.0, 0.15, 198.0, 2.1),
    ],
)
def test_constantes_exposicion_tabla_1_9_1(categoria, alpha, zg, c, l_bar, zmin):
    """Transcripción literal de la Tabla 1.9-1 'Constantes de exposición
    del terreno' (CIRSOC 102-25, Cap. 1, pág. 30), verificada contra el
    PDF fila por fila."""
    constantes = obtener_constantes_exposicion(categoria)
    assert constantes.alpha == alpha
    assert constantes.zg == zg
    assert constantes.c == c
    assert constantes.l_bar == l_bar
    assert constantes.zmin == zmin


def test_clasificar_exposicion_delega_en_tabla_1_9_1():
    esperado = obtener_constantes_exposicion(CategoriaExposicion.C)
    assert clasificar_exposicion(CategoriaExposicion.C) == esperado


def test_no_existe_categoria_exposicion_a():
    """Art. 1.7.3 (comentario C 1.7.3): la edición 2025 removió la
    Categoría de exposición A de ediciones anteriores. Se verifica que el
    enum no la ofrezca."""
    nombres = {c.name for c in CategoriaExposicion}
    assert "A" not in nombres
    assert nombres == {"B", "C", "D"}
