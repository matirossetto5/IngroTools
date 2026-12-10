"""Tests del Bloque 1f: ensamblado final (CIRSOC 102-25, Art. 2.4.1,
Ec. 2.4-1), presión interna (Tabla 1.11-1) y carga mínima (Art. 2.1.5).
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.carga_minima import verificar_carga_minima
from viento102.edificio_sprfv.coeficientes_presion import cp_pared_sotavento
from viento102.edificio_sprfv.ensamblado import (
    calcular_presion_neta,
    calcular_qi,
    ensamblar_cubierta,
    ensamblar_edificio,
    ensamblar_paredes,
)
from viento102.edificio_sprfv.presion_dinamica import calcular_qh, calcular_qz
from viento102.edificio_sprfv.presion_interna import obtener_gcpi
from viento102.edificio_sprfv.tipos import (
    CategoriaExposicion,
    ClasificacionCerramiento,
    DireccionViento,
    PlantaEdificio,
    geometria_para_direccion,
)

_PLANTA = PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=15.0)
_V, _KZT, _KD, _KE = 45.0, 1.0, 0.85, 1.0
_EXPOSICION = CategoriaExposicion.C
_G = 0.85


# --- Tabla 1.11-1: presión interna ------------------------------------


def test_gcpi_cuatro_clasificaciones():
    assert obtener_gcpi(ClasificacionCerramiento.ABIERTO).positivo == 0.0
    assert obtener_gcpi(ClasificacionCerramiento.ABIERTO).negativo == 0.0
    assert obtener_gcpi(ClasificacionCerramiento.PARCIALMENTE_ABIERTO).positivo == pytest.approx(0.18)
    assert obtener_gcpi(ClasificacionCerramiento.PARCIALMENTE_ABIERTO).negativo == pytest.approx(-0.18)
    assert obtener_gcpi(ClasificacionCerramiento.PARCIALMENTE_CERRADO).positivo == pytest.approx(0.55)
    assert obtener_gcpi(ClasificacionCerramiento.PARCIALMENTE_CERRADO).negativo == pytest.approx(-0.55)
    assert obtener_gcpi(ClasificacionCerramiento.CERRADO).positivo == pytest.approx(0.18)
    assert obtener_gcpi(ClasificacionCerramiento.CERRADO).negativo == pytest.approx(-0.18)


# --- Art. 1.3 / Fig. 2.4-1: B y L dependen de la dirección -----------------


def test_geometria_para_direccion_intercambia_b_y_l():
    normal = geometria_para_direccion(_PLANTA, DireccionViento.NORMAL_A_CUMBRERA)
    paralela = geometria_para_direccion(_PLANTA, DireccionViento.PARALELA_A_CUMBRERA)
    assert normal.B == _PLANTA.dimension_cumbrera
    assert normal.L == _PLANTA.dimension_normal_cumbrera
    assert paralela.B == _PLANTA.dimension_normal_cumbrera
    assert paralela.L == _PLANTA.dimension_cumbrera
    assert normal.h == paralela.h == _PLANTA.h


# --- Art. 2.4.1: qi y Ec. 2.4-1 ---------------------------------------


def test_qi_es_qh_para_edificio_cerrado_en_ambos_signos():
    assert calcular_qi(ClasificacionCerramiento.CERRADO, True, qh=500.0, qz_abertura=None) == 500.0
    assert calcular_qi(ClasificacionCerramiento.CERRADO, False, qh=500.0, qz_abertura=None) == 500.0


def test_qi_usa_qh_para_gcpi_negativo_en_parcialmente_cerrado():
    qi = calcular_qi(ClasificacionCerramiento.PARCIALMENTE_CERRADO, False, qh=500.0, qz_abertura=300.0)
    assert qi == 500.0


def test_qi_usa_qz_abertura_para_gcpi_positivo_en_parcialmente_cerrado():
    """Corrección respecto del resumen del prompt: qi=qz (no qh) para
    la presión interna positiva en edificios parcialmente cerrados."""
    qi = calcular_qi(ClasificacionCerramiento.PARCIALMENTE_CERRADO, True, qh=500.0, qz_abertura=300.0)
    assert qi == 300.0


def test_qi_positivo_sin_qz_abertura_levanta_error():
    with pytest.raises(ValueError):
        calcular_qi(ClasificacionCerramiento.PARCIALMENTE_ABIERTO, True, qh=500.0, qz_abertura=None)


def test_presion_neta_formula_2_4_1():
    p = calcular_presion_neta(q=500.0, g=0.85, cp=0.8, qi=500.0, gcpi=0.18)
    assert p == pytest.approx(500.0 * 0.85 * 0.8 - 500.0 * 0.18)


# --- Ensamblado: paredes -----------------------------------------------


def test_ensamblar_paredes_barlovento_usa_qz_no_qh():
    resultados = ensamblar_paredes(
        _PLANTA,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    geometria = geometria_para_direccion(_PLANTA, DireccionViento.NORMAL_A_CUMBRERA)
    qh = calcular_qh(geometria.h, _V, _KZT, _KD, _KE, _EXPOSICION)
    qz_h = calcular_qz(geometria.h, _V, _KZT, _KD, _KE, _EXPOSICION)

    barlovento = [r for r in resultados if r.nombre.startswith("Pared a barlovento")]
    sotavento = [r for r in resultados if r.nombre.startswith("Pared a sotavento")]
    assert all(r.q_utilizado == pytest.approx(qz_h) for r in barlovento)
    assert all(r.q_utilizado == pytest.approx(qh) for r in sotavento)


def test_ensamblar_paredes_edificio_cerrado_da_6_zonas():
    resultados = ensamblar_paredes(
        _PLANTA,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    # 3 superficies (barlovento, sotavento, laterales) x 2 casos GCpi
    assert len(resultados) == 6


def test_ensamblar_paredes_sotavento_usa_l_b_de_la_direccion():
    resultados_normal = ensamblar_paredes(
        _PLANTA,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    geometria_normal = geometria_para_direccion(_PLANTA, DireccionViento.NORMAL_A_CUMBRERA)
    cp_esperado = cp_pared_sotavento(geometria_normal.L, geometria_normal.B)
    sotavento = next(r for r in resultados_normal if r.nombre.startswith("Pared a sotavento"))
    assert sotavento.cp == pytest.approx(cp_esperado)


def test_ensamblar_paredes_parcialmente_cerrado_requiere_qz_abertura_para_gcpi_positivo():
    with pytest.raises(ValueError):
        ensamblar_paredes(
            _PLANTA,
            DireccionViento.NORMAL_A_CUMBRERA,
            _V,
            _KZT,
            _KD,
            _KE,
            _EXPOSICION,
            ClasificacionCerramiento.PARCIALMENTE_CERRADO,
            _G,
            qz_abertura=None,
        )
    # con qz_abertura sí funciona
    resultados = ensamblar_paredes(
        _PLANTA,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.PARCIALMENTE_CERRADO,
        _G,
        qz_abertura=300.0,
    )
    assert len(resultados) == 6


# --- Ensamblado: cubierta -----------------------------------------------


def test_ensamblar_cubierta_normal_cumbrera_theta_mayor_10_da_6_zonas():
    # _PLANTA.theta = 15 >= 10
    resultados = ensamblar_cubierta(
        _PLANTA,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    # 3 zonas (barlovento-succión, barlovento-presión, sotavento) x 2 GCpi
    assert len(resultados) == 6
    assert all(r.q_utilizado == pytest.approx(resultados[0].q_utilizado) for r in resultados)  # todas qh


def test_ensamblar_cubierta_paralela_a_cumbrera_usa_zonas_por_distancia():
    resultados = ensamblar_cubierta(
        _PLANTA,
        DireccionViento.PARALELA_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    # 4 zonas por distancia x 2 casos (succión/presión) x 2 GCpi
    assert len(resultados) == 16
    assert any("zona 0 a h/2" in r.nombre for r in resultados)


def test_ensamblar_cubierta_theta_menor_10_usa_zonas_por_distancia_aunque_sea_normal():
    planta_baja_pendiente = PlantaEdificio(
        dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=5.0
    )
    resultados = ensamblar_cubierta(
        planta_baja_pendiente,
        DireccionViento.NORMAL_A_CUMBRERA,
        _V,
        _KZT,
        _KD,
        _KE,
        _EXPOSICION,
        ClasificacionCerramiento.CERRADO,
        _G,
    )
    assert len(resultados) == 16


# --- Ensamblado completo -------------------------------------------------


def test_ensamblar_edificio_da_las_dos_direcciones():
    resultado = ensamblar_edificio(
        _PLANTA, _V, _KZT, _KD, _KE, _EXPOSICION, ClasificacionCerramiento.CERRADO, _G
    )
    assert set(resultado.keys()) == {DireccionViento.NORMAL_A_CUMBRERA, DireccionViento.PARALELA_A_CUMBRERA}
    # normal (theta=15>=10): 6 pared + 6 cubierta = 12
    assert len(resultado[DireccionViento.NORMAL_A_CUMBRERA]) == 12
    # paralela: 6 pared + 16 cubierta = 22
    assert len(resultado[DireccionViento.PARALELA_A_CUMBRERA]) == 22


# --- Art. 2.1.5: carga mínima (advertencia) -------------------------------


def test_carga_minima_advierte_si_fuerza_calculada_es_menor():
    advertencias = verificar_carga_minima(
        ClasificacionCerramiento.CERRADO,
        fuerza_horizontal_paredes_kn=10.0,
        area_pared_proyectada_m2=100.0,  # mínimo = 75 kN
        fuerza_horizontal_cubierta_kn=50.0,
        area_cubierta_proyectada_m2=50.0,  # mínimo = 20 kN, no debería advertir
    )
    assert len(advertencias) == 1
    assert "paredes" in advertencias[0].mensaje


def test_carga_minima_no_advierte_si_fuerza_calculada_alcanza_el_minimo():
    advertencias = verificar_carga_minima(
        ClasificacionCerramiento.CERRADO,
        fuerza_horizontal_paredes_kn=100.0,
        area_pared_proyectada_m2=100.0,  # mínimo = 75 kN
        fuerza_horizontal_cubierta_kn=50.0,
        area_cubierta_proyectada_m2=50.0,  # mínimo = 20 kN
    )
    assert advertencias == []


def test_carga_minima_edificio_abierto():
    advertencias = verificar_carga_minima(
        ClasificacionCerramiento.ABIERTO,
        fuerza_horizontal_paredes_kn=0.0,
        area_pared_proyectada_m2=0.0,
        fuerza_horizontal_cubierta_kn=0.0,
        area_cubierta_proyectada_m2=0.0,
        area_frontal_abierto_m2=40.0,  # mínimo = 30 kN
        fuerza_horizontal_abierto_kn=10.0,
    )
    assert len(advertencias) == 1


def test_carga_minima_abierto_requiere_parametros():
    with pytest.raises(ValueError):
        verificar_carga_minima(
            ClasificacionCerramiento.ABIERTO,
            fuerza_horizontal_paredes_kn=0.0,
            area_pared_proyectada_m2=0.0,
            fuerza_horizontal_cubierta_kn=0.0,
            area_cubierta_proyectada_m2=0.0,
        )


def test_ensamblar_cubierta_omite_franjas_que_no_caen_sobre_la_cubierta():
    # Viento normal a la cumbrera con theta < 10°: L = 20 m y h = 15 m -> 2h = 30 m > L, así que la franja
    # "> 2h" no existe; "h a 2h" sí (arranca en 15 m < 20 m).
    planta = PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=15.0, theta=5.0)
    resultados = ensamblar_cubierta(
        planta, DireccionViento.NORMAL_A_CUMBRERA, _V, _KZT, _KD, _KE, _EXPOSICION,
        ClasificacionCerramiento.CERRADO, _G,
    )
    assert not any("zona > 2h" in r.nombre for r in resultados)
    assert any("zona h a 2h" in r.nombre for r in resultados)
    assert len(resultados) == 3 * 2 * 2      # 3 franjas x (succión/presión) x 2 GCpi


def test_ensamblar_edificio_acepta_kzt_por_direccion():
    from viento102.edificio_sprfv.ensamblado import ensamblar_edificio
    from viento102.edificio_sprfv.tipos import (
        CategoriaExposicion, ClasificacionCerramiento, DireccionViento, PlantaEdificio)
    planta = PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=15.0)
    resto = (0.85, 1.0, CategoriaExposicion.C, ClasificacionCerramiento.CERRADO, 0.85)   # kd, ke, exposición, cerr., g
    escalar = ensamblar_edificio(planta, 45.0, 1.5, *resto)
    mapa = ensamblar_edificio(planta, 45.0, {d: 1.5 for d in DireccionViento}, *resto)
    for d in DireccionViento:
        assert [z.p_neta for z in escalar[d]] == pytest.approx([z.p_neta for z in mapa[d]])
    normal, paralela = DireccionViento.NORMAL_A_CUMBRERA, DireccionViento.PARALELA_A_CUMBRERA
    dist = ensamblar_edificio(planta, 45.0, {normal: 1.5, paralela: 1.0}, *resto)
    assert dist[normal][0].q_utilizado == pytest.approx(escalar[normal][0].q_utilizado)
    assert dist[paralela][0].q_utilizado == pytest.approx(escalar[paralela][0].q_utilizado / 1.5)
