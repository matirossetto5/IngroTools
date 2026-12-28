import pytest

from engine.catalog.cabling import copper_resistivity
from engine.electrical import (
    compute_voltage_drop_percent,
    compute_voltage_drop_v,
    max_dc_short_circuit_current_a,
    required_grounding_conductor_mm2,
    requires_string_overcurrent_protection,
    size_breaker_a,
    size_dc_string_fuse_a,
)

# --- caída de tensión ---------------------------------------------------


def test_voltage_drop_dc_matches_hand_calculation():
    # Cu a 70 °C: 0,0172·(1 + 0,00393·50) = 0,02058 Ω·mm²/m; dV = 2·10·20·0,02058/6 = 1,3720 V
    assert copper_resistivity(20) == pytest.approx(0.0172)
    assert copper_resistivity(70) == pytest.approx(0.02058, abs=1e-5)
    drop = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6)
    assert drop == pytest.approx(1.3720, abs=0.001)


def test_voltage_drop_three_phase_uses_sqrt3_factor():
    drop_1ph = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6, phases=1)
    drop_3ph = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6, phases=3)
    assert drop_3ph == pytest.approx(drop_1ph * (3**0.5 / 2))


def test_voltage_drop_percent_of_nominal_voltage():
    percent = compute_voltage_drop_percent(
        current_a=10, length_m=20, cross_section_mm2=6, nominal_voltage_v=230
    )
    assert percent == pytest.approx(1.3720 / 230 * 100, abs=0.01)


def test_voltage_drop_rejects_invalid_phases():
    with pytest.raises(ValueError):
        compute_voltage_drop_v(current_a=10, length_m=10, cross_section_mm2=6, phases=2)


# --- protecciones -----------------------------------------------------


def test_requires_string_ocpd_threshold():
    assert not requires_string_overcurrent_protection(2)
    assert requires_string_overcurrent_protection(3)


def test_size_dc_string_fuse_applies_safety_factor():
    fuse = size_dc_string_fuse_a(i_sc_module_a=10, round_to_standard=False)
    assert fuse == pytest.approx(10 * 1.5625)


@pytest.mark.parametrize("isc, rating", [(9.0, 15), (10.0, 16), (11.6, 20), (14.0, 25), (18.5, 30), (22.0, 35)])
def test_size_dc_string_fuse_rounds_to_a_gpv_rating(isc, rating):
    """Los fusibles gPV se fabrican también en 15, 30 y 35 A, que la serie de interruptores
    no tiene: con ella, un panel de 18,5 A pedía 32 A, más que los 30 A que admite su ficha."""
    assert size_dc_string_fuse_a(i_sc_module_a=isc) == rating


def test_max_dc_short_circuit_current_scales_with_parallel_strings():
    one_string = max_dc_short_circuit_current_a(i_sc_module_a=9, strings_in_parallel=1)
    three_strings = max_dc_short_circuit_current_a(i_sc_module_a=9, strings_in_parallel=3)
    assert three_strings == pytest.approx(one_string * 3)


def test_size_breaker_a_applies_continuous_duty_factor():
    breaker = size_breaker_a(nominal_current_a=16, round_to_standard=False)
    assert breaker == pytest.approx(20.0)


# --- puesta a tierra ------------------------------------------------------


@pytest.mark.parametrize(
    "phase_section,expected",
    [
        (6, 6),
        (16, 16),
        (25, 16),
        (35, 16),
        (50, 25),
        (95, 50),
    ],
)
def test_required_grounding_conductor_follows_simplified_rule(phase_section, expected):
    assert required_grounding_conductor_mm2(phase_section) == expected
