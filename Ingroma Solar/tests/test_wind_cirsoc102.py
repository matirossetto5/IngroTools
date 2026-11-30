"""Presión de viento sobre paneles FV según CIRSOC 102-25 (adaptador de Solar
sobre el núcleo `viento102` de Ingrowind). Los valores esperados se resolvieron
a mano con los coeficientes impresos en las figuras del reglamento."""

import warnings

import pytest

from engine.structural import wind_cirsoc102 as w

pytestmark = pytest.mark.skipif(
    not w.is_available(), reason="falta Ingrowind/viento102 (carpeta hermana de Solar)")


def test_presion_dinamica_coincide_con_calculo_manual():
    # Exposición C, z=9,1 m: Kz = 0,979 (Tabla 1.13-1); Kd=0,85, Ke=1, V=45 m/s
    # q = 0,613 * 0,979 * 0,85 * 45² = 1033 Pa
    q = w.compute_velocity_pressure_cirsoc102_pa(45.0, 9.1, "C")
    assert q == pytest.approx(1033, rel=0.01)


def test_altitud_reduce_la_presion_con_ke():
    # Ke = exp(-0,000119 * 1800) = 0,807 (Art. 1.12)
    base = w.compute_velocity_pressure_cirsoc102_pa(45.0, 9.1, "C")
    alto = w.compute_velocity_pressure_cirsoc102_pa(45.0, 9.1, "C", altitude_m=1800)
    assert alto / base == pytest.approx(0.807, abs=0.002)


def test_exposicion_a_no_existe_en_cirsoc_102_25():
    with pytest.raises(ValueError):
        w.compute_velocity_pressure_cirsoc102_pa(45.0, 9.1, "A")


def _techo(zone, exposed, omega=0.0, qh=1000.0):
    # h=10, WL=100, WS=50 -> Lb = min(12,6; 10; 50) = 10 -> An = A*1000/10² = 10·A
    # A=50 m² -> An=500 (quiebre de la Fig. 4.5-7)
    return w.compute_roof_panel_wind_pressure(
        qh_pa=qh, roof_zone=zone, effective_area_m2=50.0, panel_tilt_deg=omega,
        roof_height_m=10.0, roof_length_m=100.0, roof_width_m=50.0,
        chord_length_m=2.0, is_exposed=exposed)


def test_techo_zona1_omega_baja_no_expuesto():
    # (GCrn)nom zona 1, ω<=5°, An=500 = 0,35 (Fig. 4.5-7)
    # γp = 0,9 (hpt=0), γc = 0,8, γE = 1  ->  0,9·0,8·0,35 = 0,252
    r = _techo(1, exposed=False)
    assert r.uplift_coefficient == pytest.approx(0.252)
    assert r.downward_coefficient == pytest.approx(0.252)
    assert r.uplift_pa == pytest.approx(252.0)


def test_techo_expuesto_aplica_gamma_e_solo_al_levantamiento():
    r = _techo(1, exposed=True)
    assert r.uplift_coefficient == pytest.approx(0.252 * 1.5)   # γE = 1,5
    assert r.downward_coefficient == pytest.approx(0.252)       # hacia abajo: γE = 1
    assert any("1,5" in aviso for aviso in r.warnings)


def test_techo_zona3_omega_alta():
    # (GCrn)nom zona 3, 15°<=ω<=35°, An=500 = 0,80  ->  0,9·0,8·0,80 = 0,576
    r = _techo(3, exposed=False, omega=20.0)
    assert r.uplift_coefficient == pytest.approx(0.576)


def test_techo_valida_entradas():
    with pytest.raises(ValueError):
        _techo(4, exposed=True)
    with pytest.raises(ValueError):
        _techo(1, exposed=True, omega=40.0)


def test_terreno_zona1_area_chica():
    # (GCgn) zona 1, ω>=15°, A<=1 m² = 3,0 (Fig. 4.5-10) -> p = qh·3,0
    r = w.compute_ground_panel_wind_load(1000.0, zone=1, area_m2=1.0, panel_tilt_deg=30.0,
                                         chord_length_m=2.0)
    assert r.uplift_coefficient == pytest.approx(3.0)
    assert r.normal_force_n == pytest.approx(3000.0)
    assert any("ESTÁTICO" in aviso for aviso in r.warnings)


def test_terreno_zona2_area_grande_y_momento():
    # A=1000 m², ω>=15°: (GCgn) zona 2 = 1,5 ; (GCgm) zona 2 = 0,20
    # Fn = 1000·1,5·1000 = 1,5e6 N ;  Mc = 1000·0,20·1000·Lc(2,0) = 4,0e5 N·m
    r = w.compute_ground_panel_wind_load(1000.0, zone=2, area_m2=1000.0, panel_tilt_deg=30.0,
                                         chord_length_m=2.0)
    assert r.normal_force_n == pytest.approx(1.5e6)
    assert r.moment_nm == pytest.approx(4.0e5)


def test_terreno_valida_zona():
    with pytest.raises(ValueError):
        w.compute_ground_panel_wind_load(1000.0, zone=3, area_m2=1.0, panel_tilt_deg=30.0,
                                         chord_length_m=2.0)


def test_limites_geometricos_del_art_4_5_5_1():
    base = dict(chord_length_m=2.0, array_width_m=20.0, tilt_deg=20.0, height_m=1.2,
                row_spacing_m=5.0, support_gap_m=0.01, longitudinal_gap_m=0.2,
                transverse_gap_m=2.0, number_of_rows=4)
    assert w.check_ground_array_applicability(**base) is True
    assert w.check_ground_array_applicability(**{**base, "number_of_rows": 2}) is False


def test_el_cp_simplificado_viejo_subestima_paneles_en_terreno():
    """Regresión de la comparación hecha al unificar el cálculo de viento:
    el Cp simplificado anterior daba 2-4x menos presión que CIRSOC 102-25
    para paneles en terreno (no conservador)."""
    from engine.structural.wind_load import (
        compute_design_wind_pressure_pa,
        compute_solar_array_pressure_coefficient,
        compute_velocity_pressure_pa,
    )

    q = compute_velocity_pressure_pa(45.0, 2.0, "C")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        viejo = abs(compute_design_wind_pressure_pa(
            q, compute_solar_array_pressure_coefficient(20.0)))
    nuevo = w.compute_ground_panel_wind_load(
        w.compute_velocity_pressure_cirsoc102_pa(45.0, 2.0, "C"), zone=1, area_m2=1.7,
        panel_tilt_deg=20.0, chord_length_m=2.0).uplift_pa
    assert nuevo > 2.0 * viejo
