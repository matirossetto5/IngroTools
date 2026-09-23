import pytest

from engine.catalog.cabling import ProtectionDevice, ProtectionType
from engine.electrical import (
    compute_ac_short_circuit_current_a,
    compute_voltage_drop_percent,
    compute_voltage_drop_v,
    max_dc_short_circuit_current_a,
    minimum_cross_section_for_ampacity,
    required_cross_section_mm2,
    required_grounding_conductor_mm2,
    requires_string_overcurrent_protection,
    select_protection_device,
    size_breaker_a,
    size_cable_cross_section_mm2,
    size_dc_string_fuse_a,
)

# --- caída de tensión ---------------------------------------------------


def test_voltage_drop_dc_matches_hand_calculation():
    # Cu 6mm2, 20m, 10A: dV = 2*10*20*0.0172/6 = 1.1467 V
    drop = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6)
    assert drop == pytest.approx(1.1467, abs=0.001)


def test_voltage_drop_three_phase_uses_sqrt3_factor():
    drop_1ph = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6, phases=1)
    drop_3ph = compute_voltage_drop_v(current_a=10, length_m=20, cross_section_mm2=6, phases=3)
    assert drop_3ph == pytest.approx(drop_1ph * (3**0.5 / 2))


def test_voltage_drop_percent_of_nominal_voltage():
    percent = compute_voltage_drop_percent(
        current_a=10, length_m=20, cross_section_mm2=6, nominal_voltage_v=230
    )
    assert percent == pytest.approx(1.1467 / 230 * 100, abs=0.01)


def test_required_cross_section_meets_target_drop():
    section = required_cross_section_mm2(
        current_a=20, length_m=30, max_drop_percent=1.5, nominal_voltage_v=380, phases=1
    )
    actual_drop = compute_voltage_drop_percent(
        current_a=20, length_m=30, cross_section_mm2=section, nominal_voltage_v=380
    )
    assert actual_drop <= 1.5


def test_required_cross_section_rounds_to_standard_size():
    from engine.electrical import STANDARD_CROSS_SECTIONS_MM2

    section = required_cross_section_mm2(
        current_a=20, length_m=30, max_drop_percent=1.5, nominal_voltage_v=380
    )
    assert section in STANDARD_CROSS_SECTIONS_MM2


def test_voltage_drop_rejects_invalid_phases():
    with pytest.raises(ValueError):
        compute_voltage_drop_v(current_a=10, length_m=10, cross_section_mm2=6, phases=2)


# --- ampacidad ------------------------------------------------------------


def test_minimum_cross_section_for_ampacity_covers_design_current():
    from engine.electrical.ampacity import REFERENCE_AMPACITY_COPPER_A

    section = minimum_cross_section_for_ampacity(design_current_a=60)
    assert REFERENCE_AMPACITY_COPPER_A[section] >= 60


def test_minimum_cross_section_applies_derating():
    without_derating = minimum_cross_section_for_ampacity(design_current_a=90)
    with_derating = minimum_cross_section_for_ampacity(design_current_a=90, derating_factor=0.7)
    assert with_derating >= without_derating


def test_minimum_cross_section_raises_when_out_of_range():
    with pytest.raises(ValueError):
        minimum_cross_section_for_ampacity(design_current_a=5000)


def test_size_cable_takes_the_governing_criterion():
    # Corriente baja pero distancia larga: debe gobernar la caída de tensión,
    # devolviendo una sección mayor a la que pediría solo la ampacidad.
    by_ampacity_only = minimum_cross_section_for_ampacity(design_current_a=10)
    governing = size_cable_cross_section_mm2(
        design_current_a=10, length_m=100, max_drop_percent=1.0, nominal_voltage_v=230
    )
    assert governing >= by_ampacity_only


# --- protecciones -----------------------------------------------------


def test_requires_string_ocpd_threshold():
    assert not requires_string_overcurrent_protection(2)
    assert requires_string_overcurrent_protection(3)


def test_size_dc_string_fuse_applies_safety_factor():
    fuse = size_dc_string_fuse_a(i_sc_module_a=10, round_to_standard=False)
    assert fuse == pytest.approx(10 * 1.5625)


def test_size_dc_string_fuse_rounds_to_standard_rating():
    from engine.electrical import STANDARD_PROTECTION_RATINGS_A

    fuse = size_dc_string_fuse_a(i_sc_module_a=10)
    assert fuse in STANDARD_PROTECTION_RATINGS_A
    assert fuse >= 10 * 1.5625


def test_max_dc_short_circuit_current_scales_with_parallel_strings():
    one_string = max_dc_short_circuit_current_a(i_sc_module_a=9, strings_in_parallel=1)
    three_strings = max_dc_short_circuit_current_a(i_sc_module_a=9, strings_in_parallel=3)
    assert three_strings == pytest.approx(one_string * 3)


def test_size_breaker_a_applies_continuous_duty_factor():
    breaker = size_breaker_a(nominal_current_a=16, round_to_standard=False)
    assert breaker == pytest.approx(20.0)


def test_compute_ac_short_circuit_current_three_phase():
    # V=400V, Z=0.05 ohm -> Icc = 400/(sqrt(3)*0.05) = 4618.8 A
    icc = compute_ac_short_circuit_current_a(nominal_voltage_v=400, source_impedance_ohm=0.05)
    assert icc == pytest.approx(4618.8, abs=1)


def test_select_protection_device_picks_smallest_adequate():
    candidates = [
        ProtectionDevice(
            name="Fusible 10A",
            protection_type=ProtectionType.FUSE,
            rated_current_a=10,
            rated_voltage_v=1000,
            breaking_capacity_ka=10,
        ),
        ProtectionDevice(
            name="Fusible 16A",
            protection_type=ProtectionType.FUSE,
            rated_current_a=16,
            rated_voltage_v=1000,
            breaking_capacity_ka=10,
        ),
        ProtectionDevice(
            name="Fusible 25A",
            protection_type=ProtectionType.FUSE,
            rated_current_a=25,
            rated_voltage_v=1000,
            breaking_capacity_ka=10,
        ),
    ]
    chosen = select_protection_device(
        candidates, ProtectionType.FUSE, required_current_a=12, required_voltage_v=600
    )
    assert chosen.name == "Fusible 16A"


def test_select_protection_device_raises_if_none_fit():
    candidates = [
        ProtectionDevice(
            name="Fusible 10A", protection_type=ProtectionType.FUSE, rated_current_a=10
        )
    ]
    with pytest.raises(ValueError):
        select_protection_device(candidates, ProtectionType.FUSE, required_current_a=50)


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
