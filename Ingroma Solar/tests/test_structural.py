import pytest

from engine.catalog.structure import MountingStructure, MountingType
from engine.structural import (
    check_structure_against_design_loads,
    compute_design_wind_pressure_pa,
    compute_flat_roof_snow_load_kn_m2,
    compute_overturning_moment_nm,
    compute_slope_factor,
    compute_sloped_array_snow_load_kn_m2,
    compute_solar_array_pressure_coefficient,
    compute_velocity_pressure_pa,
    compute_wind_force_n,
    compute_wind_uplift_force_n,
    kn_m2_to_kg_m2,
    required_ballast_mass_kg,
    velocity_pressure_exposure_coefficient,
)

# --- viento -----------------------------------------------------------


def test_velocity_pressure_exposure_coefficient_increases_with_height():
    low = velocity_pressure_exposure_coefficient(5.0, "C")
    high = velocity_pressure_exposure_coefficient(25.0, "C")
    assert high > low


def test_velocity_pressure_exposure_coefficient_rejects_unknown_category():
    with pytest.raises(ValueError):
        velocity_pressure_exposure_coefficient(10.0, "Z")


def test_velocity_pressure_exposure_category_ordering():
    # A igual altura, terreno más abierto (D) da mayor Kz que más protegido (B).
    kz_b = velocity_pressure_exposure_coefficient(10.0, "B")
    kz_c = velocity_pressure_exposure_coefficient(10.0, "C")
    kz_d = velocity_pressure_exposure_coefficient(10.0, "D")
    assert kz_b < kz_c < kz_d


def test_compute_velocity_pressure_matches_hand_calculation():
    qz = compute_velocity_pressure_pa(
        basic_wind_speed_ms=40,
        height_m=9.1,
        exposure_category="C",
        topographic_factor=1.0,
        directionality_factor=0.85,
        importance_factor=1.0,
    )
    expected = 0.613 * 0.98 * 1.0 * 0.85 * 1.0 * 40**2
    assert qz == pytest.approx(expected, rel=0.01)


def test_solar_array_pressure_coefficient_more_negative_with_tilt():
    with pytest.warns(DeprecationWarning):
        low_tilt = compute_solar_array_pressure_coefficient(10)
        high_tilt = compute_solar_array_pressure_coefficient(35)
    assert high_tilt < low_tilt < 0


def test_solar_array_pressure_coefficient_edge_zone_is_larger_magnitude():
    with pytest.warns(DeprecationWarning):
        interior = compute_solar_array_pressure_coefficient(20, is_edge_zone=False)
        edge = compute_solar_array_pressure_coefficient(20, is_edge_zone=True)
    assert abs(edge) > abs(interior)


def test_design_wind_pressure_is_negative_for_suction():
    qz = 1000.0
    pressure = compute_design_wind_pressure_pa(qz, pressure_coefficient=-1.0)
    assert pressure < 0


def test_wind_force_is_positive_magnitude():
    force = compute_wind_force_n(design_pressure_pa=-500, tributary_area_m2=4)
    assert force == pytest.approx(2000)


# --- nieve --------------------------------------------------------------


def test_flat_roof_snow_load_basic_formula():
    load = compute_flat_roof_snow_load_kn_m2(ground_snow_load_kn_m2=1.0)
    assert load == pytest.approx(0.7)


def test_slope_factor_full_at_low_tilt_and_zero_above_threshold():
    assert compute_slope_factor(0, is_slippery_surface=True) == pytest.approx(1.0)
    assert compute_slope_factor(70, is_slippery_surface=True) == pytest.approx(0.0)
    assert compute_slope_factor(90, is_slippery_surface=True) == pytest.approx(0.0)


def test_slope_factor_between_thresholds_decreases_monotonically():
    at_20 = compute_slope_factor(20, is_slippery_surface=True)
    at_40 = compute_slope_factor(40, is_slippery_surface=True)
    assert 0 < at_40 < at_20 < 1


def test_sloped_array_snow_load_reduces_flat_roof_load():
    flat = compute_flat_roof_snow_load_kn_m2(ground_snow_load_kn_m2=1.5)
    sloped = compute_sloped_array_snow_load_kn_m2(flat, tilt_deg=30, is_slippery_surface=True)
    assert sloped < flat


def test_kn_m2_to_kg_m2_conversion():
    assert kn_m2_to_kg_m2(1.0) == pytest.approx(101.94, abs=0.1)


# --- anclajes -------------------------------------------------------------


def test_wind_uplift_force_uses_absolute_pressure():
    force = compute_wind_uplift_force_n(design_pressure_pa=-800, tributary_area_m2=2)
    assert force == pytest.approx(1600)


def test_overturning_moment_scales_with_lever_arm():
    moment = compute_overturning_moment_nm(force_n=1000, lever_arm_m=1.5)
    assert moment == pytest.approx(1500)


def test_required_ballast_mass_scales_with_safety_factor():
    base = required_ballast_mass_kg(uplift_force_n=1000, safety_factor=1.0)
    with_margin = required_ballast_mass_kg(uplift_force_n=1000, safety_factor=1.5)
    assert with_margin == pytest.approx(base * 1.5)


# --- verificación contra estructura de catálogo ----------------------------


def test_structure_check_passes_within_rating():
    structure = MountingStructure(
        name="Techo inclinado estándar",
        mounting_type=MountingType.ROOF_PITCHED,
        max_wind_speed_kmh=150,
        max_snow_load_kg_m2=100,
    )
    issues = check_structure_against_design_loads(structure, design_wind_speed_kmh=120, design_snow_load_kg_m2=50)
    assert issues == []


def test_structure_check_flags_wind_and_snow_exceedance():
    structure = MountingStructure(
        name="Estructura liviana",
        mounting_type=MountingType.ROOF_FLAT,
        max_wind_speed_kmh=100,
        max_snow_load_kg_m2=40,
    )
    issues = check_structure_against_design_loads(structure, design_wind_speed_kmh=130, design_snow_load_kg_m2=60)
    codes = {issue.code for issue in issues}
    assert codes == {"wind_exceeds_structure_rating", "snow_exceeds_structure_rating"}


def test_structure_check_skips_snow_when_not_provided():
    structure = MountingStructure(
        name="Estructura sin dato de nieve",
        mounting_type=MountingType.GROUND_FIXED,
        max_wind_speed_kmh=150,
    )
    issues = check_structure_against_design_loads(structure, design_wind_speed_kmh=100)
    assert issues == []
