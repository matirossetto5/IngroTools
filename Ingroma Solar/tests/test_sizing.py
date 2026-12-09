import pytest

from engine.catalog.catalog import ComponentCatalog
from engine.catalog.structure import MountingType
from engine.sizing import (
    PanelInverterMismatchError,
    StringLimits,
    advise_panel_inverter_mismatch,
    compute_string_limits,
    compute_tracker_row_spacing,
    estimate_monthly_specific_yield_kwh_per_kwp_day,
    estimate_specific_yield_kwh_per_kwp,
    pick_string_configuration,
    quick_preliminary_sizing,
    size_commercial_industrial,
    size_off_grid,
    size_residential_on_grid,
    size_utility_scale,
)

# --- string_config ----------------------------------------------------------


def test_compute_string_limits_are_consistent(sample_panel, sample_inverter):
    limits = compute_string_limits(sample_panel, sample_inverter)
    assert limits.min_panels_per_string <= limits.max_panels_per_string
    assert limits.max_strings_per_mppt >= 1


def test_pick_string_configuration_uses_all_panels(sample_panel, sample_inverter):
    limits = compute_string_limits(sample_panel, sample_inverter)
    n_panels = limits.min_panels_per_string * 2
    config = pick_string_configuration(n_panels, limits)
    assert config.panels_per_string * config.strings_per_inverter >= n_panels
    assert config.n_panels == n_panels


def test_pick_string_configuration_raises_below_minimum(sample_panel, sample_inverter):
    limits = compute_string_limits(sample_panel, sample_inverter)
    with pytest.raises(ValueError):
        pick_string_configuration(limits.min_panels_per_string - 1, limits)


def test_pick_string_configuration_uneven_division_reports_real_panel_count():
    # 13 paneles no es múltiplo exacto de ningún tamaño de string entre 4 y 6:
    # el resultado debe reflejar los paneles realmente cableados, no el
    # objetivo original, para que BOM/cableado no subestimen el array. Y debe
    # ser el que menos se pasa: 3 x 5 = 15 (antes daba 3 x 6 = 18).
    limits = StringLimits(min_panels_per_string=4, max_panels_per_string=6, max_strings_per_mppt=10)
    config = pick_string_configuration(13, limits)
    assert config.panels_per_string == 5
    assert config.strings_per_inverter == 3
    assert config.n_panels == config.panels_per_string * config.strings_per_inverter
    assert config.n_panels >= 13


def test_pick_string_configuration_never_doubles_the_array():
    # Caso que antes casi duplicaba el arreglo: 16 paneles con strings de 9 a 15
    # daban 2 x 15 = 30; lo mínimo admisible es 2 x 9 = 18.
    limits = StringLimits(min_panels_per_string=9, max_panels_per_string=15, max_strings_per_mppt=4)
    config = pick_string_configuration(16, limits)
    assert (config.panels_per_string, config.strings_per_inverter) == (9, 2)


def test_pick_string_configuration_matches_exhaustive_search():
    """La elección es la de menos paneles cableados (>= pedidos) y, a igualdad, la de menos strings."""
    for lo in range(1, 9):
        for hi in range(lo, 16):
            for max_strings in (1, 2, 3, 7):
                limits = StringLimits(lo, hi, max_strings)
                for n in range(lo, hi * max_strings + 1):
                    options = [
                        (p * s, s, p) for s in range(1, max_strings + 1) for p in range(lo, hi + 1) if p * s >= n
                    ]
                    total, strings, _ = min(options)
                    config = pick_string_configuration(n, limits)
                    assert (config.n_panels, config.strings_per_inverter) == (total, strings), (lo, hi, max_strings, n)
                    assert lo <= config.panels_per_string <= hi


def test_incompatible_panel_and_inverter_raise_clear_error(sample_panel, sample_inverter):
    # Rango MPPT que arranca más arriba de lo que el string más largo admite en frío.
    narrow = sample_inverter.model_copy(update={"mppt_low_v": 520, "mppt_high_v": 540, "vdc_max_v": 550})
    with pytest.raises(ValueError, match="no es compatible"):
        compute_string_limits(sample_panel, narrow)
    # Un solo panel ya supera la tensión máxima del inversor.
    tiny = sample_inverter.model_copy(update={"vdc_max_v": 30, "mppt_low_v": 10, "mppt_high_v": 30})
    with pytest.raises(ValueError, match="no es compatible"):
        compute_string_limits(sample_panel, tiny)


