"""Tests del Bloque OE-2 (Arts. 2.4.4, 2.4.5 del Cap. 2 y Art. 4.8 del
Cap. 4): parapetos/voladizos de SPRFV de Edificio (que también cubren,
por remisión directa, "otras estructuras" vía Arts. 4.6/4.7) y carga
mínima de otras estructuras, CIRSOC 102-25.
"""

from __future__ import annotations

import pytest

from viento102.edificio_sprfv.parapetos_voladizos import (
    CP_VOLADIZO_INFERIOR_BARLOVENTO,
    GCPN_PARAPETO_BARLOVENTO,
    GCPN_PARAPETO_SOTAVENTO,
    calcular_presion_parapeto_sprfv,
    calcular_presion_voladizo_sprfv,
)
from viento102.otras_estructuras.carga_minima_oe import (
    PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2,
    verificar_carga_minima_oe,
)


# --- Art. 2.4.5: parapetos SPRFV -------------------------------------------


def test_calcular_presion_parapeto_sprfv_barlovento():
    p = calcular_presion_parapeto_sprfv(qp=500.0, gcpn=GCPN_PARAPETO_BARLOVENTO)
    assert p == pytest.approx(500.0 * 1.5)


def test_calcular_presion_parapeto_sprfv_sotavento():
    p = calcular_presion_parapeto_sprfv(qp=500.0, gcpn=GCPN_PARAPETO_SOTAVENTO)
    assert p == pytest.approx(500.0 * -1.0)


def test_calcular_presion_parapeto_sprfv_qp_invalido():
    with pytest.raises(ValueError):
        calcular_presion_parapeto_sprfv(qp=0.0, gcpn=GCPN_PARAPETO_BARLOVENTO)


# --- Art. 2.4.4: voladizos SPRFV -------------------------------------------


def test_calcular_presion_voladizo_sprfv_cp_inferior_por_defecto():
    # Cp_superior de zona succión típica (-1.0), Cp_inferior por defecto +0.8.
    p = calcular_presion_voladizo_sprfv(qh=500.0, g=0.85, cp_superior=-1.0)
    assert p == pytest.approx(500.0 * 0.85 * (-1.0 - CP_VOLADIZO_INFERIOR_BARLOVENTO))


def test_calcular_presion_voladizo_sprfv_cp_inferior_explicito():
    p = calcular_presion_voladizo_sprfv(qh=500.0, g=0.85, cp_superior=-0.5, cp_inferior=0.8)
    assert p == pytest.approx(500.0 * 0.85 * (-0.5 - 0.8))


def test_calcular_presion_voladizo_sprfv_qh_invalido():
    with pytest.raises(ValueError):
        calcular_presion_voladizo_sprfv(qh=0.0, g=0.85, cp_superior=-1.0)


# --- Art. 4.8: carga mínima de otras estructuras ---------------------------


def test_verificar_carga_minima_oe_gobierna():
    advertencias = verificar_carga_minima_oe(fuerza_horizontal_kn=5.0, area_proyectada_af_m2=10.0)
    # minimo = 0.8*10 = 8.0 > 5.0 -> advierte
    assert len(advertencias) == 1
    assert "Art. 4.8" in advertencias[0].articulo_ref


def test_verificar_carga_minima_oe_no_gobierna():
    advertencias = verificar_carga_minima_oe(fuerza_horizontal_kn=20.0, area_proyectada_af_m2=10.0)
    assert advertencias == []


def test_verificar_carga_minima_oe_valor_umbral():
    minimo = PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2 * 10.0
    assert verificar_carga_minima_oe(fuerza_horizontal_kn=minimo, area_proyectada_af_m2=10.0) == []


def test_verificar_carga_minima_oe_area_invalida():
    with pytest.raises(ValueError):
        verificar_carga_minima_oe(fuerza_horizontal_kn=5.0, area_proyectada_af_m2=0.0)
