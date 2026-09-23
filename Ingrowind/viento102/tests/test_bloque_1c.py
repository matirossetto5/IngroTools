"""Tests del Bloque 1c: factor de efecto de ráfaga G / Gf (CIRSOC 102-25,
Art. 1.9).

El caso principal reproduce, paso a paso, el ejemplo de cálculo resuelto
que trae el propio reglamento: Tabla C 1.9-1 "Ejemplo de cálculo:
factores de efecto de ráfaga" (Cap. 1, pág. 50), con
h=183 m, B=L=30 m, Exposición B, V=51 m/s, n1=0,2 Hz, beta=0,01. Ese es
exactamente el "ejemplo del propio reglamento" que pide el requisito no
negociable 4 del prompt de arranque para el bloque más delicado (1c).
"""

from __future__ import annotations

import math

import pytest

from viento102.edificio_sprfv.factor_rafaga import (
    BETA_CONSERVADOR_POR_DEFECTO,
    DatosDinamicos,
    SistemaEstructuralAproximado,
    altura_equivalente,
    calcular_g_rigido,
    calcular_g_rigido_completo,
    calcular_gf_flexible,
    datos_dinamicos_conservadores,
    es_aplicable_frecuencia_aproximada,
    estimar_frecuencia_natural_aproximada,
    intensidad_turbulencia,
    longitud_escala_turbulencia,
    respuesta_base,
    velocidad_media_horaria,
)
from viento102.edificio_sprfv.tipos import CategoriaExposicion, GeometriaEdificio

# Datos del ejemplo resuelto del reglamento, Tabla C 1.9-1.
_GEOMETRIA_EJEMPLO = GeometriaEdificio(B=30.0, L=30.0, h=183.0)
_V_EJEMPLO = 51.0
_EXPOSICION_EJEMPLO = CategoriaExposicion.B
_N1_EJEMPLO = 0.2
_BETA_EJEMPLO = 0.01


def test_g_rigido_por_defecto_es_0_85():
    """Art. 1.9.1 / 1.9.4: valor por defecto para edificios rígidos."""
    assert calcular_g_rigido() == 0.85


# --- Cantidades intermedias, verificadas contra Tabla C 1.9-1 --------------


def test_altura_equivalente_ejemplo_reglamento():
    z_barra = altura_equivalente(_GEOMETRIA_EJEMPLO, _EXPOSICION_EJEMPLO)
    # Tabla C 1.9-1: z̄ = 110 m (0,6h, redondeado; 0,6*183=109,8)
    assert z_barra == pytest.approx(109.8, abs=0.2)


def test_intensidad_turbulencia_ejemplo_reglamento():
    z_barra = altura_equivalente(_GEOMETRIA_EJEMPLO, _EXPOSICION_EJEMPLO)
    i_z_barra = intensidad_turbulencia(z_barra, _EXPOSICION_EJEMPLO)
    # Tabla C 1.9-1: Iz̄ = 0,201
    assert i_z_barra == pytest.approx(0.201, abs=0.002)


def test_longitud_escala_turbulencia_ejemplo_reglamento():
    z_barra = altura_equivalente(_GEOMETRIA_EJEMPLO, _EXPOSICION_EJEMPLO)
    l_z_barra = longitud_escala_turbulencia(z_barra, _EXPOSICION_EJEMPLO)
    # Tabla C 1.9-1: Lz̄ = 217,8 m
    assert l_z_barra == pytest.approx(217.8, abs=0.5)


def test_respuesta_base_q_cuadrado_ejemplo_reglamento():
    z_barra = altura_equivalente(_GEOMETRIA_EJEMPLO, _EXPOSICION_EJEMPLO)
    l_z_barra = longitud_escala_turbulencia(z_barra, _EXPOSICION_EJEMPLO)
    q = respuesta_base(_GEOMETRIA_EJEMPLO, l_z_barra)
    # Tabla C 1.9-1: Q^2 = 0,616 (usa (B+h), no solo B: corrección de
    # la edición 2025 mencionada en el changelog de migración de Zonda)
    assert q**2 == pytest.approx(0.616, abs=0.003)


def test_velocidad_media_horaria_ejemplo_reglamento():
    z_barra = altura_equivalente(_GEOMETRIA_EJEMPLO, _EXPOSICION_EJEMPLO)
    v_z_barra = velocidad_media_horaria(z_barra, _V_EJEMPLO, _EXPOSICION_EJEMPLO)
    # Tabla C 1.9-1: V̄z̄ = 41,15 m/s
    assert v_z_barra == pytest.approx(41.15, rel=0.02)


# --- G: cálculo alternativo completo (Art. 1.9.4, Ec. 1.9-6) ---------------


def test_g_rigido_completo_ejemplo_reglamento():
    """Tabla C 1.9-1: G calculado = 0,818."""
    g = calcular_g_rigido_completo(_GEOMETRIA_EJEMPLO, _V_EJEMPLO, _EXPOSICION_EJEMPLO)
    assert g == pytest.approx(0.818, abs=0.002)


def test_g_rigido_completo_es_menor_que_valor_por_defecto():
    """Comentario C 1.9.1: el cálculo alternativo da un valor 5-10 % más
    bajo que 0,85 (el valor por defecto es conservador)."""
    g_completo = calcular_g_rigido_completo(_GEOMETRIA_EJEMPLO, _V_EJEMPLO, _EXPOSICION_EJEMPLO)
    assert g_completo < calcular_g_rigido()


