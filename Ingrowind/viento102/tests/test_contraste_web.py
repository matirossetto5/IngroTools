"""Tests de las correcciones y agregados surgidos del contraste con la calculadora web «CIRSOC Viento»
(CIRSOC 102-2025, versión beta, 2026-12-09). Detalle en ``estado/13-contraste-cirsoc-viento-web.md``."""

from __future__ import annotations

import warnings

import pytest

from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.presion_dinamica import aviso_altura_gradiente, calcular_kz
from viento102.edificio_sprfv.tipos import CategoriaExposicion, CategoriaRiesgo
from viento102.edificio_sprfv.velocidad_basica import validar_velocidad_basica


# --- V: la propia Fig. 1.5-1D no puede disparar el aviso de «valor fuera de rango» -----------------


@pytest.mark.parametrize("categoria", list(CategoriaRiesgo))
def test_ninguna_ciudad_de_la_figura_1_5_1d_dispara_el_aviso_de_rango(categoria):
    for ciudad in ciudades_disponibles():
        v = v_por_ciudad(ciudad, categoria)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            assert validar_velocidad_basica(v, categoria) == v


def test_v_en_km_h_sigue_avisando():
    with pytest.warns(UserWarning, match="km/h"):
        validar_velocidad_basica(160.0, CategoriaRiesgo.II)


# --- Altura gradiente zg (Tabla 1.13-1 y Comentario C 1.13.1) ---------------------------------------


@pytest.mark.parametrize(
    "z, categoria, avisa",
    [
        (750.0, CategoriaExposicion.C, False),
        (751.0, CategoriaExposicion.C, True),
        (590.0, CategoriaExposicion.D, False),
        (600.0, CategoriaExposicion.D, True),
        (999.0, CategoriaExposicion.B, False),
        (10.0, CategoriaExposicion.D, False),
    ],
)
def test_aviso_altura_gradiente(z, categoria, avisa):
    aviso = aviso_altura_gradiente(z, categoria)
    assert (aviso is not None) is avisa
    if avisa:
        assert "C 1.13.1" in aviso
        # El cálculo no se bloquea: Kz queda en el tope.
        assert calcular_kz(z, categoria) == pytest.approx(2.41)


# --- Clasificación de cerramiento desde aberturas (Art. 1.2 / 1.10) ---------------------------------

from viento102.edificio_sprfv.clasificacion_cerramiento import (  # noqa: E402
    Superficie,
    areas_brutas_nave_dos_aguas,
    clasificar_cerramiento,
)
from viento102.edificio_sprfv.tipos import ClasificacionCerramiento  # noqa: E402


def _caja(aberturas: dict[str, float], techo: float = 0.0):
    """Caja de 40 × 20 × 8 m: paredes de 320 y 160 m², cubierta de 800 m²."""
    brutas = {"N": 320.0, "S": 320.0, "E": 160.0, "O": 160.0}
    paredes = {k: Superficie(v, aberturas.get(k, 0.0)) for k, v in brutas.items()}
    return clasificar_cerramiento(paredes, Superficie(800.0, techo))


def test_sin_aberturas_es_cerrado():
    assert _caja({}).clasificacion is ClasificacionCerramiento.CERRADO


def test_limite_de_cerrado_es_inclusivo_y_usa_el_minimo_de_0_4_y_1_por_ciento():
    # Pared de 160 m²: 0,01·Ag = 1,6 m² > 0,4 m² → manda 0,4 m².
    assert _caja({"E": 0.4, "O": 0.4}).clasificacion is ClasificacionCerramiento.CERRADO
    assert _caja({"E": 0.41}).clasificacion is not ClasificacionCerramiento.CERRADO
    # Pared chica de 20 m²: 0,01·Ag = 0,2 m² < 0,4 m² → manda 0,2 m².
    paredes = {"a": Superficie(20.0, 0.2), "b": Superficie(20.0, 0.0)}
    assert clasificar_cerramiento(paredes).clasificacion is ClasificacionCerramiento.CERRADO
    paredes = {"a": Superficie(20.0, 0.25), "b": Superficie(20.0, 0.0)}
    assert clasificar_cerramiento(paredes).clasificacion is not ClasificacionCerramiento.CERRADO


def test_porton_dominante_es_parcialmente_cerrado():
    r = _caja({"E": 30.0, "N": 2.0})
    assert r.clasificacion is ClasificacionCerramiento.PARCIALMENTE_CERRADO
    assert r.paredes_dominantes == ["E"]


def test_aberturas_repartidas_es_parcialmente_abierto():
    # Nadie supera 1,10 veces al resto: no hay pared dominante, pero tampoco es cerrado.
    r = _caja({"N": 10.0, "S": 10.0, "E": 10.0, "O": 10.0})
    assert r.clasificacion is ClasificacionCerramiento.PARCIALMENTE_ABIERTO
    assert r.paredes_dominantes == []


def test_resto_muy_abierto_impide_parcialmente_cerrado():
    # E domina, pero el resto tiene más del 20 % abierto (Aoi/Agi > 0,20).
    paredes = {"a": Superficie(100.0, 90.0), "b": Superficie(100.0, 50.0), "c": Superficie(100.0, 0.0)}
    r = clasificar_cerramiento(paredes)
    assert r.comparaciones[0].dominante  # 90 > 1,10 × 50
    assert not r.comparaciones[0].resto_dentro_del_limite  # 50/200 = 0,25 > 0,20
    assert r.clasificacion is ClasificacionCerramiento.PARCIALMENTE_ABIERTO


def test_todas_las_paredes_80_por_ciento_abiertas_es_abierto():
    r = _caja({"N": 256.0, "S": 256.0, "E": 128.0, "O": 128.0})
    assert r.clasificacion is ClasificacionCerramiento.ABIERTO


def test_aberturas_de_cubierta_cuentan_en_el_resto():
    sin_techo = _caja({"E": 30.0})
    con_techo = _caja({"E": 30.0}, techo=200.0)
    assert sin_techo.clasificacion is ClasificacionCerramiento.PARCIALMENTE_CERRADO
    assert con_techo.clasificacion is ClasificacionCerramiento.PARCIALMENTE_ABIERTO


def test_superficie_rechaza_datos_imposibles():
    with pytest.raises(ValueError):
        Superficie(10.0, 11.0)
    with pytest.raises(ValueError):
        Superficie(10.0, -1.0)
    with pytest.raises(ValueError):
        Superficie(0.0, 0.0)


def test_areas_brutas_nave_dos_aguas():
    # θ = 15° > 10°: h = 8 es altura media; subida = 10·tan15° = 2,679 m; alero = 8 − 1,340.
    paredes, cubierta = areas_brutas_nave_dos_aguas(40.0, 20.0, 8.0, 15.0)
    import math
    subida = 10 * math.tan(math.radians(15))
    alero = 8 - subida / 2
    assert paredes["Pared longitudinal 1"] == pytest.approx(40 * alero)
    assert paredes["Hastial 1"] == pytest.approx(20 * (alero + subida / 2))
    assert cubierta == pytest.approx(800 / math.cos(math.radians(15)))
    # Cubierta plana: alero = h.
    paredes, cubierta = areas_brutas_nave_dos_aguas(40.0, 20.0, 8.0, 0.0)
    assert paredes["Pared longitudinal 1"] == pytest.approx(320.0)
    assert paredes["Hastial 1"] == pytest.approx(160.0)
    assert cubierta == pytest.approx(800.0)
