"""Tests del Bloque OE-1 (Art. 4.5.1, Cap. 4): estructuras y
equipamientos sobre techos de edificios, SPRFV, CIRSOC 102-25.

Fuente: Ecs. (4.5-2) y (4.5-3), texto extraído del PDF (pág.
Cap.4-104/105) -- este artículo no trae tabla ni figura, son
expresiones cerradas.
"""

from __future__ import annotations

import pytest

from viento102.otras_estructuras.equipos_techo import (
    GCR_LATERAL_MAXIMO,
    GCR_MINIMO,
    GCR_VERTICAL_MAXIMO,
    calcular_fuerza_lateral,
    calcular_fuerza_vertical,
    gcr_lateral,
    gcr_vertical,
)

B, H, L = 40.0, 10.0, 30.0  # edificio de referencia


def test_gcr_lateral_maximo_por_debajo_del_umbral():
    # Af < 0.1*B*h = 40
    assert gcr_lateral(area_proyectada_af_m2=10.0, b=B, h=H) == pytest.approx(GCR_LATERAL_MAXIMO)


def test_gcr_lateral_minimo_en_area_del_edificio():
    # Af = B*h = 400
    assert gcr_lateral(area_proyectada_af_m2=B * H, b=B, h=H) == pytest.approx(GCR_MINIMO)


def test_gcr_lateral_interpola_linealmente():
    umbral = 0.1 * B * H  # 40
    area_edificio = B * H  # 400
    area_media = (umbral + area_edificio) / 2
    assert gcr_lateral(area_proyectada_af_m2=area_media, b=B, h=H) == pytest.approx(
        (GCR_LATERAL_MAXIMO + GCR_MINIMO) / 2
    )


def test_gcr_lateral_mas_alla_del_area_del_edificio_satura_en_minimo():
    assert gcr_lateral(area_proyectada_af_m2=B * H * 2, b=B, h=H) == pytest.approx(GCR_MINIMO)


def test_gcr_vertical_maximo_por_debajo_del_umbral():
    assert gcr_vertical(area_proyectada_ar_m2=1.0, b=B, l=L) == pytest.approx(GCR_VERTICAL_MAXIMO)


def test_gcr_vertical_minimo_en_area_del_edificio():
    assert gcr_vertical(area_proyectada_ar_m2=B * L, b=B, l=L) == pytest.approx(GCR_MINIMO)


def test_gcr_vertical_interpola_linealmente():
    umbral = 0.1 * B * L
    area_edificio = B * L
    area_media = (umbral + area_edificio) / 2
    assert gcr_vertical(area_proyectada_ar_m2=area_media, b=B, l=L) == pytest.approx(
        (GCR_VERTICAL_MAXIMO + GCR_MINIMO) / 2
    )


def test_gcr_valores_invalidos():
    with pytest.raises(ValueError):
        gcr_lateral(area_proyectada_af_m2=0.0, b=B, h=H)
    with pytest.raises(ValueError):
        gcr_lateral(area_proyectada_af_m2=10.0, b=0.0, h=H)
    with pytest.raises(ValueError):
        gcr_vertical(area_proyectada_ar_m2=10.0, b=B, l=0.0)


def test_calcular_fuerza_lateral_ecuacion_4_5_2():
    gcr = gcr_lateral(area_proyectada_af_m2=10.0, b=B, h=H)  # 1.9
    fh = calcular_fuerza_lateral(qh=500.0, gcr=gcr, area_proyectada_af_m2=10.0)
    assert fh == pytest.approx(500.0 * 1.9 * 10.0)


def test_calcular_fuerza_vertical_ecuacion_4_5_3():
    gcr = gcr_vertical(area_proyectada_ar_m2=5.0, b=B, l=L)  # 1.5
    fv = calcular_fuerza_vertical(qh=500.0, gcr=gcr, area_proyectada_ar_m2=5.0)
    assert fv == pytest.approx(500.0 * 1.5 * 5.0)


def test_calcular_fuerza_valores_invalidos():
    with pytest.raises(ValueError):
        calcular_fuerza_lateral(qh=0.0, gcr=1.9, area_proyectada_af_m2=10.0)
    with pytest.raises(ValueError):
        calcular_fuerza_vertical(qh=500.0, gcr=1.5, area_proyectada_ar_m2=0.0)
