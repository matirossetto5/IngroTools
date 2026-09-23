"""Tests del catálogo de aceros `ingrocz/materiales.py` (roadmap punto 6)."""

from __future__ import annotations
import pytest

from ingrocz.materiales import F_24, F_22, CATALOGO_ACEROS, acero


def test_f24_coincide_con_valores_del_demo():
    assert F_24.Fy == pytest.approx(23.5)
    assert F_24.Fu == pytest.approx(41.0)


def test_f22_valores_confirmados():
    assert F_22.Fy == pytest.approx(21.5)
    assert F_22.Fu == pytest.approx(31.0)


def test_acero_por_nombre():
    assert acero("F-24") is F_24
    assert acero("F-22") is F_22


def test_acero_nombre_invalido():
    with pytest.raises(ValueError):
        acero("F-99")


def test_catalogo_contiene_ambos():
    assert set(CATALOGO_ACEROS) == {"F-24", "F-22"}