# --- Gf: edificios flexibles (Art. 1.9.5, Ec. 1.9-10) -----------------------


def test_gf_flexible_ejemplo_reglamento():
    """Tabla C 1.9-1: Gf calculado = 1,162."""
    datos = DatosDinamicos(frecuencia_natural=_N1_EJEMPLO, relacion_amortiguamiento=_BETA_EJEMPLO)
    gf = calcular_gf_flexible(_GEOMETRIA_EJEMPLO, _V_EJEMPLO, _EXPOSICION_EJEMPLO, datos)
    assert gf == pytest.approx(1.162, abs=0.005)


def test_gf_siempre_excede_g():
    """Comentario C 1.9.1: Gf 'siempre excede a G'."""
    datos = DatosDinamicos(frecuencia_natural=_N1_EJEMPLO, relacion_amortiguamiento=_BETA_EJEMPLO)
    gf = calcular_gf_flexible(_GEOMETRIA_EJEMPLO, _V_EJEMPLO, _EXPOSICION_EJEMPLO, datos)
    g_completo = calcular_g_rigido_completo(_GEOMETRIA_EJEMPLO, _V_EJEMPLO, _EXPOSICION_EJEMPLO)
    assert gf > g_completo
    assert gf > calcular_g_rigido()


def test_datos_dinamicos_rechaza_frecuencia_no_positiva():
    with pytest.raises(ValueError):
        DatosDinamicos(frecuencia_natural=0.0, relacion_amortiguamiento=0.01)


def test_datos_dinamicos_rechaza_amortiguamiento_fuera_de_rango():
    with pytest.raises(ValueError):
        DatosDinamicos(frecuencia_natural=0.2, relacion_amortiguamiento=1.5)


# --- Art. 1.9.3: frecuencia natural aproximada (límite inferior) -----------


def test_es_aplicable_frecuencia_aproximada_respeta_condiciones_1_9_2_1():
    # h=183 >= 90 -> no aplicable, tal como el propio ejemplo del
    # reglamento (que por eso trata el edificio de 183 m como flexible
    # con n1 dado, no estimado con na).
    assert not es_aplicable_frecuencia_aproximada(_GEOMETRIA_EJEMPLO)

    geometria_baja = GeometriaEdificio(B=20, L=20, h=40)  # h<90 y h<4*L=80
    assert es_aplicable_frecuencia_aproximada(geometria_baja)

    geometria_esbelta = GeometriaEdificio(B=10, L=10, h=50)  # h<90 pero h>4*L=40
    assert not es_aplicable_frecuencia_aproximada(geometria_esbelta)


def test_estimar_frecuencia_natural_aproximada_formulas_art_1_9_3():
    geometria = GeometriaEdificio(B=20, L=20, h=40)
    h = geometria.h
    esperado_acero = 8.58 / h**0.8  # Ec. 1.9-2
    esperado_hormigon = 14.93 / h**0.9  # Ec. 1.9-3
    esperado_otros = 22.86 / h  # Ec. 1.9-4

    assert estimar_frecuencia_natural_aproximada(
        SistemaEstructuralAproximado.PORTICO_ACERO_MOMENTO, geometria
    ) == pytest.approx(esperado_acero)
    assert estimar_frecuencia_natural_aproximada(
        SistemaEstructuralAproximado.PORTICO_HORMIGON_MOMENTO, geometria
    ) == pytest.approx(esperado_hormigon)
    assert estimar_frecuencia_natural_aproximada(
        SistemaEstructuralAproximado.OTROS_SISTEMAS_RESISTENTES, geometria
    ) == pytest.approx(esperado_otros)


def test_estimar_frecuencia_natural_aproximada_rechaza_geometria_no_aplicable():
    with pytest.raises(ValueError):
        estimar_frecuencia_natural_aproximada(
            SistemaEstructuralAproximado.OTROS_SISTEMAS_RESISTENTES, _GEOMETRIA_EJEMPLO
        )


def test_datos_dinamicos_conservadores_usa_beta_por_defecto_y_marca_supuesto():
    geometria = GeometriaEdificio(B=20, L=20, h=40)
    datos = datos_dinamicos_conservadores(
        SistemaEstructuralAproximado.OTROS_SISTEMAS_RESISTENTES, geometria
    )
    assert datos.es_supuesto_conservador is True
    assert datos.relacion_amortiguamiento == BETA_CONSERVADOR_POR_DEFECTO
    assert datos.frecuencia_natural == pytest.approx(22.86 / 40.0)


def test_menor_beta_produce_mayor_gf_lado_conservador():
    """A menor amortiguamiento, mayor respuesta resonante R y por lo
    tanto mayor Gf (justifica beta=0,01 como default conservador)."""
    geometria = GeometriaEdificio(B=20, L=20, h=40)
    datos_bajo_amortiguamiento = DatosDinamicos(frecuencia_natural=0.5, relacion_amortiguamiento=0.01)
    datos_alto_amortiguamiento = DatosDinamicos(frecuencia_natural=0.5, relacion_amortiguamiento=0.05)

    gf_bajo = calcular_gf_flexible(geometria, 45.0, CategoriaExposicion.C, datos_bajo_amortiguamiento)
    gf_alto = calcular_gf_flexible(geometria, 45.0, CategoriaExposicion.C, datos_alto_amortiguamiento)
    assert gf_bajo > gf_alto