def test_mismatch_advice_suggests_only_compatible_equipment(sample_panel, sample_inverter):
    # Ventana 480-750 V, como algunos inversores centrales de la base CEC: demasiado angosta para el panel.
    narrow = sample_inverter.model_copy(update={"mppt_low_v": 480, "mppt_high_v": 750, "vdc_max_v": 750})
    with pytest.raises(PanelInverterMismatchError) as info:
        compute_string_limits(sample_panel, narrow)
    error = info.value
    assert (error.panel, error.inverter) == (sample_panel, narrow)

    catalog = ComponentCatalog()
    advice = advise_panel_inverter_mismatch(error, catalog, limit=4)
    assert "480 V" in advice.diagnosis
    assert advice.tips
    assert len(advice.inverters) == 4 and len(advice.panels) == 4
    # Cada sugerencia arma strings de verdad con el otro equipo, y ninguna es el equipo actual.
    for suggestion in advice.inverters:
        assert suggestion.name != narrow.name
        limits = compute_string_limits(sample_panel, catalog.inverters.get(suggestion.name))
        assert limits.min_panels_per_string <= limits.max_panels_per_string
    for suggestion in advice.panels:
        assert suggestion.name != sample_panel.name
        compute_string_limits(catalog.panels.get(suggestion.name), narrow)
    assert "Inversores compatibles" in advice.as_text()


def test_mismatch_advice_when_a_single_panel_exceeds_the_inverter(sample_panel, sample_inverter):
    tiny = sample_inverter.model_copy(update={"vdc_max_v": 30, "mppt_low_v": 10, "mppt_high_v": 30})
    with pytest.raises(PanelInverterMismatchError) as info:
        compute_string_limits(sample_panel, tiny)
    advice = advise_panel_inverter_mismatch(info.value)  # sin catálogo: solo diagnóstico y pautas
    assert "baja tensión" in advice.diagnosis
    assert advice.tips and not advice.inverters and not advice.panels


def test_tracker_row_spacing_matches_gcr_definition():
    pitch = compute_tracker_row_spacing(collector_width_m=4.0, gcr=0.4)
    assert pitch == pytest.approx(10.0)


def test_tracker_row_spacing_rejects_invalid_gcr():
    with pytest.raises(ValueError):
        compute_tracker_row_spacing(collector_width_m=4.0, gcr=0.0)


# --- energy_yield -------------------------------------------------------


def test_specific_yield_is_positive(representative_year_weather):
    yield_kwh_per_kwp = estimate_specific_yield_kwh_per_kwp(
        representative_year_weather, tilt_deg=33, azimuth_deg=0
    )
    assert yield_kwh_per_kwp > 0


def test_monthly_yield_has_twelve_entries_and_winter_is_lower(representative_year_weather):
    monthly = estimate_monthly_specific_yield_kwh_per_kwp_day(
        representative_year_weather, tilt_deg=33, azimuth_deg=0
    )
    assert len(monthly) == 12
    # Rosario (hemisferio sur): junio (invierno) produce menos que diciembre (verano).
    assert monthly.loc[6] < monthly.loc[12]


# --- residencial ----------------------------------------------------------


def test_residential_sizing_meets_target_coverage(
    representative_year_weather, sample_panel, sample_inverter
):
    result = size_residential_on_grid(
        annual_consumption_kwh=4000,
        weather=representative_year_weather,
        panel=sample_panel,
        inverter=sample_inverter,
        target_coverage=0.8,
    )
    assert result.n_panels > 0
    assert result.array_kwp > 0
    assert 0 < result.estimated_coverage_ratio <= 1.0
    assert result.string_configuration.n_panels == result.n_panels


def test_residential_sizing_with_battery_sizes_bank(
    representative_year_weather, sample_panel, sample_inverter, sample_battery
):
    result = size_residential_on_grid(
        annual_consumption_kwh=4000,
        weather=representative_year_weather,
        panel=sample_panel,
        inverter=sample_inverter,
        battery=sample_battery,
        autonomy_hours=12,
    )
    assert result.n_batteries >= 1
    assert result.battery_bank_usable_kwh >= (4000 / 365) * 0.5


def test_residential_sizing_rejects_invalid_coverage(
    representative_year_weather, sample_panel, sample_inverter
):
    with pytest.raises(ValueError):
        size_residential_on_grid(
            annual_consumption_kwh=4000,
            weather=representative_year_weather,
            panel=sample_panel,
            inverter=sample_inverter,
            target_coverage=1.5,
        )


def test_residential_sizing_rejects_invalid_consumption(
    representative_year_weather, sample_panel, sample_inverter
):
    with pytest.raises(ValueError):
        size_residential_on_grid(
            annual_consumption_kwh=0,
            weather=representative_year_weather,
            panel=sample_panel,
            inverter=sample_inverter,
        )


# --- comercial/industrial -------------------------------------------------


def test_commercial_industrial_splits_across_multiple_inverters(
    representative_year_weather, sample_panel, sample_inverter
):
    result = size_commercial_industrial(
        target_kwp=40,
        weather=representative_year_weather,
        panel=sample_panel,
        inverter=sample_inverter,
    )
    assert result.n_inverters > 1
    total_group_kwp = sum(group.array_kwp for group in result.inverter_groups)
    assert total_group_kwp == pytest.approx(result.array_kwp, rel=0.02)


def test_commercial_industrial_single_inverter_for_small_target(
    representative_year_weather, sample_panel, sample_inverter
):
    result = size_commercial_industrial(
        target_kwp=2,
        weather=representative_year_weather,
        panel=sample_panel,
        inverter=sample_inverter,
    )
    assert result.n_inverters == 1


# --- utility-scale ----------------------------------------------------------


def test_utility_scale_layout_is_consistent(representative_year_weather, sample_panel):
    result = size_utility_scale(
        target_kwp=500,
        weather=representative_year_weather,
        panel=sample_panel,
        panels_per_table=28,
        table_length_m=20.0,
        table_width_m=4.0,
        tables_per_row=10,
        mounting_type=MountingType.TRACKER_1AXIS,
    )
    assert result.n_tables * result.panels_per_table == result.n_panels
    assert result.n_rows == pytest.approx(result.n_tables / 10, abs=1)
    assert result.land_area_m2 > 0


def test_utility_scale_tracker_yields_more_than_fixed(representative_year_weather, sample_panel):
    common_kwargs = {
        "target_kwp": 100,
        "weather": representative_year_weather,
        "panel": sample_panel,
        "panels_per_table": 28,
        "table_length_m": 20.0,
        "table_width_m": 4.0,
        "tables_per_row": 10,
    }
    tracker = size_utility_scale(mounting_type=MountingType.TRACKER_1AXIS, **common_kwargs)
    fixed = size_utility_scale(mounting_type=MountingType.GROUND_FIXED, **common_kwargs)
    assert tracker.specific_yield_kwh_per_kwp > fixed.specific_yield_kwh_per_kwp


# --- off-grid ---------------------------------------------------------------


def test_off_grid_sizing_covers_autonomy(representative_year_weather, sample_panel, sample_battery):
    result = size_off_grid(
        daily_consumption_kwh=5,
        autonomy_days=3,
        weather=representative_year_weather,
        panel=sample_panel,
        battery=sample_battery,
    )
    assert result.n_panels > 0
    assert result.battery_bank_usable_kwh >= 5 * 3
    assert result.worst_month_specific_yield_kwh_per_kwp_day > 0


def test_off_grid_uses_worst_month(representative_year_weather, sample_panel, sample_battery):
    result = size_off_grid(
        daily_consumption_kwh=5,
        autonomy_days=2,
        weather=representative_year_weather,
        panel=sample_panel,
        battery=sample_battery,
    )
    monthly = estimate_monthly_specific_yield_kwh_per_kwp_day(
        representative_year_weather, result.tilt_deg, result.azimuth_deg
    )
    assert result.worst_month_specific_yield_kwh_per_kwp_day == pytest.approx(
        monthly.min(), rel=0.01
    )


# --- preliminary --------------------------------------------------------


def test_quick_preliminary_sizing_covers_consumption(representative_year_weather):
    result = quick_preliminary_sizing(
        weather=representative_year_weather, annual_consumption_kwh=6000, target_coverage=0.8
    )
    assert result.n_panels_estimate > 0
    assert result.array_kwp_estimate > 0
    assert result.estimated_annual_production_kwh > 0
    assert result.estimated_cost > 0
    assert result.estimated_area_m2 > 0
    assert 0 < result.estimated_coverage_ratio <= 1.0


def test_quick_preliminary_sizing_rejects_invalid_inputs(representative_year_weather):
    with pytest.raises(ValueError):
        quick_preliminary_sizing(representative_year_weather, annual_consumption_kwh=0)
    with pytest.raises(ValueError):
        quick_preliminary_sizing(
            representative_year_weather, annual_consumption_kwh=1000, target_coverage=1.5
        )
